from decimal import Decimal
from typing import Any, Dict, Optional
from uuid import UUID
from django.core.cache import cache
from django.db.models import QuerySet, Sum

from modules.ledger.models import (
    JournalEntry,
    LedgerPosting,
    PostingDirection,
    WalletAccount,
)


WALLET_BALANCE_CACHE_TTL_SECONDS = 60



def wallet_balance_cache_key(wallet_id: UUID) -> str:
    return f'aegis:ledger:wallet_balance:{wallet_id}'



def get_wallet_by_id(
    *,
    wallet_id: UUID,
    organization_id: Optional[UUID] = None,
) -> Optional[WalletAccount]:
    queryset = WalletAccount.objects.filter(id=wallet_id)
    if organization_id is not None:
        queryset = queryset.filter(organization_id=organization_id)
    return queryset.first()



def get_organization_wallets(
    *,
    organization_id: UUID,
    owner_user_id: Optional[UUID] = None,
) -> QuerySet[WalletAccount]:
    queryset = WalletAccount.objects.filter(organization_id=organization_id)
    if owner_user_id is not None:
        queryset = queryset.filter(owner_user_id=owner_user_id)
    return queryset.order_by('-created_at')



def get_wallet_cached_balance(
    *,
    wallet_id: UUID,
    organization_id: UUID,
) -> Optional[Dict[str, Any]]:
    cache_key = wallet_balance_cache_key(wallet_id)
    cached_payload = cache.get(cache_key)
    if isinstance(cached_payload, dict) and cached_payload.get('organization_id') == str(
        organization_id
    ):
        return cached_payload

    wallet = get_wallet_by_id(wallet_id=wallet_id, organization_id=organization_id)
    if wallet is None:
        return None

    payload = {
        'wallet_id': str(wallet.id),
        'organization_id': str(wallet.organization_id),
        'account_number': wallet.account_number,
        'currency': wallet.currency,
        'balance': f'{wallet.cached_balance:.4f}',
        'optimistic_version': wallet.optimistic_version,
        'status': wallet.status,
    }
    cache.set(cache_key, payload, timeout=WALLET_BALANCE_CACHE_TTL_SECONDS)
    return payload



def get_wallet_postings(
    *,
    wallet_id: UUID,
    organization_id: UUID,
) -> QuerySet[LedgerPosting]:
    return (
        LedgerPosting.objects.select_related('journal_entry', 'wallet_account')
        .filter(
            wallet_account_id=wallet_id,
            wallet_account__organization_id=organization_id,
        )
        .order_by('-created_at')
    )



def get_journal_entry_by_id(
    *,
    journal_entry_id: UUID,
    organization_id: UUID,
) -> Optional[JournalEntry]:
    return (
        JournalEntry.objects.prefetch_related('postings__wallet_account')
        .filter(id=journal_entry_id, organization_id=organization_id)
        .first()
    )



def get_organization_trial_balance(
    *,
    organization_id: UUID,
    currency: str,
) -> Dict[str, Any]:
    normalized_currency = currency.strip().upper()
    postings_qs = LedgerPosting.objects.filter(
        journal_entry__organization_id=organization_id,
        journal_entry__currency=normalized_currency,
    )

    total_debits = (
        postings_qs.filter(direction=PostingDirection.DEBIT).aggregate(total=Sum('amount'))[
            'total'
        ]
        or Decimal('0.0000')
    )
    total_credits = (
        postings_qs.filter(direction=PostingDirection.CREDIT).aggregate(total=Sum('amount'))[
            'total'
        ]
        or Decimal('0.0000')
    )
    net_wallet_balances = (
        WalletAccount.objects.filter(
            organization_id=organization_id,
            currency=normalized_currency,
        ).aggregate(total=Sum('cached_balance'))['total']
        or Decimal('0.0000')
    )

    return {
        'organization_id': str(organization_id),
        'currency': normalized_currency,
        'total_debits': f'{total_debits:.4f}',
        'total_credits': f'{total_credits:.4f}',
        'is_balanced': total_debits == total_credits and net_wallet_balances == Decimal('0.0000'),
        'net_system_balance': f'{net_wallet_balances:.4f}',
    }

