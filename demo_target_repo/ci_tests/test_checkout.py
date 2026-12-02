"""Failing regression test for checkout None-user bug."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app_billing.checkout import ShoppingCart, UserProfile, process_cart


def test_process_cart_valid_user():
    cart = ShoppingCart(cart_id="C-1", total_amount=49.99, user=UserProfile("CUS-9", "a@b.com"))
    assert process_cart(cart) == "charged:CUS-9:49.99"


def test_process_cart_anonymous_guest_raises_value_error():
    guest_cart = ShoppingCart(cart_id="C-2", total_amount=19.50, user=None)
    try:
        process_cart(guest_cart)
        assert False, "Expected ValueError for anonymous cart"
    except ValueError as exc:
        assert "cart user" in str(exc).lower()
