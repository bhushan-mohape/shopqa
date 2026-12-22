"""Basic admin API (Release 1.0): view all orders and move them through statuses."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.errors import field_error, not_found
from app.models import ORDER_STATUSES, Order
from app.schemas import StatusUpdate, ok, paged
from app.security import DB, AdminUser
from app.services import orders as order_service

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/orders")
def admin_list_orders(
    admin: AdminUser,
    db: DB,
    status: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=50)] = 20,
):
    if status is not None and status.upper() not in ORDER_STATUSES:
        raise field_error("status", f"Status must be one of: {', '.join(ORDER_STATUSES)}.")
    rows, total = order_service.list_orders(db, None, status.upper() if status else None, page, size)
    return paged([{**order_service.order_summary(o), "user_id": o.user_id} for o in rows], page, size, total)


@router.get("/orders/{order_id}")
def admin_get_order(order_id: int, admin: AdminUser, db: DB):
    order = db.get(Order, order_id)
    if order is None:
        raise not_found("Order")
    return ok({**order_service.order_detail(order), "user_id": order.user_id})


@router.patch("/orders/{order_id}/status", summary="Move an order to its next status (BR-ORD-005)")
def admin_update_status(order_id: int, body: StatusUpdate, admin: AdminUser, db: DB):
    order = db.get(Order, order_id)
    if order is None:
        raise not_found("Order")
    order = order_service.change_status(db, order, body.status, admin.id, body.note)
    return ok(order_service.order_detail(order))
