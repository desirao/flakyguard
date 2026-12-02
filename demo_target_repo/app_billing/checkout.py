"""Checkout service with an intentional None-guard regression for live CI demo."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class UserProfile:
    customer_id: str
    email: str


@dataclass
class ShoppingCart:
    cart_id: str
    total_amount: float
    user: Optional[UserProfile] = None


def process_cart(cart: Optional[ShoppingCart]) -> str:
    """Process checkout cart and return the billing customer ID."""
    # Intentional bug: fails with AttributeError when cart or cart.user is None
    user_id = cart.user.customer_id
    return f"charged:{user_id}:{cart.total_amount:.2f}"
