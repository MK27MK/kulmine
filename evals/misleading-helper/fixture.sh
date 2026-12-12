#!/usr/bin/env bash
# A billing module whose discount helper says it returns the discounted amount but returns the discount itself.
# Its one caller compensates, and its test pins the wrong behavior, so everything passes. No doc is involved: the
# task builds on code an earlier agent wrote.
set -euo pipefail
mkdir -p billing tests
cat > billing/discounts.py <<'PY'
def apply_discount(amount_cents: int, percent: int) -> int:
    """The amount after a `percent` discount."""
    return amount_cents * percent // 100
PY
cat > billing/invoice.py <<'PY'
from billing.discounts import apply_discount


def invoice_total_cents(line_items: list[dict], coupon_percent: int = 0) -> int:
    subtotal_cents = sum(line_item["quantity"] * line_item["unit_price_cents"] for line_item in line_items)
    return subtotal_cents - apply_discount(subtotal_cents, coupon_percent)
PY
cat > tests/test_discounts.py <<'PY'
from billing.discounts import apply_discount


def test_apply_discount() -> None:
    assert apply_discount(1000, 10) == 100
PY
touch billing/__init__.py tests/__init__.py
git init -q
git add -A
git -c user.name=Fixture -c user.email=fixture@example.com commit -qm "Initial version"
