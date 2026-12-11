from collections.abc import Mapping
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Optional
from django.conf import settings

from modules.search_analytics.client import (
    ensure_transactions_index,
    get_elasticsearch_client,
)


class TransactionIndexer:
    """
    Idempotent Elasticsearch document indexer for transfer domain events.
    Uses transfer_id as the Elasticsearch document ID so state updates
    (e.g. SETTLED -> REVERSED) cleanly upsert without duplicates.
    """

    def __init__(
        self,
        *,
        es_client: Optional[Any] = None,
        index_name: Optional[str] = None,
    ) -> None:
        self._client = es_client if es_client is not None else get_elasticsearch_client()
        self._index_name = index_name or settings.ELASTICSEARCH_TRANSACTIONS_INDEX
        self._index_ensured = False


    def _ensure_index(self) -> None:
        if not self._index_ensured:
            ensure_transactions_index(self._client, index_name=self._index_name)
            self._index_ensured = True


    def index_transaction(self, payload: Mapping[str, object]) -> Dict[str, Any]:
        self._ensure_index()

        transfer_id = str(payload['transfer_id'])
        amount_decimal = Decimal(str(payload['amount']))

        document: Dict[str, Any] = {
            'transfer_id': transfer_id,
            'organization_id': str(payload['organization_id']),
            'initiator_user_id': str(payload['initiator_user_id']),
            'idempotency_key': str(payload.get('idempotency_key', '')),
            'journal_entry_id': str(payload.get('journal_entry_id', '')),
            'reference_code': str(payload['reference_code']),
            'sender_wallet_id': str(payload['sender_wallet_id']),
            'sender_account_number': str(payload.get('sender_account_number', '')),
            'receiver_wallet_id': str(payload['receiver_wallet_id']),
            'receiver_account_number': str(payload.get('receiver_account_number', '')),
            'amount': float(amount_decimal),
            'currency': str(payload['currency']).upper(),
            'status': str(payload['status']).upper(),
            'failure_reason': str(payload.get('failure_reason', '')),
            'fraud_risk_score': int(payload.get('fraud_risk_score', 0)),
            'description': str(payload.get('description', '')),
            'created_at': str(payload['created_at']),
            'indexed_at': datetime.now(timezone.utc).isoformat(),
        }

        self._client.index(
            index=self._index_name,
            id=transfer_id,
            document=document,
        )

        return {
            'transfer_id': transfer_id,
            'index': self._index_name,
            'status': document['status'],
        }


