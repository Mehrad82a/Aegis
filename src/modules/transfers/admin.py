from django.contrib import admin

from modules.transfers.models import TransferRequest



@admin.register(TransferRequest)
class TransferRequestAdmin(admin.ModelAdmin):
    list_display = [
        'reference_code',
        'status',
        'amount',
        'currency',
        'sender_account_number_snapshot',
        'receiver_account_number_snapshot',
        'fraud_risk_score',
        'created_at',
    ]
    list_filter = ['status', 'currency']
    search_fields = [
        'reference_code',
        'idempotency_key',
        'sender_account_number_snapshot',
        'receiver_account_number_snapshot',
    ]
    readonly_fields = [
        'id',
        'organization_id',
        'initiator_user_id',
        'idempotency_key',
        'reference_code',
        'journal_entry_id',
        'reversal_journal_entry_id',
        'created_at',
        'updated_at',
    ]



