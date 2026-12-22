"""Products and categories (spec §7). Writes are admin-only."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query, Response
from sqlalchemy import func, or_, select

from app.errors import AppError, field_error, not_found
from app.logging_config import log_event
from app.models import Category, Product
from app.schemas import CategoryOut, ProductIn, ProductOut, ProductSort, ok, paged
from app.security import DB, AdminUser, OptionalUser
from app.services.pricing import effective_price

router = APIRouter(tags=["Products"])

MAX_PAGE_SIZE = 50
SORTS = {
    # Every sort ends with id ascending as a deterministic tie-breaker (BR-PROD-005).
    "price_asc": (Product.effective_price.asc(), Product.id.asc()),
    "price_desc": (Product.effective_price.desc(), Product.id.asc()),
    "rating_desc": (Product.rating.desc(), Product.id.asc()),
    "name_asc": (func.lower(Product.name).asc(), Product.id.asc()),
    "newest": (Product.created_at.desc(), Product.id.asc()),
}


def product_out(p: Product) -> dict:
    data = ProductOut.model_validate({**p.__dict__, "category": p.category, "in_stock": p.stock > 0})
    return data.model_dump()


@router.get("/categories", summary="Active categories")
def list_categories(db: DB):
    rows = db.scalars(select(Category).where(Category.is_active.is_(True)).order_by(Category.name)).all()
    return ok([CategoryOut.model_validate(c).model_dump() for c in rows])


@router.get("/products", summary="List, search, filter, sort and paginate active products")
def list_products(
    db: DB,
    q: Annotated[str | None, Query(max_length=100, description="Case-insensitive search: name, description, category, brand")] = None,
    category: Annotated[str | None, Query(description="Category slug, e.g. electronics")] = None,
    min_price: Annotated[Decimal | None, Query(ge=0)] = None,
    max_price: Annotated[Decimal | None, Query(ge=0)] = None,
    min_rating: Annotated[Decimal | None, Query(ge=0, le=5)] = None,
    in_stock: Annotated[bool | None, Query(description="true = only items in stock")] = None,
    sort: ProductSort = "newest",
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 10,
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise field_error("min_price", "Minimum price cannot be greater than maximum price.", "INVALID_PRICE_RANGE")

    query = select(Product).join(Category).where(Product.is_active.is_(True), Category.is_active.is_(True))
    term = (q or "").strip()
    if term:
        like = f"%{term.lower()}%"
        query = query.where(or_(
            func.lower(Product.name).like(like),
            func.lower(Product.description).like(like),
            func.lower(Product.brand).like(like),
            func.lower(Category.name).like(like),
        ))
    if category:
        query = query.where(Category.slug == category.strip().lower())
    if min_price is not None:
        query = query.where(Product.effective_price >= min_price)
    if max_price is not None:
        query = query.where(Product.effective_price <= max_price)
    if min_rating is not None:
        query = query.where(Product.rating >= min_rating)
    if in_stock is True:
        query = query.where(Product.stock > 0)
    elif in_stock is False:
        query = query.where(Product.stock == 0)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(*SORTS[sort]).offset((page - 1) * size).limit(size)).all()
    return paged([product_out(p) for p in rows], page, size, total)


@router.get("/products/{product_id}", summary="Product details")
def get_product(product_id: int, db: DB, user: OptionalUser):
    p = db.get(Product, product_id)
    is_admin = user is not None and user.has_role("admin")
    if p is None or (not (p.is_active and p.category.is_active) and not is_admin):
        raise not_found("Product")
    return ok(product_out(p))


def _check_refs(db, body: ProductIn, product_id: int | None = None) -> None:
    if db.get(Category, body.category_id) is None:
        raise field_error("category_id", "Category not found.")
    clash = db.scalar(select(Product).where(Product.sku == body.sku))
    if clash and clash.id != product_id:
        raise AppError(409, "SKU_ALREADY_EXISTS", "A product with this SKU already exists.",
                       [{"field": "sku", "message": "SKU already exists."}])


@router.post("/products", status_code=201, summary="Create a product (admin)")
def create_product(body: ProductIn, db: DB, admin: AdminUser):
    _check_refs(db, body)
    p = Product(**body.model_dump(), effective_price=effective_price(body.original_price, body.discount_percent))
    db.add(p)
    db.commit()
    log_event("product_created", product_id=p.id, actor_id=admin.id)
    return ok(product_out(p))


@router.put("/products/{product_id}", summary="Replace a product (admin)")
def update_product(product_id: int, body: ProductIn, db: DB, admin: AdminUser):
    p = db.get(Product, product_id)
    if p is None:
        raise not_found("Product")
    _check_refs(db, body, product_id)
    for key, value in body.model_dump().items():
        setattr(p, key, value)
    p.effective_price = effective_price(body.original_price, body.discount_percent)
    db.commit()
    log_event("product_updated", product_id=p.id, actor_id=admin.id)
    return ok(product_out(p))


@router.delete("/products/{product_id}", status_code=204, summary="Deactivate a product (admin)")
def deactivate_product(product_id: int, db: DB, admin: AdminUser):
    p = db.get(Product, product_id)
    if p is None:
        raise not_found("Product")
    p.is_active = False  # soft delete: past orders keep referring to it
    db.commit()
    log_event("product_deactivated", product_id=p.id, actor_id=admin.id)
    return Response(status_code=204)
