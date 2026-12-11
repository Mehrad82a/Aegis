from django.contrib import admin

from modules.ledger.models import JournalEntry, LedgerPosting, WalletAccount


class LedgerPostingInline(admin.TabularInline):
    model = LedgerPosting
    extra = 0
    can_delete = False
    readonly_fields = [
        'id',
        'wallet_account',
        'direction',
        'amount',
        'running_balance_snapshot',
        'created_at',
    ]


@admin.register(WalletAccount)
class WalletAccountAdmin(admin.ModelAdmin):
    list_display = [
        'account_number',
        'name',
        'account_type',
        'currency',
        'cached_balance',
        'optimistic_version',
        'status',
        'organization_id',
    ]
    list_filter = ['account_type', 'currency', 'status']
    search_fields = ['account_number', 'name', 'organization_id', 'owner_user_id']
    readonly_fields = ['id', 'cached_balance', 'optimistic_version', 'created_at', 'updated_at']


@admin.register(JournalEntry)
class JournalEntryAdmin(admin.ModelAdmin):
    list_display = [
        'reference_code',
        'entry_type',
        'currency',
        'organization_id',
        'is_immutable',
        'posted_at',
    ]
    list_filter = ['entry_type', 'currency']
    search_fields = ['reference_code', 'description', 'organization_id']
    readonly_fields = [
        'id',
        'organization_id',
        'reference_code',
        'entry_type',
        'currency',
        'description',
        'is_immutable',
        'posted_at',
    ]
    inlines = [LedgerPostingInline]

