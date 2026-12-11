from collections.abc import Mapping
from typing import Dict, Optional
import uuid
from django.core.cache import cache
from elastic_transport import (
    ApiError as ESApiError,
    ConnectionError as ESConnectionError,
    ConnectionTimeout as ESConnectionTimeout,
)

from modules.search_analytics.indexer import TransactionIndexer
from shared_kernel.messaging.core.logger import get_logger
from shared_kernel.messaging.services.exceptions import (
    InvalidEventError,
    PermanentProcessingError,
    TransientProcessingError,
)

logger = get_logger(__name__)

SUPPORTED_TRANSFER_EVENTS = frozenset(
    {
        'transfer.settled',
        'transfer.rejected',
        'transfer.reversed',
    }
)


class SearchEventHandler:
    """
    Validate incoming transfer events, enforce 24h Redis event_id deduplication,
    index documents into Elasticsearch, and classify failures into Transient vs.
    Permanent for the p09 EventConsumer.
    """

    def __init__(self, *, indexer: Optional[TransactionIndexer] = None) -> None:
        self._indexer = indexer if indexer is not None else TransactionIndexer()


    def process(self, envelope: Mapping[str, object]) -> Dict[str, object]:
        try:
            event_id = self._get_required_str(envelope, 'event_id')
            event_type = self._get_required_str(envelope, 'event_type')
            payload = envelope.get('payload')

            if not isinstance(payload, Mapping):
                raise InvalidEventError('Event payload must be a JSON object.')

            transfer_id_str = self._get_required_str(payload, 'transfer_id')
            transfer_id = uuid.UUID(transfer_id_str)
            self._get_required_str(payload, 'organization_id')
            self._get_required_str(payload, 'reference_code')

        except (InvalidEventError, ValueError) as exc:
            raise PermanentProcessingError(f'Malformed event envelope: {exc}') from exc

        dedup_key = f'aegis:search:processed_event:{event_id}'
        if cache.get(dedup_key):
            logger.info(
                f'[SearchEventHandler] Duplicate event skipped: event_id=<{event_id}>'
            )
            return {
                'event_id': event_id,
                'status': 'duplicate_skipped',
            }

        try:
            result = self._dispatch(
                event_type=event_type,
                transfer_id=transfer_id,
                payload=payload,
            )
        except (
            ESConnectionError,
            ESConnectionTimeout,
            TimeoutError,
            ConnectionError,
            OSError,
        ) as exc:
            raise TransientProcessingError(
                f'Transient Elasticsearch failure while indexing event <{event_id}>: {exc}'
            ) from exc
        except (ESApiError, KeyError, ValueError, TypeError) as exc:
            raise PermanentProcessingError(
                f'Permanent indexing error for event <{event_id}>: {exc}'
            ) from exc

        cache.set(dedup_key, '1', timeout=60 * 60 * 24)
        return result


    def _dispatch(
        self,
        *,
        event_type: str,
        transfer_id: uuid.UUID,
        payload: Mapping[str, object],
    ) -> Dict[str, object]:
        if event_type in SUPPORTED_TRANSFER_EVENTS:
            indexed = self._indexer.index_transaction(payload)
            logger.info(
                '[SearchEventHandler] Indexed transfer document: '
                f'transfer_id=<{transfer_id}> | event_type=<{event_type}>'
            )
            return indexed

        raise PermanentProcessingError(f'Unsupported event_type: {event_type}')


    @staticmethod
    def _get_required_str(data: Mapping[str, object], field_name: str) -> str:
        value = data.get(field_name)
        if not isinstance(value, str) or not value.strip():
            raise InvalidEventError(f'Missing or blank required field: {field_name}')
        return value.strip()


