from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from typing import Union


SUPPORTED_CURRENCIES = frozenset({'USD', 'EUR', 'GBP'})
MONEY_QUANTIZE_EXP = Decimal('0.0001')



class MoneyError(ValueError):
    """Base exception for all monetary value object violations."""


class CurrencyMismatchError(MoneyError):
    """Raised when attempting arithmetic or comparison between different currencies."""


class InvalidMoneyAmountError(MoneyError):
    """Raised when an invalid or float-based amount is passed to Money."""


class UnsupportedCurrencyError(MoneyError):
    """Raised when an unsupported ISO-4217 currency code is used."""


@dataclass(frozen=True)
class Money:
    """
    Immutable FinTech Value Object representing a monetary amount and ISO-4217 currency.
    Strictly forbids float inputs and enforces 4-decimal-place Banker's Rounding (ROUND_HALF_EVEN).
    """

    amount: Decimal
    currency: str

    def __init__(self, amount: Union[Decimal, str, int], currency: str = 'USD') -> None:
        if isinstance(amount, float):
            raise InvalidMoneyAmountError(
                'Float values are strictly prohibited for Money due to IEEE 754 precision loss. '
                'Use Decimal or string instead.'
            )

        normalized_currency = str(currency).strip().upper()
        if normalized_currency not in SUPPORTED_CURRENCIES:
            raise UnsupportedCurrencyError(
                f'Unsupported currency: {normalized_currency}. '
                f'Supported currencies: {sorted(SUPPORTED_CURRENCIES)}'
            )

        try:
            raw_decimal = Decimal(str(amount))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise InvalidMoneyAmountError(f'Invalid monetary amount: {amount}') from exc

        if raw_decimal.is_nan() or raw_decimal.is_infinite():
            raise InvalidMoneyAmountError('Monetary amount cannot be NaN or Infinite.')

        quantized_amount = raw_decimal.quantize(MONEY_QUANTIZE_EXP, rounding=ROUND_HALF_EVEN)

        object.__setattr__(self, 'amount', quantized_amount)
        object.__setattr__(self, 'currency', normalized_currency)


    @classmethod
    def zero(cls, currency: str = 'USD') -> 'Money':
        return cls(Decimal('0.0000'), currency=currency)


    def _assert_same_currency(self, other: 'Money') -> None:
        if not isinstance(other, Money):
            raise TypeError(f'Expected Money instance, got {type(other).__name__}')
        if self.currency != other.currency:
            raise CurrencyMismatchError(
                f'Cannot operate on different currencies: {self.currency} vs {other.currency}'
            )

    def __add__(self, other: 'Money') -> 'Money':
        self._assert_same_currency(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: 'Money') -> 'Money':
        self._assert_same_currency(other)
        return Money(self.amount - other.amount, self.currency)

    def __lt__(self, other: 'Money') -> bool:
        self._assert_same_currency(other)
        return self.amount < other.amount

    def __le__(self, other: 'Money') -> bool:
        self._assert_same_currency(other)
        return self.amount <= other.amount

    def __gt__(self, other: 'Money') -> bool:
        self._assert_same_currency(other)
        return self.amount > other.amount

    def __ge__(self, other: 'Money') -> bool:
        self._assert_same_currency(other)
        return self.amount >= other.amount

    def is_positive(self) -> bool:
        return self.amount > Decimal('0.0000')

    def is_zero(self) -> bool:
        return self.amount == Decimal('0.0000')

    def is_negative(self) -> bool:
        return self.amount < Decimal('0.0000')

    def to_str(self) -> str:
        return f'{self.amount:.4f}'

    def __str__(self) -> str:
        return f'{self.amount:.4f} {self.currency}'



