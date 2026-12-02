"""Failing regression test for zero-division bug in discount calculator."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app_billing.discounts import calculate_discount_percent


def test_discount_normal_cart():
    assert calculate_discount_percent(25.0, 100.0) == 25.0


def test_discount_zero_total_price():
    assert calculate_discount_percent(10.0, 0.0) == 0.0
