"""Failing regression test for missing order KeyError bug."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app_billing.orders import get_order_status


def test_existing_order():
    assert get_order_status("ORD-101") == "PAID"


def test_missing_order_returns_not_found():
    assert get_order_status("ORD-999") == "NOT_FOUND"
