"""Profile and address book (spec §10)."""

from fastapi import APIRouter, Response
from sqlalchemy import exists, select

from app.errors import AppError, not_found
from app.models import Address, Order
from app.routes.auth import user_out
from app.schemas import AddressIn, AddressOut, UserUpdate, ok
from app.security import DB, CurrentUser

router = APIRouter(tags=["Account"])


@router.get("/users/me")
def get_profile(user: CurrentUser):
    return ok(user_out(user))


@router.patch("/users/me")
def update_profile(body: UserUpdate, user: CurrentUser, db: DB):
    if body.first_name is not None:
        user.first_name = body.first_name
    if body.last_name is not None:
        user.last_name = body.last_name
    db.commit()
    return ok(user_out(user))


def _own(db, user_id: int, address_id: int) -> Address:
    address = db.get(Address, address_id)
    if address is None or address.user_id != user_id:
        raise not_found("Address")
    return address


@router.get("/addresses")
def list_addresses(user: CurrentUser, db: DB):
    rows = db.scalars(select(Address).where(Address.user_id == user.id).order_by(Address.id)).all()
    return ok([AddressOut.model_validate(a).model_dump() for a in rows])


@router.post("/addresses", status_code=201)
def create_address(body: AddressIn, user: CurrentUser, db: DB):
    count = len(db.scalars(select(Address.id).where(Address.user_id == user.id)).all())
    if count >= 10:
        raise AppError(422, "ADDRESS_LIMIT", "You can save at most 10 addresses.")
    address = Address(user_id=user.id, **body.model_dump())
    db.add(address)
    db.commit()
    return ok(AddressOut.model_validate(address).model_dump())


@router.put("/addresses/{address_id}")
def update_address(address_id: int, body: AddressIn, user: CurrentUser, db: DB):
    address = _own(db, user.id, address_id)
    for key, value in body.model_dump().items():
        setattr(address, key, value)
    db.commit()  # past orders keep their own address snapshot
    return ok(AddressOut.model_validate(address).model_dump())


@router.delete("/addresses/{address_id}", status_code=204)
def delete_address(address_id: int, user: CurrentUser, db: DB):
    address = _own(db, user.id, address_id)
    if db.scalar(select(exists().where(Order.address_id == address.id))):
        raise AppError(409, "ADDRESS_IN_USE", "This address is used by an order and cannot be deleted.")
    db.delete(address)
    db.commit()
    return Response(status_code=204)
