from collections.abc import Mapping
import time
import uuid
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from shared_kernel.messaging.core.logger import get_logger
from shared_kernel.messaging.producer.producer import EventProducer
from shared_kernel.messaging.services.exceptions import ProducerPublishError
from shared_kernel.outbox.models import OutboxEvent, OutboxEventStatus



logger = get_logger(__name__)



class OutboxService:
    """
    Application helper for persisting domain events into the Outbox inside
    the caller's active database transaction.
    """

    @staticmethod
    def enqueue_event(
        *,
        aggregate_type: str,
        aggregate_id: str | uuid.UUID,
        event_type: str,
        payload: Mapping[str, object],
        routing_key: str | None = None,
        event_id: uuid.UUID | None = None,
    ) -> OutboxEvent:
        resolved_event_id = event_id or uuid.uuid4()
        cleaned_event_type = event_type.strip()
        resolved_routing_key = (routing_key or cleaned_event_type).strip()

        return OutboxEvent.objects.create(
            event_id=resolved_event_id,
            aggregate_type=aggregate_type.strip().upper(),
            aggregate_id=str(aggregate_id),
            event_type=cleaned_event_type,
            routing_key=resolved_routing_key,
            payload=dict(payload),
            status=OutboxEventStatus.PENDING,
        )


class OutboxRelay:
    """
    Polls pending OutboxEvent rows using SELECT ... FOR UPDATE SKIP LOCKED
    and publishes them reliably to RabbitMQ with Publisher Confirms.
    """

    def __init__(
        self,
        *,
        producer: EventProducer | None = None,
        batch_size: int | None = None,
        poll_interval_seconds: float | None = None,
        max_retries: int = 5,
    ) -> None:
        self._producer = producer if producer is not None else EventProducer()
        self._batch_size = (
            batch_size if batch_size is not None else settings.OUTBOX_BATCH_SIZE
        )
        self._poll_interval = (
            poll_interval_seconds
            if poll_interval_seconds is not None
            else settings.OUTBOX_POLL_INTERVAL_SECONDS
        )
        self._max_retries = max_retries
        self._running = False


    def publish_pending_batch(self, *, batch_size: int | None = None) -> int:
        limit = batch_size if batch_size is not None else self._batch_size
        processed_count = 0

        with transaction.atomic():
            pending_events = list(
                OutboxEvent.objects.select_for_update(skip_locked=True)
                .filter(status=OutboxEventStatus.PENDING)
                .order_by('created_at')[:limit]
            )

            for event in pending_events:
                try:
                    self._producer.publish(
                        event_type=event.event_type,
                        payload=event.payload,
                        event_id=str(event.event_id),
                        source='aegis-outbox-relay',
                    )
                except ProducerPublishError as exc:
                    event.retry_count += 1
                    event.last_error = str(exc)
                    if event.retry_count >= self._max_retries:
                        event.status = OutboxEventStatus.FAILED
                        logger.error(
                            '[OutboxRelay] Max retries reached; marking FAILED: '
                            f'event_id=<{event.event_id}> | retries=<{event.retry_count}>'
                        )
                    else:
                        logger.warning(
                            '[OutboxRelay] Publish failed; will retry: '
                            f'event_id=<{event.event_id}> | attempt=<{event.retry_count}>'
                        )
                    event.save(update_fields=['status', 'retry_count', 'last_error'])
                else:
                    event.status = OutboxEventStatus.PROCESSED
                    event.processed_at = timezone.now()
                    event.last_error = ''
                    event.save(update_fields=['status', 'processed_at', 'last_error'])
                    processed_count += 1

        return processed_count


    def run_forever(self) -> None:
        self._running = True
        logger.info(
            '[OutboxRelay] Relay worker started: '
            f'batch_size=<{self._batch_size}> | '
            f'poll_interval=<{self._poll_interval}s>'
        )

        while self._running:
            try:
                published = self.publish_pending_batch()
                if published > 0:
                    logger.info(f'[OutboxRelay] Relayed {published} outbox event(s).')
            except Exception:
                logger.exception('[OutboxRelay] Unexpected error during outbox polling cycle.')

            if self._running:
                time.sleep(self._poll_interval)

        logger.info('[OutboxRelay] Relay worker stopped cleanly.')

    def stop(self) -> None:
        self._running = False

