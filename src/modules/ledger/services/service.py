from dataclasses import dataclass
from decimal import Decimal
import secrets
from typing import List, Optional, Sequence
from uuid import UUID
from django.core.cache import cache
from django.db import transaction
from rest_framework.exceptions import NotFound, ValidationError

from modules.ledger.models import (
    AccountStatus,
    AccountType,
    JournalEntry,
    JournalEntryType,
    LedgerPosting,
    PostingDirection,
    WalletAccount,
)
from modules.ledger.selectors.selector import wallet_balance_cache_key
from modules.ledger.services.exceptions import (
    InactiveWalletError,
    InsufficientFundsError,
    UnbalancedJournalEntryError,
    WalletCurrencyMismatchError,
)
from shared_kernel.money import Money, MoneyError


@dataclass(frozen=True)
class PostingLeg:
    """
    Immutable value object describing a single DEBIT or CREDIT leg
    to be atomically recorded in a JournalEntry.
    """

    wallet_id: UUID
    direction: str
    money: Money


class LedgerService:
    """
    Core Double-Entry Accounting Engine.
    Enforces:
    - Sum(DEBIT) == Sum(CREDIT) on every JournalEntry.
    - Deterministic UUID lock ordering (SELECT ... FOR UPDATE ... ORDER BY id).
    - Non-negative balance enforcement for standard USER_WALLET accounts.
    - Post-commit Redis cache invalidation.
    """


    @staticmethod
    def _generate_account_number(currency: str) -> str:
        random_hex = secrets.token_hex(4).upper()
        return f'AEG-{currency.upper()}-{random_hex}'


    @classmethod
    def create_wallet_account(
        cls,
        *,
        organization_id: UUID,
        owner_user_id: Optional[UUID],
        name: str,
        currency: str = 'USD',
        account_type: str = AccountType.USER_WALLET,
    ) -> WalletAccount:
        try:
            Money.zero(currency=currency)
        except MoneyError as exc:
            raise ValidationError({'currency': str(exc)}) from exc

        normalized_currency = currency.strip().upper()
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValidationError({'name': 'Wallet name cannot be blank.'})

        return WalletAccount.objects.create(
            organization_id=organization_id,
            owner_user_id=owner_user_id,
            account_number=cls._generate_account_number(normalized_currency),
            name=cleaned_name,
            account_type=account_type,
            currency=normalized_currency,
            cached_balance=Decimal('0.0000'),
            optimistic_version=0,
            status=AccountStatus.ACTIVE,
        )


    @classmethod
    def get_or_create_system_vault(
        cls,
        *,
        organization_id: UUID,
        currency: str,
    ) -> WalletAccount:
        normalized_currency = currency.strip().upper()
        vault = WalletAccount.objects.filter(
            organization_id=organization_id,
            account_type=AccountType.ASSET_VAULT,
            currency=normalized_currency,
        ).first()

        if vault is not None:
            return vault

        return cls.create_wallet_account(
            organization_id=organization_id,
            owner_user_id=None,
            name=f'System Clearing Vault ({normalized_currency})',
            currency=normalized_currency,
            account_type=AccountType.ASSET_VAULT,
        )


    @classmethod
    def post_journal_entry(
        cls,
        *,
        organization_id: UUID,
        reference_code: str,
        entry_type: str,
        currency: str,
        postings: Sequence[PostingLeg],
        description: str = '',
    ) -> JournalEntry:
        cleaned_ref = reference_code.strip()
        if not cleaned_ref:
            raise ValidationError({'reference_code': 'Reference code cannot be blank.'})

        if len(postings) < 2:
            raise UnbalancedJournalEntryError(
                'A double-entry journal entry requires at least two posting legs.'
            )

        normalized_currency = currency.strip().upper()
        debit_total = Money.zero(normalized_currency)
        credit_total = Money.zero(normalized_currency)

        for leg in postings:
            if leg.money.currency != normalized_currency:
                raise WalletCurrencyMismatchError(
                    f'Posting currency {leg.money.currency} does not match '
                    f'journal entry currency {normalized_currency}.'
                )
            if not leg.money.is_positive():
                raise ValidationError({'amount': 'Posting amount must be strictly positive.'})

            if leg.direction == PostingDirection.DEBIT:
                debit_total = debit_total + leg.money
            elif leg.direction == PostingDirection.CREDIT:
                credit_total = credit_total + leg.money
            else:
                raise ValidationError({'direction': f'Invalid posting direction: {leg.direction}'})

        if debit_total != credit_total:
            raise UnbalancedJournalEntryError(
                f'Unbalanced journal entry: debits={debit_total} != credits={credit_total}'
            )

        sorted_wallet_ids = sorted({leg.wallet_id for leg in postings})

        with transaction.atomic():
            existing_entry = (
                JournalEntry.objects.prefetch_related('postings')
                .filter(reference_code=cleaned_ref)
                .first()
            )
            if existing_entry is not None:
                return existing_entry

            # Deterministic Lock Ordering prevents AB-BA deadlocks across concurrent transactions
            locked_wallets = list(
                WalletAccount.objects.select_for_update()
                .filter(id__in=sorted_wallet_ids, organization_id=organization_id)
                .order_by('id')
            )
            wallet_map = {wallet.id: wallet for wallet in locked_wallets}

            if len(wallet_map) != len(sorted_wallet_ids):
                missing_ids = [str(wid) for wid in sorted_wallet_ids if wid not in wallet_map]
                raise NotFound(
                    f'One or more wallet accounts were not found in organization: {missing_ids}'
                )

            for wallet in locked_wallets:
                if wallet.status != AccountStatus.ACTIVE:
                    raise InactiveWalletError(
                        f'Wallet {wallet.account_number} is {wallet.status} and cannot transact.'
                    )
                if wallet.currency != normalized_currency:
                    raise WalletCurrencyMismatchError(
                        f'Wallet {wallet.account_number} currency {wallet.currency} '
                        f'does not match {normalized_currency}.'
                    )

            journal_entry = JournalEntry.objects.create(
                organization_id=organization_id,
                reference_code=cleaned_ref,
                entry_type=entry_type,
                currency=normalized_currency,
                description=description.strip(),
                is_immutable=True,
            )

            posting_records: List[LedgerPosting] = []
            for leg in postings:
                wallet = wallet_map[leg.wallet_id]
                current_balance = Money(wallet.cached_balance, wallet.currency)

                if leg.direction == PostingDirection.CREDIT:
                    new_balance = current_balance + leg.money
                else:
                    new_balance = current_balance - leg.money
                    if wallet.account_type != AccountType.ASSET_VAULT and new_balance.is_negative():
                        raise InsufficientFundsError(
                            f'Wallet {wallet.account_number} has insufficient funds '
                            f'(available={current_balance}, requested={leg.money}).'
                        )

                wallet.cached_balance = new_balance.amount
                wallet.optimistic_version += 1

                posting_records.append(
                    LedgerPosting(
                        journal_entry=journal_entry,
                        wallet_account=wallet,
                        direction=leg.direction,
                        amount=leg.money.amount,
                        running_balance_snapshot=new_balance.amount,
                    )
                )

            LedgerPosting.objects.bulk_create(posting_records)
            for wallet in wallet_map.values():
                wallet.save(update_fields=['cached_balance', 'optimistic_version', 'updated_at'])

            def invalidate_wallet_caches() -> None:
                for wid in sorted_wallet_ids:
                    cache.delete(wallet_balance_cache_key(wid))

            transaction.on_commit(invalidate_wallet_caches)

        return journal_entry


    @classmethod
    def fund_wallet(
        cls,
        *,
        organization_id: UUID,
        wallet_id: UUID,
        amount: Decimal | str,
        reference_code: str,
        description: str = 'Initial wallet deposit',
    ) -> JournalEntry:
        target_wallet = WalletAccount.objects.filter(
            id=wallet_id,
            organization_id=organization_id,
        ).first()
        if target_wallet is None:
            raise NotFound('Target wallet account not found in your organization.')

        try:
            funding_money = Money(amount, target_wallet.currency)
        except MoneyError as exc:
            raise ValidationError({'amount': str(exc)}) from exc

        if not funding_money.is_positive():
            raise ValidationError({'amount': 'Funding amount must be greater than zero.'})

        with transaction.atomic():
            vault = cls.get_or_create_system_vault(
                organization_id=organization_id,
                currency=target_wallet.currency,
            )

            return cls.post_journal_entry(
                organization_id=organization_id,
                reference_code=reference_code,
                entry_type=JournalEntryType.INITIAL_FUNDING,
                currency=target_wallet.currency,
                description=description,
                postings=[
                    PostingLeg(
                        wallet_id=vault.id,
                        direction=PostingDirection.DEBIT,
                        money=funding_money,
                    ),
                    PostingLeg(
                        wallet_id=target_wallet.id,
                        direction=PostingDirection.CREDIT,
                        money=funding_money,
                    ),
                ],
            )

