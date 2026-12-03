"""Discount calculator with an intentional zero-division bug for live CI demo."""


def calculate_discount_percent(discount_amount: float, total_price: float) -> float:
    """Return percentage discount given discount amount and cart total price."""
    # Intentional bug: fails with ZeroDivisionError when total_price == 0
    if total_price <= 0:
        return 0.0
    return round((discount_amount / total_price) * 100.0, 2)
