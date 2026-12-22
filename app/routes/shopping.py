"""Cart, checkout and orders (spec §8, §11, §12)."""

from typing import Annotated

from fastapi import APIRouter, Header, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse, JSONResponse

from app.errors import field_error
from app.models import ORDER_STATUSES
from app.schemas import (
    CancelRequest,
    CartItemAdd,
    CartItemUpdate,
    CheckoutRequest,
    CheckoutValidateRequest,
    CouponApply,
    ok,
    paged,
)
from app.security import DB, CurrentUser
from app.services import cart as cart_service
from app.services import orders as order_service
from app.services.invoice import render_invoice

router = APIRouter()


def _cart(db, cart) -> dict:
    return ok(cart_service.summarize(db, cart))


# -------------------------------------------------------------------- cart


@router.get("/cart", tags=["Cart"])
def get_cart(user: CurrentUser, db: DB):
    return _cart(db, cart_service.get_or_create_cart(db, user.id))


@router.delete("/cart", status_code=204, tags=["Cart"], summary="Empty the cart")
def clear_cart(user: CurrentUser, db: DB):
    cart_service.clear(db, user.id)
    return Response(status_code=204)


@router.post("/cart/items", status_code=201, tags=["Cart"],
             summary="Add a product (adding an existing product increases its quantity)")
def add_cart_item(body: CartItemAdd, user: CurrentUser, db: DB):
    return _cart(db, cart_service.add_item(db, user.id, body.product_id, body.quantity))


@router.put("/cart/items/{item_id}", tags=["Cart"])
def update_cart_item(item_id: int, body: CartItemUpdate, user: CurrentUser, db: DB):
    return _cart(db, cart_service.update_item(db, user.id, item_id, body.quantity))


@router.delete("/cart/items/{item_id}", tags=["Cart"])
def remove_cart_item(item_id: int, user: CurrentUser, db: DB):
    return _cart(db, cart_service.remove_item(db, user.id, item_id))


@router.post("/cart/coupon", tags=["Cart"], summary="Apply a coupon (replaces any applied coupon)")
def apply_coupon(body: CouponApply, user: CurrentUser, db: DB):
    return _cart(db, cart_service.apply_coupon(db, user.id, body.code))


@router.delete("/cart/coupon", tags=["Cart"])
def remove_coupon(user: CurrentUser, db: DB):
    return _cart(db, cart_service.remove_coupon(db, user.id))


# ---------------------------------------------------------------- checkout


@router.post("/checkout/validate", tags=["Checkout"],
             summary="Re-check stock, prices and rules; returns the order review")
def validate_checkout(user: CurrentUser, db: DB, body: CheckoutValidateRequest | None = None):
    return ok(order_service.validate_checkout(db, user.id, body.address_id if body else None))


@router.post("/orders", status_code=201, tags=["Orders"],
             summary="Place an order with simulated payment",
             description="Send a unique `Idempotency-Key` header per checkout attempt. Repeating the same key "
                         "returns the original order with 200 instead of creating a duplicate.")
def create_order(
    body: CheckoutRequest,
    user: CurrentUser,
    db: DB,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=100)] = None,
):
    key = (idempotency_key or "").strip()
    if len(key) < 8:
        raise field_error("Idempotency-Key", "Send a unique Idempotency-Key header (8–100 characters).",
                          "IDEMPOTENCY_KEY_REQUIRED")
    order, created = order_service.place_order(db, user.id, body, key)
    return JSONResponse(
        status_code=201 if created else 200,
        content=jsonable_encoder(ok(order_service.order_detail(order))),
        headers={"Location": f"orders/{order.id}"},
    )


# ------------------------------------------------------------------ orders


@router.get("/orders", tags=["Orders"], summary="Your orders, newest first")
def list_orders(
    user: CurrentUser,
    db: DB,
    status: Annotated[str | None, Query(description="Filter by status, e.g. CONFIRMED")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=50)] = 10,
):
    if status is not None:
        status = status.strip().upper()
        if status not in ORDER_STATUSES:
            raise field_error("status", f"Status must be one of: {', '.join(ORDER_STATUSES)}.")
    rows, total = order_service.list_orders(db, user.id, status, page, size)
    return paged([order_service.order_summary(o) for o in rows], page, size, total)


@router.get("/orders/{order_id}", tags=["Orders"])
def get_order(order_id: int, user: CurrentUser, db: DB):
    return ok(order_service.order_detail(order_service.get_own_order(db, user.id, order_id)))


@router.post("/orders/{order_id}/cancel", tags=["Orders"], summary="Cancel a Pending or Confirmed order")
def cancel_order(order_id: int, body: CancelRequest, user: CurrentUser, db: DB):
    order = order_service.get_own_order(db, user.id, order_id)
    return ok(order_service.order_detail(order_service.cancel(db, order, user.id, body.reason)))


@router.get("/orders/{order_id}/invoice", tags=["Orders"], response_class=HTMLResponse,
            summary="Download a simulated invoice (HTML)")
def download_invoice(order_id: int, user: CurrentUser, db: DB):
    order = order_service.get_own_order(db, user.id, order_id)
    return HTMLResponse(
        render_invoice(order, user),
        headers={"Content-Disposition": f'attachment; filename="invoice-{order.reference}.html"'},
    )
