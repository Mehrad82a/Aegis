import uuid
from django.db import models


class OutboxEventStatus:
    PENDING = 'PENDING'
    PROCESSED = 'PROCESSED'
    FAILED = 'FAILED'

    CHOICES = [
        (PENDING, 'Pending'),
        (PROCESSED, 'Processed'),
        (FAILED, 'Failed'),
    ]


class OutboxEvent(models.Model):
    """
    Transactional Outbox table ensuring atomic persistence of domain events
    alongside business state mutations inside PostgreSQL.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    aggregate_type = models.CharField(max_length=64, db_index=True)
    aggregate_id = models.CharField(max_length=64, db_index=True)
    event_type = models.CharField(max_length=64, db_index=True)
    routing_key = models.CharField(max_length=64)
    payload = models.JSONField(default=dict)
    status = models.CharField(
        max_length=16,
        choices=OutboxEventStatus.CHOICES,
        default=OutboxEventStatus.PENDING,
        db_index=True,
    )
    retry_count = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'outbox_event'
        ordering = ['created_at']
        indexes = [
            models.Index(
                fields=['status', 'created_at'],
                name='idx_outbox_status_created',
            ),
        ]

    def __str__(self) -> str:
        return f'OutboxEvent {self.event_id} ({self.event_type} - {self.status})'


