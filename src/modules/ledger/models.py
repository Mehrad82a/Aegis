from decimal import Decimal
import uuid
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q



class AccountType:
    ASSET_VAULT = 'ASSET_VAULT'
    USER_WALLET = 'USER_WALLET'
    REVENUE_FEE = 'REVENUE_FEE'

    CHOICES = [
        (ASSET_VAULT, 'System Asset Vault'),
        (USER_WALLET, 'User Wallet'),
        (REVENUE_FEE, 'Platform Revenue Fee'),
    ]


class AccountStatus:
    ACTIVE = 'ACTIVE'
    FROZEN = 'FROZEN'
    CLOSED = 'CLOSED'

    CHOICES = [
        (ACTIVE, 'Active'),
        (FROZEN, 'Frozen'),
        (CLOSED, 'Closed'),
    ]


class CurrencyCode:
    USD = 'USD'
    EUR = 'EUR'
    GBP = 'GBP'

    CHOICES = [
        (USD, 'US Dollar'),
        (EUR, 'Euro'),
        (GBP, 'British Pound'),
    ]


class JournalEntryType:
    INITIAL_FUNDING = 'INITIAL_FUNDING'
    P2P_TRANSFER = 'P2P_TRANSFER'
    MERCHANT_SETTLEMENT = 'MERCHANT_SETTLEMENT'
    REVERSAL = 'REVERSAL'

    CHOICES = [
        (INITIAL_FUNDING, 'Initial Funding'),
        (P2P_TRANSFER, 'P2P Transfer'),
        (MERCHANT_SETTLEMENT, 'Merchant Settlement'),
        (REVERSAL, 'Reversal'),
    ]


class PostingDirection:
    DEBIT = 'DEBIT'
    CREDIT = 'CREDIT'

    CHOICES = [
        (DEBIT, 'Debit'),
        (CREDIT, 'Credit'),
    ]



class WalletAccount(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization_id = models.UUIDField(db_index=True)
    owner_user_id = models.UUIDField(null=True, blank=True, db_index=True)
    account_number = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=64)
    account_type = models.CharField(
        max_length=16,
        choices=AccountType.CHOICES,
        default=AccountType.USER_WALLET,
        db_index=True,
    )
    currency = models.CharField(
        max_length=3,
        choices=CurrencyCode.CHOICES,
        default=CurrencyCode.USD,
        db_index=True,
    )
    cached_balance = models.DecimalField(
        max_digits=20,
        decimal_places=4,
        default=Decimal('0.0000'),
    )
    optimistic_version = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=16,
        choices=AccountStatus.CHOICES,
        default=AccountStatus.ACTIVE,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'ledger_wallet_account'
        ordering = ['-created_at']
        indexes = [
            models.Index(
                fields=['organization_id', 'currency'],
                name='idx_wallet_org_currency',
            ),
            models.Index(
                fields=['organization_id', 'owner_user_id'],
                name='idx_wallet_org_owner',
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(account_type=AccountType.ASSET_VAULT)
                    | Q(cached_balance__gte=Decimal('0.0000'))
                ),
                name='chk_wallet_non_negative_balance',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.account_number} ({self.currency} {self.cached_balance})'


class JournalEntry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization_id = models.UUIDField(db_index=True)
    reference_code = models.CharField(max_length=64, unique=True, db_index=True)
    entry_type = models.CharField(
        max_length=32,
        choices=JournalEntryType.CHOICES,
        db_index=True,
    )
    currency = models.CharField(
        max_length=3,
        choices=CurrencyCode.CHOICES,
    )
    description = models.CharField(max_length=255, blank=True, default='')
    is_immutable = models.BooleanField(default=True)
    posted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'ledger_journal_entry'
        ordering = ['-posted_at']
        indexes = [
            models.Index(
                fields=['organization_id', '-posted_at'],
                name='idx_journal_org_posted',
            ),
        ]

    def __str__(self) -> str:
        return f'Journal {self.reference_code} ({self.entry_type} - {self.currency})'


class LedgerPosting(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    journal_entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.PROTECT,
        related_name='postings',
    )
    wallet_account = models.ForeignKey(
        WalletAccount,
        on_delete=models.PROTECT,
        related_name='postings',
    )
    direction = models.CharField(
        max_length=8,
        choices=PostingDirection.CHOICES,
        db_index=True,
    )
    amount = models.DecimalField(
        max_digits=20,
        decimal_places=4,
        validators=[MinValueValidator(Decimal('0.0001'))],
    )
    running_balance_snapshot = models.DecimalField(
        max_digits=20,
        decimal_places=4,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'ledger_posting'
        ordering = ['created_at']
        indexes = [
            models.Index(
                fields=['wallet_account', '-created_at'],
                name='idx_posting_wallet_created',
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=Decimal('0.0000')),
                name='chk_ledger_posting_amount_positive',
            ),
        ]

    def __str__(self) -> str:
        return (
            f'{self.direction} {self.amount} on {self.wallet_account_id} '
            f'(bal={self.running_balance_snapshot})'
        )

