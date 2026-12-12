from dataclasses import FrozenInstanceError
from decimal import Decimal
import pytest

from shared_kernel.money import (
    CurrencyMismatchError,
    InvalidMoneyAmountError,
    Money,
    UnsupportedCurrencyError,
)


@pytest.mark.unit
def test_money_enforces_bankers_rounding_to_four_decimals() -> None:
    even_down = Money('10.00005', 'USD')
    even_up = Money('10.00015', 'USD')

    assert even_down.amount == Decimal('10.0000')
    assert even_up.amount == Decimal('10.0002')
    assert even_up.to_str() == '10.0002'
    assert str(even_up) == '10.0002 USD'



@pytest.mark.unit
def test_money_rejects_float_inputs() -> None:
    with pytest.raises(InvalidMoneyAmountError, match='Float values are strictly prohibited'):
        Money(12.50, 'USD')  # type: ignore[arg-type]



@pytest.mark.unit
@pytest.mark.parametrize('bad_amount', ['not-a-number', 'NaN', 'Infinity', '-Infinity'])
def test_money_rejects_invalid_or_non_finite_amounts(bad_amount: str) -> None:
    with pytest.raises(InvalidMoneyAmountError):
        Money(bad_amount, 'USD')



@pytest.mark.unit
def test_money_rejects_unsupported_currency() -> None:
    with pytest.raises(UnsupportedCurrencyError, match='Unsupported currency'):
        Money('100.00', 'XYZ')



@pytest.mark.unit
def test_money_arithmetic_and_currency_mismatch() -> None:
    usd_100 = Money('100.00', 'usd')
    usd_25 = Money('25.50', 'USD')
    eur_50 = Money('50.00', 'EUR')

    assert (usd_100 + usd_25) == Money('125.5000', 'USD')
    assert (usd_100 - usd_25) == Money('74.5000', 'USD')
    assert usd_100 > usd_25
    assert Money.zero('USD').is_zero()

    with pytest.raises(CurrencyMismatchError):
        _ = usd_100 + eur_50

    with pytest.raises(CurrencyMismatchError):
        _ = usd_100 < eur_50



@pytest.mark.unit
def test_money_is_immutable() -> None:
    m = Money('50.00', 'GBP')
    with pytest.raises(FrozenInstanceError):
        m.amount = Decimal('99.00')  # type: ignore[misc]



