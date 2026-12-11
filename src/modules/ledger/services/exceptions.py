from rest_framework.exceptions import APIException


class LedgerDomainError(APIException):
    status_code = 400
    default_detail = 'A ledger accounting invariant was violated.'
    default_code = 'ledger_error'


class UnbalancedJournalEntryError(LedgerDomainError):
    status_code = 400
    default_detail = 'Double-entry invariant violated: total debits must equal total credits.'
    default_code = 'unbalanced_journal_entry'


class InsufficientFundsError(LedgerDomainError):
    status_code = 422
    default_detail = 'Wallet account has insufficient available balance for this debit.'
    default_code = 'insufficient_funds'


class InactiveWalletError(LedgerDomainError):
    status_code = 400
    default_detail = 'Wallet account is not active and cannot accept postings.'
    default_code = 'inactive_wallet'


class WalletCurrencyMismatchError(LedgerDomainError):
    status_code = 400
    default_detail = 'Wallet account currency does not match the journal entry currency.'
    default_code = 'wallet_currency_mismatch'


