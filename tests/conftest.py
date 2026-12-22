"""Test fixtures: every test gets a fresh SQLite database with the seeded catalog.

No demo accounts are seeded; tests create the users they need. No network, no paid services.
"""

import os
import tempfile
import uuid
from pathlib import Path

_DB_FILE = Path(tempfile.gettempdir()) / f"shopqa-test-{uuid.uuid4().hex}.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_DB_FILE.as_posix()}"
os.environ["APP_ENV"] = "test"
os.environ["SEED_DEMO_ACCOUNTS"] = "false"
os.environ["LOG_LEVEL"] = "WARNING"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app import seed  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Product, Role, User  # noqa: E402
from app.security import hash_password  # noqa: E402

API = "/shopqa/api/v1"
PASSWORD = "Secret@123"


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed.run(db, demo=False)
    yield


def pytest_sessionfinish(session, exitstatus):
    engine.dispose()
    _DB_FILE.unlink(missing_ok=True)


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


def make_user(email: str, roles=("customer",)) -> User:
    with SessionLocal() as s:
        user = User(first_name="Test", last_name="User", email=email, password_hash=hash_password(PASSWORD))
        user.roles.extend(s.scalars(select(Role).where(Role.name.in_(roles))).all())
        s.add(user)
        s.commit()
        return user


def login(email: str) -> TestClient:
    client = TestClient(app)
    r = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return client


@pytest.fixture
def anon() -> TestClient:
    return TestClient(app)


@pytest.fixture
def customer() -> TestClient:
    make_user("buyer@example.com")
    return login("buyer@example.com")


@pytest.fixture
def other_customer() -> TestClient:
    make_user("other@example.com")
    return login("other@example.com")


@pytest.fixture
def admin() -> TestClient:
    make_user("boss@example.com", roles=("admin",))
    return login("boss@example.com")


def product_id(sku: str) -> int:
    with SessionLocal() as s:
        return s.scalar(select(Product.id).where(Product.sku == sku))


def stock_of(sku: str) -> int:
    with SessionLocal() as s:
        return s.scalar(select(Product.stock).where(Product.sku == sku))


VALID_ADDRESS = {
    "full_name": "Test Buyer",
    "mobile": "9876543210",
    "line1": "12 MG Road",
    "line2": None,
    "city": "Pune",
    "state": "Maharashtra",
    "postal_code": "411001",
    "country": "India",
}


def add_address(client: TestClient) -> int:
    r = client.post(f"{API}/addresses", json=VALID_ADDRESS)
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


def place(client: TestClient, address_id: int, key: str | None = None, **payment):
    body = {"address_id": address_id, "payment_method": "CARD", "test_card": "SUCCESS", **payment}
    if body["payment_method"] != "CARD":
        body.pop("test_card", None)
    return client.post(f"{API}/orders", json=body, headers={"Idempotency-Key": key or uuid.uuid4().hex})
