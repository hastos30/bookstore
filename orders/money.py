from decimal import Decimal


def to_minor_units(amount: Decimal) -> int:
    """Convert an amount in hryvnias to kopiykas (Stripe "minor units").

    Stripe expects integer amounts: 450.00 UAH -> 45000.

    Raises ValueError if the amount has more than two decimal places,
    because silently rounding money hides bugs instead of fixing them.
    """
    minor_units = amount * 100

    if minor_units != minor_units.to_integral_value():
        raise ValueError(f"Amount {amount} cannot be expressed in minor units")

    return int(minor_units)
