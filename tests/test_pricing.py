"""Unit tests for pricing rules (spec §9). No database."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest

from app.services import pricing
from app.services.pricing import CouponRejected, CouponRule

NOW = datetime(2026, 12, 1, tzinfo=UTC)


def coupon(code, kind, value="0", minimum="0", cap=None, active=True, expires=None):
    return CouponRule(code, kind, D(value), D(minimum), D(cap) if cap else None, None, expires, active)


SAVE10 = coupon("SAVE10", "PERCENT", "10", "1000", "500")
FLAT200 = coupon("FLAT200", "FLAT", "200", "1500")
FREESHIP = coupon("FREESHIP", "FREESHIP", "0", "500")


def lines(*amounts):
    return [(D(a), D(a), 1) for a in amounts]


def test_spec_worked_example_br_price_011():
    b = pricing.calculate(lines("1500"), SAVE10)
    assert (b.subtotal, b.coupon_discount, b.net_subtotal, b.tax, b.shipping, b.total) == (
        D("1500.00"), D("150.00"), D("1350.00"), D("243.00"), D("0.00"), D("1593.00"))


@pytest.mark.parametrize("original,discount,expected", [
    ("1999.00", 10, "1799.10"), ("1499.00", 33, "1004.33"), ("4500.00", 70, "1350.00"),
    ("1100.00", 9, "1001.00"), ("0.05", 50, "0.03"),  # half-up rounding
])
def test_effective_price_rounding(original, discount, expected):
    assert pricing.effective_price(D(original), discount) == D(expected)


@pytest.mark.parametrize("subtotal,shipping", [("998.99", "99.00"), ("999.00", "0.00"), ("999.01", "0.00"), ("200.00", "99.00")])
def test_free_shipping_threshold(subtotal, shipping):
    assert pricing.calculate(lines(subtotal)).shipping == D(shipping)


def test_free_shipping_uses_post_coupon_subtotal():
    # ₹1,050 - ₹105 (SAVE10) = ₹945 < ₹999, so shipping is charged.
    b = pricing.calculate(lines("1050"), SAVE10)
    assert b.net_subtotal == D("945.00") and b.shipping == D("99.00")


def test_save10_capped_at_500():
    assert pricing.calculate(lines("7000"), SAVE10).coupon_discount == D("500.00")


@pytest.mark.parametrize("subtotal,ok", [("999.99", False), ("1000.00", True)])
def test_save10_minimum(subtotal, ok):
    if ok:
        pricing.check_coupon(SAVE10, D(subtotal), NOW)
    else:
        with pytest.raises(CouponRejected) as e:
            pricing.check_coupon(SAVE10, D(subtotal), NOW)
        assert e.value.code == "COUPON_MIN_SUBTOTAL"


def test_flat200_minimum_and_amount():
    with pytest.raises(CouponRejected):
        pricing.check_coupon(FLAT200, D("1499.99"), NOW)
    assert pricing.calculate(lines("1500"), FLAT200).coupon_discount == D("200.00")


def test_freeship_gives_free_shipping_but_no_discount():
    b = pricing.calculate(lines("500"), FREESHIP)
    assert b.coupon_discount == D("0.00") and b.shipping == D("0.00") and b.total == D("590.00")


def test_expired_and_inactive_coupons_rejected():
    expired = coupon("EXPIRED10", "PERCENT", "10", expires=NOW - timedelta(seconds=1))
    with pytest.raises(CouponRejected) as e:
        pricing.check_coupon(expired, D("5000"), NOW)
    assert e.value.code == "COUPON_EXPIRED"
    with pytest.raises(CouponRejected) as e:
        pricing.check_coupon(coupon("X", "PERCENT", "5", active=False), D("5000"), NOW)
    assert e.value.code == "COUPON_INACTIVE"


def test_discount_never_exceeds_subtotal_and_total_never_negative():
    big = coupon("BIG", "FLAT", "10000")
    b = pricing.calculate(lines("300"), big)
    assert b.coupon_discount == D("300.00") and b.total >= 0


def test_minimum_order_flag():
    assert not pricing.calculate(lines("199.99")).meets_minimum_order
    assert pricing.calculate(lines("200.00")).meets_minimum_order


def test_product_discount_not_double_deducted():
    # Subtotal uses effective prices; the original price only feeds "product_savings".
    b = pricing.calculate([(D("1000"), D("800"), 2)])
    assert b.subtotal == D("1600.00") and b.product_savings == D("400.00")
