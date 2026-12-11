from decimal import Decimal
from rest_framework import serializers

from modules.ledger.models import (
    CurrencyCode,
    JournalEntry,
    LedgerPosting,
    WalletAccount,
)



class WalletAccountOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = WalletAccount
        fields = [
            'id',
            'organization_id',
            'owner_user_id',
            'account_number',
            'name',
            'account_type',
            'currency',
            'cached_balance',
            'optimistic_version',
            'status',
            'created_at',
            'updated_at',
        ]



class WalletCreateInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=64)
    currency = serializers.ChoiceField(
        choices=CurrencyCode.CHOICES,
        default=CurrencyCode.USD,
        required=False,
    )



class WalletFundInputSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=20,
        decimal_places=4,
        min_value=Decimal('0.0001'),
    )
    reference_code = serializers.CharField(max_length=64)
    description = serializers.CharField(
        max_length=255,
        required=False,
        default='Initial wallet deposit',
    )



class LedgerPostingOutputSerializer(serializers.ModelSerializer):
    journal_entry_id = serializers.UUIDField(source='journal_entry.id', read_only=True)
    reference_code = serializers.CharField(source='journal_entry.reference_code', read_only=True)
    entry_type = serializers.CharField(source='journal_entry.entry_type', read_only=True)
    description = serializers.CharField(source='journal_entry.description', read_only=True)

    class Meta:
        model = LedgerPosting
        fields = [
            'id',
            'journal_entry_id',
            'reference_code',
            'entry_type',
            'direction',
            'amount',
            'running_balance_snapshot',
            'description',
            'created_at',
        ]



class JournalEntryOutputSerializer(serializers.ModelSerializer):
    postings = LedgerPostingOutputSerializer(many=True, read_only=True)

    class Meta:
        model = JournalEntry
        fields = [
            'id',
            'organization_id',
            'reference_code',
            'entry_type',
            'currency',
            'description',
            'is_immutable',
            'posted_at',
            'postings',
        ]


