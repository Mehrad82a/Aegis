from decimal import Decimal
import uuid
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q

from modules.transfers.state_machine import TransferStatus



class TransferRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization_id = models.UUIDField(db_index=True)
    initiator_user_id = models.UUIDField(db_index=True)
    idempotency_key = models.CharField(max_length=64, unique=True, db_index=True)
    reference_code = models.CharField(max_length=64, unique=True, db_index=True)

    sender_wallet_id = models.UUIDField(db_index=True)
    receiver_wallet_id = models.UUIDField(db_index=True)
    sender_account_number_snapshot = models.CharField(max_length=32)
    receiver_account_number_snapshot = models.CharField(max_length=32)

    amount = models.DecimalField(
        max_digits=20,
        decimal_places=4,
        validators=[MinValueValidator(Decimal('0.0001'))],
    )
    currency = models.CharField(max_length=3, default='USD', db_index=True)
    status = models.CharField(
        max_length=16,
        choices=TransferStatus.CHOICES,
        default=TransferStatus.INITIATED,
        db_index=True,
    )
    failure_reason = models.CharField(max_length=255, blank=True, default='')
    fraud_risk_score = models.PositiveIntegerField(default=0)
    journal_entry_id = models.UUIDField(null=True, blank=True, db_index=True)
    reversal_journal_entry_id = models.UUIDField(null=True, blank=True)
    description = models.CharField(max_length=255, blank=True, default='')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'transfers_transfer_request'
        ordering = ['-created_at']
        indexes = [
            models.Index(
                fields=['organization_id', '-created_at'],
                name='idx_transfer_org_created',
            ),
            models.Index(
                fields=['organization_id', 'status', '-created_at'],
                name='idx_transfer_org_status',
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=Decimal('0.0000')),
                name='chk_transfer_amount_positive',
            ),
            models.CheckConstraint(
                condition=~Q(sender_wallet_id=F('receiver_wallet_id')),
                name='chk_transfer_distinct_wallets',
            ),
        ]

    def __str__(self) -> str:
        return f'Transfer {self.reference_code} ({self.status} - {self.amount} {self.currency})'


