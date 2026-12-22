"""Pricing rules (spec §9). Pure functions: no database access.

Fictional educational rules, not real tax or commercial regulations.

Rounding: every money value is rounded to 2 decimals with ROUND_HALF_UP.
Tax is calculated once on the order's post-coupon subtotal (not per line).
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0.00")
MIN_ORDER_SUBTOTAL = Decimal("200.00")  # BR-PRICE-007 (before coupon)
SHIPPING_FEE = Decimal("99.00")  # BR-PRICE-008
FREE_SHIPPING_THRESHOLD = Decimal("999.00")  # BR-PRICE-008 (post-coupon)
TAX_RATE = Decimal("0.18")  # BR-PRICE-009


def money(value) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def effective_price(original_price: Decimal, discount_percent: int) -> Decimal:
    """BR-PROD-008: original price minus product discount, rounded half-up."""
    return money(Decimal(original_price) * (Decimal(100) - Decimal(discount_percent)) / Decimal(100))


@dataclass(frozen=True)
class CouponRule:
    code: str
    kind: str  # PERCENT | FLAT | FREESHIP
    value: Decimal
    min_subtotal: Decimal
    max_discount: Decimal | None
    starts_at: datetime | None
    expires_at: datetime | None
    is_active: bool


class CouponRejected(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def check_coupon(coupon: CouponRule, subtotal: Decimal, now: datetime) -> None:
    """Raises CouponRejected if the coupon can't be used (BR-PRICE-006)."""
    if not coupon.is_active:
        raise CouponRejected("COUPON_INACTIVE", f"Coupon {coupon.code} is not active.")
    if coupon.starts_at and now < coupon.starts_at:
        raise CouponRejected("COUPON_NOT_STARTED", f"Coupon {coupon.code} is not valid yet.")
    if coupon.expires_at and now >= coupon.expires_at:
        raise CouponRejected("COUPON_EXPIRED", f"Coupon {coupon.code} has expired.")
    if subtotal < coupon.min_subtotal:
        raise CouponRejected(
            "COUPON_MIN_SUBTOTAL",
            f"Coupon {coupon.code} needs a minimum subtotal of ₹{coupon.min_subtotal:,.2f}.",
        )


def coupon_discount(coupon: CouponRule, subtotal: Decimal) -> Decimal:
    if coupon.kind == "PERCENT":
        discount = money(subtotal * coupon.value / Decimal(100))
        if coupon.max_discount is not None:
            discount = min(discount, coupon.max_discount)
    elif coupon.kind == "FLAT":
        discount = money(coupon.value)
    else:  # FREESHIP gives free shipping, not money off
        discount = ZERO
    return min(discount, subtotal)  # never more than the subtotal


@dataclass(frozen=True)
class PriceBreakdown:
    subtotal: Decimal
    product_savings: Decimal
    coupon_code: str | None
    coupon_discount: Decimal
    net_subtotal: Decimal
    tax: Decimal
    shipping: Decimal
    total: Decimal
    meets_minimum_order: bool

    def as_dict(self) -> dict:
        return {
            "subtotal": self.subtotal,
            "product_savings": self.product_savings,
            "coupon_code": self.coupon_code,
            "coupon_discount": self.coupon_discount,
            "net_subtotal": self.net_subtotal,
            "tax": self.tax,
            "shipping": self.shipping,
            "total": self.total,
            "minimum_order_subtotal": MIN_ORDER_SUBTOTAL,
            "meets_minimum_order": self.meets_minimum_order,
        }


def calculate(
    lines: list[tuple[Decimal, Decimal, int]], coupon: CouponRule | None = None
) -> PriceBreakdown:
    """lines = [(original_unit_price, effective_unit_price, quantity), ...].

    The coupon must already have passed `check_coupon`.
    """
    subtotal = money(sum((eff * qty for _, eff, qty in lines), ZERO))  # BR-PRICE-001
    list_total = money(sum((orig * qty for orig, _, qty in lines), ZERO))
    discount = coupon_discount(coupon, subtotal) if coupon else ZERO
    net = money(subtotal - discount)
    free_ship = net >= FREE_SHIPPING_THRESHOLD or (coupon is not None and coupon.kind == "FREESHIP")
    shipping = ZERO if (free_ship or not lines) else SHIPPING_FEE
    tax = money(net * TAX_RATE)
    total = max(money(net + tax + shipping), ZERO)  # BR-PRICE-010
    return PriceBreakdown(
        subtotal=subtotal,
        product_savings=money(list_total - subtotal),
        coupon_code=coupon.code if coupon else None,
        coupon_discount=discount,
        net_subtotal=net,
        tax=tax,
        shipping=shipping,
        total=total,
        meets_minimum_order=subtotal >= MIN_ORDER_SUBTOTAL,
    )
