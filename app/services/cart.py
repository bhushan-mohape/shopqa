"""Cart rules (spec §8) and cart pricing summary."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import utcnow
from app.errors import AppError, field_error, not_found
from app.logging_config import log_event
from app.models import Cart, CartItem, Coupon, Product
from app.services import pricing

MAX_QTY = 10


def coupon_rule(c: Coupon) -> pricing.CouponRule:
    return pricing.CouponRule(
        code=c.code,
        kind=c.kind,
        value=Decimal(c.value),
        min_subtotal=Decimal(c.min_subtotal),
        max_discount=Decimal(c.max_discount) if c.max_discount is not None else None,
        starts_at=c.starts_at,
        expires_at=c.expires_at,
        is_active=c.is_active,
    )


def get_or_create_cart(db: Session, user_id: int) -> Cart:
    cart = db.scalar(select(Cart).where(Cart.user_id == user_id))
    if cart is None:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.flush()
    return cart


def _purchasable_product(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if product is None or not product.is_active or not product.category.is_active:
        raise AppError(404, "PRODUCT_NOT_FOUND", "Product not found or no longer available.",
                       [{"field": "product_id", "message": "Product not found or no longer available."}])
    return product


def _check_quantity(product: Product, quantity: int) -> None:
    if product.stock <= 0:
        raise AppError(409, "OUT_OF_STOCK", f"{product.name} is out of stock.",
                       [{"field": "product_id", "message": "This product is out of stock."}])
    if quantity > MAX_QTY:
        raise field_error("quantity", f"You can buy at most {MAX_QTY} of an item.", "QUANTITY_LIMIT_EXCEEDED")
    if quantity > product.stock:
        raise AppError(409, "INSUFFICIENT_STOCK", f"Only {product.stock} left in stock for {product.name}.",
                       [{"field": "quantity", "message": f"Only {product.stock} left in stock."}])


def add_item(db: Session, user_id: int, product_id: int, quantity: int) -> Cart:
    product = _purchasable_product(db, product_id)
    cart = get_or_create_cart(db, user_id)
    line = next((i for i in cart.items if i.product_id == product_id), None)
    new_qty = quantity + (line.quantity if line else 0)  # BR-CART-001: increment existing line
    _check_quantity(product, new_qty)
    if line:
        line.quantity = new_qty
    else:
        cart.items.append(CartItem(product_id=product.id, quantity=new_qty, price_at_add=product.effective_price))
    cart.updated_at = utcnow()
    db.commit()
    db.refresh(cart)
    log_event("cart_item_added", user_id=user_id, product_id=product_id, quantity=new_qty)
    return cart


def _own_line(cart: Cart, item_id: int) -> CartItem:
    line = next((i for i in cart.items if i.id == item_id), None)
    if line is None:
        raise not_found("Cart item")
    return line


def update_item(db: Session, user_id: int, item_id: int, quantity: int) -> Cart:
    cart = get_or_create_cart(db, user_id)
    line = _own_line(cart, item_id)
    _check_quantity(_purchasable_product(db, line.product_id), quantity)
    line.quantity = quantity
    cart.updated_at = utcnow()
    db.commit()
    db.refresh(cart)
    return cart


def remove_item(db: Session, user_id: int, item_id: int) -> Cart:
    cart = get_or_create_cart(db, user_id)
    cart.items.remove(_own_line(cart, item_id))
    cart.updated_at = utcnow()
    db.commit()
    db.refresh(cart)
    return cart


def clear(db: Session, user_id: int) -> None:
    cart = get_or_create_cart(db, user_id)
    cart.items.clear()
    cart.coupon_id = None
    db.commit()


def apply_coupon(db: Session, user_id: int, code: str) -> Cart:
    cart = get_or_create_cart(db, user_id)
    normalized = code.strip().upper()
    coupon = db.scalar(select(Coupon).where(Coupon.code == normalized))
    if coupon is None:
        raise field_error("code", "This coupon code is not valid.", "COUPON_INVALID")
    if not cart.items:
        raise field_error("code", "Add items to your cart before applying a coupon.", "CART_EMPTY")
    lines = [(i.product.original_price, i.product.effective_price, i.quantity) for i in cart.items]
    subtotal = pricing.calculate(lines).subtotal
    try:
        pricing.check_coupon(coupon_rule(coupon), subtotal, utcnow())
    except pricing.CouponRejected as e:
        raise field_error("code", e.message, e.code)
    cart.coupon_id = coupon.id  # one coupon per order: replaces any previous one
    db.commit()
    db.refresh(cart)
    return cart


def remove_coupon(db: Session, user_id: int) -> Cart:
    cart = get_or_create_cart(db, user_id)
    cart.coupon_id = None
    db.commit()
    db.refresh(cart)
    return cart


def summarize(db: Session, cart: Cart) -> dict:
    """Cart contents + live price breakdown.

    If a cart change made the applied coupon ineligible, the coupon is removed
    and a notice explains why (BR-PRICE-006).
    """
    notices: list[dict] = []
    items = []
    lines = []
    for i in cart.items:
        p = i.product
        available = p.is_active and p.category.is_active and p.stock > 0
        changed = Decimal(i.price_at_add) != Decimal(p.effective_price)
        items.append({
            "id": i.id,
            "product_id": p.id,
            "sku": p.sku,
            "name": p.name,
            "image_url": p.image_url,
            "quantity": i.quantity,
            "original_price": p.original_price,
            "discount_percent": p.discount_percent,
            "unit_price": p.effective_price,
            "price_when_added": i.price_at_add,
            "price_changed": changed,
            "line_total": pricing.money(Decimal(p.effective_price) * i.quantity),
            "stock": p.stock,
            "available": available,
            "quantity_exceeds_stock": i.quantity > p.stock,
        })
        lines.append((p.original_price, p.effective_price, i.quantity))
        if changed:
            notices.append({"code": "PRICE_CHANGED",
                            "message": f"The price of {p.name} changed from ₹{i.price_at_add:,.2f} to ₹{p.effective_price:,.2f}."})

    coupon = None
    if cart.coupon is not None:
        subtotal = pricing.calculate(lines).subtotal
        try:
            pricing.check_coupon(coupon_rule(cart.coupon), subtotal, utcnow())
            coupon = coupon_rule(cart.coupon)
        except pricing.CouponRejected as e:
            notices.append({"code": "COUPON_REMOVED", "message": f"Coupon removed: {e.message}"})
            cart.coupon_id = None
            db.commit()

    breakdown = pricing.calculate(lines, coupon)
    return {
        "id": cart.id,
        "items": items,
        "item_count": sum(i.quantity for i in cart.items),
        "line_count": len(cart.items),
        "summary": breakdown.as_dict(),
        "notices": notices,
    }
