"""Request/response schemas (Pydantic). Validation errors become 422 responses."""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StrictInt, field_validator, model_validator

# ------------------------------------------------------------------ common


class Pagination(BaseModel):
    page: int
    size: int
    total_records: int
    total_pages: int


def ok(data: Any) -> dict:
    return {"data": data}


def paged(items: list, page: int, size: int, total: int) -> dict:
    return {
        "data": items,
        "pagination": {
            "page": page,
            "size": size,
            "total_records": total,
            "total_pages": (total + size - 1) // size if total else 0,
        },
    }


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# -------------------------------------------------------------------- auth

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'-]*$")
PASSWORD_RULE = (
    "Password must be at least 8 characters and include an uppercase letter, "
    "a lowercase letter, a digit and a special character."
)


def _check_name(value: str, label: str) -> str:
    if not 2 <= len(value) <= 50:
        raise ValueError(f"{label} must be 2–50 characters.")
    if not NAME_RE.match(value):
        raise ValueError(f"{label} may contain only letters, spaces, apostrophes, dots and hyphens.")
    return value


def _check_password(value: str) -> str:
    if (
        len(value) < 8
        or len(value) > 128
        or not re.search(r"[A-Z]", value)
        or not re.search(r"[a-z]", value)
        or not re.search(r"\d", value)
        or not re.search(r"[^A-Za-z0-9]", value)
    ):
        raise ValueError(PASSWORD_RULE)
    return value


class RegisterRequest(Strict):
    first_name: str
    last_name: str
    email: EmailStr
    password: str = Field(json_schema_extra={"example": "Secret@123"})
    confirm_password: str
    accept_terms: bool

    @field_validator("first_name")
    @classmethod
    def _first(cls, v: str) -> str:
        return _check_name(v, "First name")

    @field_validator("last_name")
    @classmethod
    def _last(cls, v: str) -> str:
        return _check_name(v, "Last name")

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str) -> str:
        return _check_password(v)

    @field_validator("accept_terms")
    @classmethod
    def _terms(cls, v: bool) -> bool:
        if v is not True:
            raise ValueError("You must accept the terms of use.")
        return v

    @model_validator(mode="after")
    def _match(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class LoginRequest(Strict):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(Strict):
    refresh_token: str | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    first_name: str
    last_name: str
    email: str
    roles: list[str]
    created_at: datetime


class UserUpdate(Strict):
    first_name: str | None = None
    last_name: str | None = None

    @field_validator("first_name")
    @classmethod
    def _first(cls, v):
        return None if v is None else _check_name(v, "First name")

    @field_validator("last_name")
    @classmethod
    def _last(cls, v):
        return None if v is None else _check_name(v, "Last name")


# ---------------------------------------------------------------- addresses


class AddressIn(Strict):
    full_name: str = Field(min_length=2, max_length=100)
    mobile: str = Field(description="10-digit Indian mobile number starting with 6, 7, 8 or 9, digits only.")
    line1: str = Field(min_length=3, max_length=200)
    line2: str | None = Field(default=None, max_length=200)
    city: str = Field(min_length=2, max_length=80)
    state: str = Field(min_length=2, max_length=80)
    postal_code: str = Field(description="6-digit Indian PIN code; first digit 1–9.")
    country: str = "India"

    @field_validator("mobile")
    @classmethod
    def _mobile(cls, v: str) -> str:
        if not re.fullmatch(r"[6-9]\d{9}", v):
            raise ValueError("Enter a valid 10-digit Indian mobile number (digits only, starting with 6–9).")
        return v

    @field_validator("postal_code")
    @classmethod
    def _pin(cls, v: str) -> str:
        if not re.fullmatch(r"[1-9]\d{5}", v):
            raise ValueError("Enter a valid 6-digit PIN code (first digit cannot be 0).")
        return v

    @field_validator("country")
    @classmethod
    def _country(cls, v: str) -> str:
        if v.strip().lower() != "india":
            raise ValueError("We currently ship only within India.")
        return "India"

    @field_validator("line2")
    @classmethod
    def _line2(cls, v):
        return v or None


class AddressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    mobile: str
    line1: str
    line2: str | None
    city: str
    state: str
    postal_code: str
    country: str


# ----------------------------------------------------------------- products


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    slug: str


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sku: str
    name: str
    description: str
    category: CategoryOut
    brand: str
    original_price: Decimal
    discount_percent: int
    effective_price: Decimal
    stock: int
    in_stock: bool
    rating: Decimal
    image_url: str
    is_active: bool
    is_returnable: bool
    created_at: datetime
    updated_at: datetime


class ProductIn(Strict):
    sku: str = Field(min_length=3, max_length=40, pattern=r"^[A-Z0-9-]+$")
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=2000)
    category_id: StrictInt
    brand: str = Field(min_length=1, max_length=60)
    original_price: Decimal = Field(gt=0, le=Decimal("9999999.99"), decimal_places=2)
    discount_percent: StrictInt = Field(default=0, ge=0, le=90)
    stock: StrictInt = Field(default=0, ge=0, le=100000)
    rating: Decimal = Field(default=Decimal("0"), ge=0, le=5, decimal_places=1)
    image_url: str = Field(default="", max_length=255)
    is_active: bool = True
    is_returnable: bool = True


ProductSort = Literal["price_asc", "price_desc", "rating_desc", "name_asc", "newest"]


# --------------------------------------------------------------------- cart

Quantity = Annotated[StrictInt, Field(ge=1, le=10, description="Whole number from 1 to 10.")]


class CartItemAdd(Strict):
    product_id: StrictInt
    quantity: Quantity = 1


class CartItemUpdate(Strict):
    quantity: Quantity


class CouponApply(Strict):
    code: str = Field(min_length=1, max_length=30)


# ----------------------------------------------------------------- checkout

PaymentMethod = Literal["CARD", "UPI", "COD"]
TestCard = Literal["SUCCESS", "DECLINED", "TIMEOUT", "UNAVAILABLE"]


class CheckoutRequest(Strict):
    address_id: StrictInt
    payment_method: PaymentMethod
    test_card: TestCard | None = Field(
        default=None,
        description="CARD only. Simulated outcome — no real card details are ever accepted.",
    )
    upi_id: str | None = Field(
        default=None,
        description="UPI only. Must be a simulated ID: success@shopqa, declined@shopqa, "
        "timeout@shopqa or unavailable@shopqa.",
    )
    expected_total: Decimal | None = Field(
        default=None,
        description="Total the customer saw on the review page. If prices changed, the order "
        "is refused with 409 PRICE_CHANGED so the customer can review again.",
    )

    @model_validator(mode="after")
    def _payment_fields(self):
        if self.payment_method == "CARD" and self.test_card is None:
            raise ValueError("Choose a simulated test card.")
        if self.payment_method == "UPI":
            if not self.upi_id:
                raise ValueError("Enter a simulated UPI ID.")
            if self.upi_id.lower() not in UPI_OUTCOMES:
                raise ValueError(
                    "Only simulated UPI IDs are accepted: success@shopqa, declined@shopqa, "
                    "timeout@shopqa, unavailable@shopqa."
                )
        return self


UPI_OUTCOMES = {
    "success@shopqa": "SUCCESS",
    "declined@shopqa": "DECLINED",
    "timeout@shopqa": "TIMEOUT",
    "unavailable@shopqa": "UNAVAILABLE",
}


class CheckoutValidateRequest(Strict):
    address_id: StrictInt | None = None


class CancelRequest(Strict):
    reason: str = Field(min_length=3, max_length=300)


class StatusUpdate(Strict):
    status: Literal["CONFIRMED", "SHIPPED", "DELIVERED", "CANCELLED"]
    note: str | None = Field(default=None, max_length=300)
