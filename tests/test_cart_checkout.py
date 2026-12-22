"""API/integration tests: cart, coupons, checkout, payments, orders, cancellation (spec §8–12)."""

import threading

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app
from app.models import Order, Payment, Product
from tests.conftest import API, PASSWORD, VALID_ADDRESS, add_address, make_user, place, product_id, stock_of


def add(client, sku, qty=1):
    return client.post(f"{API}/cart/items", json={"product_id": product_id(sku), "quantity": qty})


def cart(client):
    return client.get(f"{API}/cart").json()["data"]


# ------------------------------------------------------------------- cart


def test_add_existing_item_increments_single_line(customer):
    add(customer, "BK-001")
    add(customer, "BK-001", 2)
    c = cart(customer)
    assert c["line_count"] == 1 and c["items"][0]["quantity"] == 3 and c["item_count"] == 3


def test_quantity_rules(customer):
    for qty in (0, -1, 11, 1.5, "2"):
        r = add(customer, "BK-001", qty)
        assert r.status_code == 422, qty
    assert add(customer, "EL-005", 2).status_code == 409  # only 1 in stock
    assert add(customer, "EL-003").json()["error"]["code"] == "OUT_OF_STOCK"
    add(customer, "BK-001", 9)
    r = add(customer, "BK-001", 2)  # 9 + 2 > 10
    assert r.status_code == 422 and r.json()["error"]["code"] == "QUANTITY_LIMIT_EXCEEDED"


def test_inactive_product_cannot_be_added(customer):
    assert add(customer, "SF-006").status_code == 404


def test_update_and_remove_items(customer):
    item_id = add(customer, "BK-001").json()["data"]["items"][0]["id"]
    r = customer.put(f"{API}/cart/items/{item_id}", json={"quantity": 4})
    assert r.json()["data"]["summary"]["subtotal"] == 2340.0
    r = customer.delete(f"{API}/cart/items/{item_id}")
    assert r.json()["data"]["items"] == []


def test_cart_is_private(customer, other_customer):
    item_id = add(customer, "BK-001").json()["data"]["items"][0]["id"]
    assert other_customer.put(f"{API}/cart/items/{item_id}", json={"quantity": 2}).status_code == 404
    assert other_customer.delete(f"{API}/cart/items/{item_id}").status_code == 404
    assert cart(customer)["items"][0]["quantity"] == 1


# ---------------------------------------------------------------- coupons


def test_coupon_apply_and_case_insensitive(customer):
    add(customer, "BK-005")  # ₹1,500
    r = customer.post(f"{API}/cart/coupon", json={"code": "  save10 "})
    assert r.status_code == 200
    s = r.json()["data"]["summary"]
    assert (s["coupon_discount"], s["tax"], s["shipping"], s["total"]) == (150.0, 243.0, 0.0, 1593.0)


def test_invalid_expired_inactive_coupons(customer):
    add(customer, "BK-005")
    codes = {c: customer.post(f"{API}/cart/coupon", json={"code": c}).json()["error"]["code"]
             for c in ("NOPE", "EXPIRED10", "WELCOME5")}
    assert codes == {"NOPE": "COUPON_INVALID", "EXPIRED10": "COUPON_EXPIRED", "WELCOME5": "COUPON_INACTIVE"}


def test_coupon_removed_when_cart_no_longer_qualifies(customer):
    item_id = add(customer, "CL-006", 2).json()["data"]["items"][0]["id"]  # ₹2,000
    customer.post(f"{API}/cart/coupon", json={"code": "FLAT200"})
    r = customer.put(f"{API}/cart/items/{item_id}", json={"quantity": 1})  # ₹1,000 < ₹1,500
    data = r.json()["data"]
    assert data["summary"]["coupon_code"] is None
    assert any(n["code"] == "COUPON_REMOVED" for n in data["notices"])


# --------------------------------------------------------------- checkout


def test_checkout_blocked_for_empty_cart_and_minimum(customer):
    address = add_address(customer)
    assert place(customer, address).json()["error"]["code"] == "CART_EMPTY"
    add(customer, "CL-005")  # ₹199 < ₹200
    r = place(customer, address)
    assert r.status_code == 422 and r.json()["error"]["code"] == "MINIMUM_ORDER_NOT_MET"


def test_successful_card_order(customer, db):
    address = add_address(customer)
    add(customer, "BK-005")
    before = stock_of("BK-005")
    r = place(customer, address, expected_total=1770)
    assert r.status_code == 201
    o = r.json()["data"]
    assert o["reference"].startswith("SHOPQA-") and o["status"] == "CONFIRMED" and o["payment_status"] == "PAID"
    assert o["total"] == 1770.0 and o["shipping_address"]["city"] == "Pune"
    assert stock_of("BK-005") == before - 1
    assert cart(customer)["items"] == []


def test_cod_order_payment_pending(customer):
    address = add_address(customer)
    add(customer, "BK-005")
    o = place(customer, address, payment_method="COD").json()["data"]
    assert o["status"] == "CONFIRMED" and o["payment_status"] == "PENDING"


def test_failed_payments_create_no_order(customer, db):
    address = add_address(customer)
    add(customer, "BK-005")
    before = stock_of("BK-005")
    expected = {"DECLINED": (422, "PAYMENT_DECLINED"), "TIMEOUT": (503, "PAYMENT_TIMEOUT"),
                "UNAVAILABLE": (503, "PAYMENT_UNAVAILABLE")}
    for card, (status, code) in expected.items():
        r = place(customer, address, test_card=card)
        assert (r.status_code, r.json()["error"]["code"]) == (status, code)
    r = place(customer, address, payment_method="UPI", upi_id="declined@shopqa")
    assert r.json()["error"]["code"] == "PAYMENT_DECLINED"
    assert db.scalar(select(func.count()).select_from(Order)) == 0
    assert db.scalar(select(func.count()).select_from(Payment).where(Payment.status == "FAILED")) == 4
    assert stock_of("BK-005") == before and cart(customer)["item_count"] == 1


def test_real_looking_upi_rejected(customer):
    address = add_address(customer)
    add(customer, "BK-005")
    r = place(customer, address, payment_method="UPI", upi_id="someone@okbank")
    assert r.status_code == 422


def test_idempotent_order_creation(customer, db):
    address = add_address(customer)
    add(customer, "BK-005")
    first = place(customer, address, key="same-key-123")
    again = place(customer, address, key="same-key-123")
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["data"]["id"] == again.json()["data"]["id"]
    assert db.scalar(select(func.count()).select_from(Order)) == 1


def test_missing_idempotency_key_rejected(customer):
    address = add_address(customer)
    add(customer, "BK-005")
    r = customer.post(f"{API}/orders", json={"address_id": address, "payment_method": "COD"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_price_change_detected_before_confirmation(customer, db):
    address = add_address(customer)
    add(customer, "BK-005")
    product = db.get(Product, product_id("BK-005"))
    product.effective_price = 1400
    db.commit()
    review = customer.post(f"{API}/checkout/validate", json={}).json()["data"]
    assert review["items"][0]["price_changed"] is True
    r = place(customer, address, expected_total=1770)
    assert r.status_code == 409 and r.json()["error"]["code"] == "PRICE_CHANGED"


def test_cannot_use_another_users_address(customer, other_customer):
    theirs = add_address(other_customer)
    add(customer, "BK-005")
    assert place(customer, theirs).json()["error"]["code"] == "ADDRESS_INVALID"


def test_concurrent_checkout_cannot_oversell():
    """Two buyers, one unit in stock (EL-005): exactly one order succeeds."""
    clients = []
    for n in range(2):
        make_user(f"racer{n}@example.com")
        c = TestClient(app)
        c.post(f"{API}/auth/login", json={"email": f"racer{n}@example.com", "password": PASSWORD})
        address = c.post(f"{API}/addresses", json=VALID_ADDRESS).json()["data"]["id"]
        assert c.post(f"{API}/cart/items", json={"product_id": product_id("EL-005"), "quantity": 1}).status_code == 201
        clients.append((c, address))
    results = []
    threads = [threading.Thread(target=lambda c=c, a=a: results.append(place(c, a).status_code)) for c, a in clients]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 409]
    assert stock_of("EL-005") == 0


# ------------------------------------------------------------------ orders


def _order(customer, sku="BK-005", **payment):
    address = add_address(customer)
    add(customer, sku)
    return place(customer, address, **payment).json()["data"]


def test_order_history_and_status_filter(customer):
    o = _order(customer)
    listing = customer.get(f"{API}/orders").json()
    assert listing["pagination"]["total_records"] == 1 and listing["data"][0]["reference"] == o["reference"]
    assert customer.get(f"{API}/orders?status=shipped").json()["data"] == []
    assert customer.get(f"{API}/orders?status=BOGUS").status_code == 422


def test_cross_user_order_access_rejected(customer, other_customer):
    o = _order(customer)
    for path in (f"/orders/{o['id']}", f"/orders/{o['id']}/invoice"):
        assert other_customer.get(f"{API}{path}").status_code == 404
    assert other_customer.post(f"{API}/orders/{o['id']}/cancel", json={"reason": "not mine"}).status_code == 404


def test_cancel_restores_stock_once_and_flags_refund(customer):
    before = stock_of("BK-005")
    o = _order(customer)
    assert stock_of("BK-005") == before - 1
    r = customer.post(f"{API}/orders/{o['id']}/cancel", json={"reason": "Changed my mind"})
    data = r.json()["data"]
    assert data["status"] == "CANCELLED" and data["refund_status"] == "PENDING"
    assert stock_of("BK-005") == before
    again = customer.post(f"{API}/orders/{o['id']}/cancel", json={"reason": "again"})
    assert again.status_code == 409 and stock_of("BK-005") == before


def test_cancel_cod_order_marks_payment_cancelled(customer):
    o = _order(customer, payment_method="COD")
    data = customer.post(f"{API}/orders/{o['id']}/cancel", json={"reason": "Changed my mind"}).json()["data"]
    assert data["payment_status"] == "CANCELLED" and data["refund_status"] == "NOT_APPLICABLE"


def test_status_transitions(customer, admin):
    o = _order(customer, payment_method="COD")
    url = f"{API}/admin/orders/{o['id']}/status"
    assert admin.patch(url, json={"status": "DELIVERED"}).status_code == 409  # can't skip SHIPPED
    assert admin.patch(url, json={"status": "SHIPPED"}).status_code == 200
    r = customer.post(f"{API}/orders/{o['id']}/cancel", json={"reason": "Too late"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "ORDER_NOT_CANCELLABLE"
    delivered = admin.patch(url, json={"status": "DELIVERED"}).json()["data"]
    assert delivered["status"] == "DELIVERED" and delivered["payment_status"] == "PAID"  # COD collected
    assert [h["to_status"] for h in delivered["status_history"]] == ["CONFIRMED", "SHIPPED", "DELIVERED"]


def test_invoice_download(customer):
    o = _order(customer)
    r = customer.get(f"{API}/orders/{o['id']}/invoice")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert o["reference"] in r.text and "Educational invoice" in r.text


def test_address_validation_and_in_use_protection(customer):
    bad = {**VALID_ADDRESS, "mobile": "12345", "postal_code": "012345", "country": "Nepal"}
    r = customer.post(f"{API}/addresses", json=bad)
    assert r.status_code == 422
    assert {d["field"] for d in r.json()["error"]["details"]} == {"mobile", "postal_code", "country"}
    o = _order(customer)
    address_id = customer.get(f"{API}/addresses").json()["data"][0]["id"]
    assert customer.delete(f"{API}/addresses/{address_id}").status_code == 409
    # Editing the address never changes the order's snapshot.
    customer.put(f"{API}/addresses/{address_id}", json={**VALID_ADDRESS, "city": "Nagpur"})
    assert customer.get(f"{API}/orders/{o['id']}").json()["data"]["shipping_address"]["city"] == "Pune"


def test_errors_have_standard_shape_and_correlation_id(anon):
    r = anon.get(f"{API}/cart", headers={"X-Correlation-ID": "test-corr-1234"})
    err = r.json()["error"]
    assert set(err) >= {"code", "message", "details", "correlation_id"}
    assert err["correlation_id"] == "test-corr-1234" == r.headers["X-Correlation-ID"]


def test_health_and_ready(anon):
    assert anon.get("/shopqa/health").json() == {"status": "ok"}
    assert anon.get("/shopqa/ready").json()["status"] == "ready"
