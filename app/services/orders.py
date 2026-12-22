"""Checkout, simulated payment and order lifecycle (spec §11–12)."""

from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import utcnow
from app.errors import AppError, not_found
from app.logging_config import log_event
from app.models import Address, Order, OrderItem, OrderStatusHistory, Payment, Product
from app.schemas import UPI_OUTCOMES, CheckoutRequest
from app.services import cart as cart_service
from app.services import pricing

# BR-ORD-005
TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"CONFIRMED", "CANCELLED"},
    "CONFIRMED": {"SHIPPED", "CANCELLED"},
    "SHIPPED": {"DELIVERED"},
    "DELIVERED": {"RETURN_REQUESTED"},
    "RETURN_REQUESTED": {"RETURNED", "DELIVERED"},
    "CANCELLED": set(),
    "RETURNED": set(),
}
CANCELLABLE = {"PENDING", "CONFIRMED"}

PAYMENT_FAILURES = {
    "DECLINED": (422, "PAYMENT_DECLINED", "Your payment was declined (simulated). No order was placed."),
    "TIMEOUT": (503, "PAYMENT_TIMEOUT", "The payment timed out (simulated). No order was placed. Please retry."),
    "UNAVAILABLE": (503, "PAYMENT_UNAVAILABLE",
                    "The payment service is unavailable (simulated). No order was placed. Please try later."),
}


def make_reference(order: Order) -> str:
    return f"SHOPQA-{order.created_at.year}-{order.id:06d}"  # BR-ORD-001


# ------------------------------------------------------------- validation


def _own_address(db: Session, user_id: int, address_id: int) -> Address:
    address = db.get(Address, address_id)
    if address is None or address.user_id != user_id:
        raise AppError(422, "ADDRESS_INVALID", "Choose one of your saved shipping addresses.",
                       [{"field": "address_id", "message": "Address not found."}])
    return address


def validate_checkout(db: Session, user_id: int, address_id: int | None) -> dict:
    """Re-checks stock, price and quantity (BR-CART-007, BR-CHK-001). Returns the review summary
    plus a list of `problems`; checkout may proceed only when `problems` is empty."""
    cart = cart_service.get_or_create_cart(db, user_id)
    summary = cart_service.summarize(db, cart)
    problems: list[dict] = []
    if not summary["items"]:
        problems.append({"field": "cart", "code": "CART_EMPTY", "message": "Your cart is empty."})
    for item in summary["items"]:
        if not item["available"]:
            problems.append({"field": f"items.{item['id']}", "code": "OUT_OF_STOCK",
                             "message": f"{item['name']} is no longer available."})
        elif item["quantity_exceeds_stock"]:
            problems.append({"field": f"items.{item['id']}", "code": "INSUFFICIENT_STOCK",
                             "message": f"Only {item['stock']} left in stock for {item['name']}."})
    if summary["items"] and not summary["summary"]["meets_minimum_order"]:
        problems.append({"field": "cart", "code": "MINIMUM_ORDER_NOT_MET",
                         "message": f"Minimum order subtotal is ₹{pricing.MIN_ORDER_SUBTOTAL:,.2f}."})
    address = None
    if address_id is not None:
        address = _own_address(db, user_id, address_id)
    summary["address"] = {"id": address.id} if address else None
    summary["problems"] = problems
    summary["can_checkout"] = not problems and address is not None
    return summary


# ---------------------------------------------------------------- checkout


def _payment_outcome(req: CheckoutRequest) -> str:
    if req.payment_method == "COD":
        return "COD"
    if req.payment_method == "CARD":
        return req.test_card  # type: ignore[return-value]
    return UPI_OUTCOMES[req.upi_id.lower()]  # type: ignore[union-attr]


def find_by_key(db: Session, user_id: int, key: str) -> Order | None:
    return db.scalar(select(Order).where(Order.user_id == user_id, Order.idempotency_key == key))


def place_order(db: Session, user_id: int, req: CheckoutRequest, idempotency_key: str) -> tuple[Order, bool]:
    """Returns (order, created). A repeated idempotency key returns the original order."""
    existing = find_by_key(db, user_id, idempotency_key)
    if existing:
        return existing, False

    review = validate_checkout(db, user_id, req.address_id)
    if review["problems"]:
        first = review["problems"][0]
        status = 422 if first["code"] in ("CART_EMPTY", "MINIMUM_ORDER_NOT_MET") else 409
        raise AppError(status, first["code"], first["message"],
                       [{"field": p["field"], "message": p["message"]} for p in review["problems"]])
    if any(n["code"] == "COUPON_REMOVED" for n in review["notices"]):
        raise AppError(409, "COUPON_REMOVED", "Your coupon is no longer valid and was removed. Please review your order.")

    s = review["summary"]
    total = Decimal(s["total"])
    if req.expected_total is not None and pricing.money(req.expected_total) != total:
        raise AppError(409, "PRICE_CHANGED",
                       f"Your order total changed to ₹{total:,.2f}. Please review your order before confirming.",
                       extra={"current_total": float(total)})

    outcome = _payment_outcome(req)
    if outcome in PAYMENT_FAILURES:
        status, code, message = PAYMENT_FAILURES[outcome]
        db.add(Payment(user_id=user_id, method=req.payment_method, status="FAILED", outcome_code=code,
                       amount=total, idempotency_key=idempotency_key))
        db.commit()
        log_event("payment_failed", 30, user_id=user_id, error_code=code, method=req.payment_method)
        raise AppError(status, code, message)

    address = _own_address(db, user_id, req.address_id)
    cart = cart_service.get_or_create_cart(db, user_id)
    is_cod = outcome == "COD"
    order = Order(
        user_id=user_id,
        idempotency_key=idempotency_key,
        status="CONFIRMED",
        payment_method=req.payment_method,
        payment_status="PENDING" if is_cod else "PAID",
        refund_status="NOT_APPLICABLE",
        subtotal=s["subtotal"],
        coupon_code=s["coupon_code"],
        coupon_discount=s["coupon_discount"],
        tax=s["tax"],
        shipping=s["shipping"],
        total=total,
        address_id=address.id,
        ship_full_name=address.full_name,
        ship_mobile=address.mobile,
        ship_line1=address.line1,
        ship_line2=address.line2,
        ship_city=address.city,
        ship_state=address.state,
        ship_postal_code=address.postal_code,
        ship_country=address.country,
        created_at=utcnow(),
    )
    try:
        # One transaction: order + items + stock + payment + cart (BR-CHK-008).
        for line in cart.items:
            p = line.product
            # Conditional decrement: two simultaneous checkouts can never oversell.
            result = db.execute(
                update(Product)
                .where(Product.id == p.id, Product.stock >= line.quantity)
                .values(stock=Product.stock - line.quantity)
            )
            if result.rowcount != 1:
                raise AppError(409, "INSUFFICIENT_STOCK", f"{p.name} just went out of stock. Please review your cart.")
            order.items.append(OrderItem(
                product_id=p.id, sku=p.sku, product_name=p.name, original_price=p.original_price,
                discount_percent=p.discount_percent, unit_price=p.effective_price, quantity=line.quantity,
                line_total=pricing.money(Decimal(p.effective_price) * line.quantity), is_returnable=p.is_returnable,
            ))
        order.history.append(OrderStatusHistory(from_status=None, to_status="CONFIRMED",
                                                note="Order placed", changed_by_user_id=user_id))
        db.add(order)
        db.flush()
        order.reference = make_reference(order)
        db.add(Payment(user_id=user_id, order_id=order.id, method=req.payment_method,
                       status="PENDING" if is_cod else "SUCCESS",
                       outcome_code="COD_PENDING" if is_cod else "PAYMENT_SUCCESS",
                       amount=total, idempotency_key=idempotency_key))
        cart.items.clear()
        cart.coupon_id = None
        db.commit()
    except IntegrityError:
        # Same idempotency key raced in from a double-click: return the winner.
        db.rollback()
        existing = find_by_key(db, user_id, idempotency_key)
        if existing:
            return existing, False
        raise
    except Exception:
        db.rollback()
        raise
    db.refresh(order)
    log_event("order_created", user_id=user_id, order_id=order.id, reference=order.reference,
              payment_method=order.payment_method)
    return order, True


# ------------------------------------------------------------ order lifecycle


def get_own_order(db: Session, user_id: int, order_id: int) -> Order:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user_id:
        raise not_found("Order")  # 404 (not 403) so other users' order IDs aren't revealed
    return order


def list_orders(db: Session, user_id: int | None, status: str | None, page: int, size: int):
    q = select(Order)
    if user_id is not None:
        q = q.where(Order.user_id == user_id)
    if status:
        q = q.where(Order.status == status)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Order.created_at.desc(), Order.id.desc()).offset((page - 1) * size).limit(size)).all()
    return rows, total


def _restore_stock(db: Session, order: Order) -> None:
    if order.stock_restored:
        return
    for item in order.items:
        db.execute(update(Product).where(Product.id == item.product_id).values(stock=Product.stock + item.quantity))
    order.stock_restored = True


def change_status(db: Session, order: Order, new_status: str, actor_id: int, note: str | None = None) -> Order:
    if new_status not in TRANSITIONS.get(order.status, set()):
        raise AppError(409, "INVALID_STATUS_TRANSITION",
                       f"An order cannot move from {order.status} to {new_status}.")
    old = order.status
    order.status = new_status
    if new_status == "CANCELLED":
        order.cancelled_at = utcnow()
        order.cancel_reason = note
        _restore_stock(db, order)
        if order.payment_status == "PAID":
            order.refund_status = "PENDING"  # refund processing arrives in a later release
        elif order.payment_status == "PENDING":
            order.payment_status = "CANCELLED"
    elif new_status == "DELIVERED" and old == "SHIPPED":
        order.delivered_at = utcnow()
        if order.payment_method == "COD":
            order.payment_status = "PAID"
            db.execute(update(Payment).where(Payment.order_id == order.id, Payment.status == "PENDING")
                       .values(status="SUCCESS", outcome_code="COD_COLLECTED"))
    order.history.append(OrderStatusHistory(from_status=old, to_status=new_status, note=note,
                                            changed_by_user_id=actor_id))
    db.commit()
    db.refresh(order)
    log_event("order_status_changed", order_id=order.id, from_status=old, to_status=new_status, actor_id=actor_id)
    return order


def cancel(db: Session, order: Order, actor_id: int, reason: str) -> Order:
    if order.status not in CANCELLABLE:
        raise AppError(409, "ORDER_NOT_CANCELLABLE",
                       f"Orders that are {order.status.replace('_', ' ').lower()} can no longer be cancelled.")
    return change_status(db, order, "CANCELLED", actor_id, reason)


# ------------------------------------------------------------- serialization


def order_summary(o: Order) -> dict:
    return {
        "id": o.id,
        "reference": o.reference,
        "status": o.status,
        "payment_method": o.payment_method,
        "payment_status": o.payment_status,
        "refund_status": o.refund_status,
        "total": o.total,
        "item_count": sum(i.quantity for i in o.items),
        "created_at": o.created_at,
    }


def order_detail(o: Order) -> dict:
    return {
        **order_summary(o),
        "items": [
            {
                "id": i.id, "product_id": i.product_id, "sku": i.sku, "name": i.product_name,
                "original_price": i.original_price, "discount_percent": i.discount_percent,
                "unit_price": i.unit_price, "quantity": i.quantity, "line_total": i.line_total,
                "is_returnable": i.is_returnable,
            }
            for i in o.items
        ],
        "price_breakdown": {
            "subtotal": o.subtotal, "coupon_code": o.coupon_code, "coupon_discount": o.coupon_discount,
            "net_subtotal": pricing.money(Decimal(o.subtotal) - Decimal(o.coupon_discount)),
            "tax": o.tax, "shipping": o.shipping, "total": o.total,
        },
        "shipping_address": {
            "full_name": o.ship_full_name, "mobile": o.ship_mobile, "line1": o.ship_line1, "line2": o.ship_line2,
            "city": o.ship_city, "state": o.ship_state, "postal_code": o.ship_postal_code, "country": o.ship_country,
        },
        "can_cancel": o.status in CANCELLABLE,
        "cancel_reason": o.cancel_reason,
        "cancelled_at": o.cancelled_at,
        "delivered_at": o.delivered_at,
        "status_history": [
            {"from_status": h.from_status, "to_status": h.to_status, "note": h.note, "at": h.created_at}
            for h in o.history
        ],
        "updated_at": o.updated_at,
    }
