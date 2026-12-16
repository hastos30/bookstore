from decimal import Decimal

import pytest

from orders.money import to_minor_units


# Generated with AI (code review follow-up, see AI_REVIEW.md)
@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (Decimal("450.00"), 45000),
        (Decimal("19.90"), 1990),
        (Decimal("0.01"), 1),
        (Decimal("1000"), 100000),
    ],
)
def test_to_minor_units_converts_hryvnias_to_kopiykas(amount, expected):
    assert to_minor_units(amount) == expected


# Generated with AI (code review follow-up, see AI_REVIEW.md)
def test_to_minor_units_rejects_fractional_kopiykas():
    with pytest.raises(ValueError):
        to_minor_units(Decimal("10.005"))
