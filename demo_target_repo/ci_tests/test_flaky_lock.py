"""Simulated flaky test with intermittent lock timeout."""


def test_payment_lock_acquisition():
    raise TimeoutError("Request timed out after 5000ms waiting for lock on card_id=9871")
