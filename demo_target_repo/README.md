# FlakyGuard Demo Target Repository (`app_billing`)

Real buggy Python modules and failing `pytest` cases used to demonstrate live CI failure trace triage, patch generation (`git apply --check`), 4-tier test validation gates, and Responsible AI factual verification.

## Scenarios Included
1. `ci_tests/test_checkout.py` -> `AttributeError` in `app_billing/checkout.py` (`process_cart`)
2. `ci_tests/test_discounts.py` -> `ZeroDivisionError` in `app_billing/discounts.py` (`calculate_discount_percent`)
3. `ci_tests/test_orders.py` -> `KeyError` in `app_billing/orders.py` (`get_order_status`)
4. `ci_tests/test_flaky_lock.py` -> `TimeoutError` lock contention (classified as `flaky_test` -> Quarantine)

## Quick Test
```bash
pytest -v demo_target_repo/ci_tests/test_discounts.py
```
