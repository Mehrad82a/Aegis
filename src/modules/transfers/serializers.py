from decimal import Decimal
from rest_framework import serializers

from modules.transfers.models import TransferRequest


class TransferOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransferRequest
        fields = [
            'id',
            'organization_id',
            'initiator_user_id',
            'idempotency_key',
            'reference_code',
            'sender_wallet_id',
            'receiver_wallet_id',
            'sender_account_number_snapshot',
            'receiver_account_number_snapshot',
            'amount',
            'currency',
            'status',
            'failure_reason',
            'fraud_risk_score',
            'journal_entry_id',
            'reversal_journal_entry_id',
            'description',
            'created_at',
            'updated_at',
        ]


class TransferCreateInputSerializer(serializers.Serializer):
    idempotency_key = serializers.CharField(max_length=64)
    sender_wallet_id = serializers.UUIDField()
    receiver_wallet_id = serializers.UUIDField()
    amount = serializers.DecimalField(
        max_digits=20,
        decimal_places=4,
        min_value=Decimal('0.0001'),
    )
    currency = serializers.ChoiceField(
        choices=[('USD', 'USD'), ('EUR', 'EUR'), ('GBP', 'GBP')],
        default='USD',
        required=False,
    )
    description = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default='',
    )


class TransferReverseInputSerializer(serializers.Serializer):
    reason = serializers.CharField(
        max_length=255,
        required=False,
        default='Transfer reversed by authorized operator.',
    )


