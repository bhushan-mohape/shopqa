"""API tests: registration, login, tokens, logout, authorization (spec §6)."""

from tests.conftest import API, PASSWORD, make_user

GOOD = {
    "first_name": "Asha",
    "last_name": "Verma",
    "email": "  Asha.Verma@Example.com ",
    "password": "Secret@123",
    "confirm_password": "Secret@123",
    "accept_terms": True,
}


def fields(r):
    return {d["field"] for d in r.json()["error"]["details"]}


def test_register_success_normalizes_email(anon):
    r = anon.post(f"{API}/auth/register", json=GOOD)
    assert r.status_code == 201
    user = r.json()["data"]["user"]
    assert user["email"] == "asha.verma@example.com" and user["roles"] == ["customer"]
    assert "password" not in r.text.lower().replace("passwords", "")


def test_register_duplicate_email_case_insensitive(anon):
    anon.post(f"{API}/auth/register", json=GOOD)
    r = anon.post(f"{API}/auth/register", json={**GOOD, "email": "ASHA.VERMA@example.com"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"


def test_register_validation_errors_are_field_level(anon):
    bad = {**GOOD, "first_name": "A", "password": "weakpass", "confirm_password": "weakpass", "accept_terms": False}
    r = anon.post(f"{API}/auth/register", json=bad)
    assert r.status_code == 422
    assert {"first_name", "password", "accept_terms"} <= fields(r)
    assert r.json()["error"]["correlation_id"]


def test_register_password_mismatch(anon):
    r = anon.post(f"{API}/auth/register", json={**GOOD, "confirm_password": "Secret@124"})
    assert r.status_code == 422 and "Passwords do not match." in r.text


def test_login_success_sets_httponly_cookies(anon):
    make_user("a@example.com")
    r = anon.post(f"{API}/auth/login", json={"email": "A@example.com ", "password": PASSWORD})
    assert r.status_code == 200
    assert r.json()["data"]["token_type"] == "bearer"
    cookies = r.headers.get_list("set-cookie")
    assert any("shopqa_access=" in c and "HttpOnly" in c for c in cookies)
    assert anon.get(f"{API}/auth/me").json()["data"]["email"] == "a@example.com"


def test_login_failure_is_generic(anon):
    make_user("a@example.com")
    wrong_pw = anon.post(f"{API}/auth/login", json={"email": "a@example.com", "password": "Wrong@123"})
    no_user = anon.post(f"{API}/auth/login", json={"email": "nobody@example.com", "password": "Wrong@123"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json()["error"]["message"] == no_user.json()["error"]["message"] == "Invalid email or password."


def test_login_rate_limited_after_five_failures(anon):
    make_user("a@example.com")
    for _ in range(5):
        assert anon.post(f"{API}/auth/login", json={"email": "a@example.com", "password": "Bad@1234"}).status_code == 401
    r = anon.post(f"{API}/auth/login", json={"email": "a@example.com", "password": PASSWORD})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_bearer_token_works_without_cookies(anon):
    make_user("a@example.com")
    token = anon.post(f"{API}/auth/login", json={"email": "a@example.com", "password": PASSWORD}).json()["data"]["access_token"]
    anon.cookies.clear()
    assert anon.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert anon.get(f"{API}/auth/me", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_refresh_rotates_and_old_token_is_revoked(anon):
    make_user("a@example.com")
    first = anon.post(f"{API}/auth/login", json={"email": "a@example.com", "password": PASSWORD}).json()["data"]
    anon.cookies.clear()
    r = anon.post(f"{API}/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert r.status_code == 200
    again = anon.post(f"{API}/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert again.status_code == 401 and again.json()["error"]["code"] == "TOKEN_REVOKED"


def test_logout_revokes_refresh_token(customer):
    refresh = customer.cookies.get("shopqa_refresh")
    assert customer.post(f"{API}/auth/logout").status_code == 204
    r = customer.post(f"{API}/auth/refresh", json={"refresh_token": refresh})
    assert r.status_code == 401


def test_protected_routes_need_login(anon):
    for method, path in [("get", "/cart"), ("get", "/orders"), ("get", "/addresses"), ("get", "/users/me")]:
        assert getattr(anon, method)(f"{API}{path}").status_code == 401


def test_customer_cannot_use_admin_routes(customer, anon):
    assert customer.get(f"{API}/admin/orders").status_code == 403
    assert anon.get(f"{API}/admin/orders").status_code == 401
    body = {"sku": "NEW-1", "name": "X", "category_id": 1, "brand": "B", "original_price": "10.00"}
    assert customer.post(f"{API}/products", json=body).status_code == 403
