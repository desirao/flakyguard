"""Order lookup service with an intentional KeyError bug for live CI demo."""

from typing import Dict

ORDERS_DB: Dict[str, Dict[str, str]] = {
    "ORD-101": {"status": "PAID", "tier": "express"},
    "ORD-102": {"status": "SHIPPED", "tier": "standard"},
}


def get_order_status(order_id: str) -> str:
    """Fetch current fulfillment status for an order ID."""
    # Intentional bug: raises KeyError when order_id does not exist in ORDERS_DB
    return ORDERS_DB[order_id]["status"]
