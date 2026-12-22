"""Registration, login, token refresh, logout (spec §6)."""

from datetime import timedelta

from fastapi import APIRouter, Request, Response
from sqlalchemy import func, select

from app.config import get_settings
from app.database import utcnow
from app.errors import AppError
from app.logging_config import log_event
from app.models import LoginAttempt, RefreshToken, Role, User
from app.schemas import LoginRequest, RefreshRequest, RegisterRequest, UserOut, ok
from app.security import (
    ACCESS_COOKIE,
    DB,
    REFRESH_COOKIE,
    CurrentUser,
    create_token,
    decode_token,
    dummy_verify,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


def user_out(user: User) -> dict:
    return UserOut(id=user.id, first_name=user.first_name, last_name=user.last_name, email=user.email,
                   roles=user.role_names, created_at=user.created_at).model_dump()


def _issue_tokens(db, response: Response, user: User) -> dict:
    s = get_settings()
    access_life = timedelta(minutes=s.access_token_expire_minutes)
    refresh_life = timedelta(days=s.refresh_token_expire_days)
    access, _ = create_token(user.id, "access", access_life, user.role_names)
    refresh, jti = create_token(user.id, "refresh", refresh_life)
    db.add(RefreshToken(user_id=user.id, jti=jti, expires_at=utcnow() + refresh_life))
    db.commit()
    cookie = {"httponly": True, "secure": s.cookie_secure, "samesite": "lax", "path": s.base_path}
    response.set_cookie(ACCESS_COOKIE, access, max_age=int(access_life.total_seconds()), **cookie)
    response.set_cookie(REFRESH_COOKIE, refresh, max_age=int(refresh_life.total_seconds()), **cookie)
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "expires_in": int(access_life.total_seconds()),
        "user": user_out(user),
    }


def _clear_cookies(response: Response) -> None:
    path = get_settings().base_path
    response.delete_cookie(ACCESS_COOKIE, path=path)
    response.delete_cookie(REFRESH_COOKIE, path=path)


@router.post("/register", status_code=201, summary="Create a customer account")
def register(body: RegisterRequest, db: DB):
    if db.scalar(select(User).where(User.email == body.email)):
        log_event("register_rejected_duplicate", 30)
        raise AppError(409, "EMAIL_ALREADY_REGISTERED", "An account with this email already exists.",
                       [{"field": "email", "message": "An account with this email already exists."}])
    user = User(first_name=body.first_name, last_name=body.last_name, email=body.email,
                password_hash=hash_password(body.password))
    user.roles.append(db.scalar(select(Role).where(Role.name == "customer")))
    db.add(user)
    db.commit()
    log_event("user_registered", user_id=user.id)
    return ok({"message": "Registration successful. Please log in.", "user": user_out(user)})


@router.post("/login", summary="Log in; sets HttpOnly cookies and also returns tokens for API clients")
def login(body: LoginRequest, response: Response, db: DB):
    s = get_settings()
    email = body.email.strip().lower()
    window_start = utcnow() - timedelta(minutes=s.login_window_minutes)
    failures = db.scalar(
        select(func.count()).select_from(LoginAttempt).where(
            LoginAttempt.email == email, LoginAttempt.success.is_(False), LoginAttempt.created_at >= window_start
        )
    )
    if failures >= s.login_max_failed_attempts:
        log_event("login_rate_limited", 30)
        raise AppError(429, "TOO_MANY_LOGIN_ATTEMPTS",
                       f"Too many failed login attempts. Please try again in {s.login_window_minutes} minutes.",
                       headers={"Retry-After": str(s.login_window_minutes * 60)})

    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        dummy_verify()
    valid = user is not None and user.is_active and verify_password(body.password, user.password_hash)
    db.add(LoginAttempt(email=email, success=valid))
    db.commit()
    if not valid:
        log_event("login_failed", 30)
        # Same message whether the email exists or not (no account enumeration).
        raise AppError(401, "INVALID_CREDENTIALS", "Invalid email or password.")
    log_event("login_succeeded", user_id=user.id)
    return ok(_issue_tokens(db, response, user))


def _valid_refresh(db, token: str) -> tuple[RefreshToken, User]:
    payload = decode_token(token, "refresh")
    record = db.scalar(select(RefreshToken).where(RefreshToken.jti == payload["jti"]))
    if record is None or record.revoked_at is not None or record.expires_at <= utcnow():
        raise AppError(401, "TOKEN_REVOKED", "Your session is no longer valid. Please log in again.")
    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise AppError(401, "TOKEN_REVOKED", "Your session is no longer valid. Please log in again.")
    return record, user


@router.post("/refresh", summary="Exchange a refresh token for new tokens (rotation)")
def refresh(request: Request, response: Response, db: DB, body: RefreshRequest | None = None):
    token = (body.refresh_token if body else None) or request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise AppError(401, "UNAUTHENTICATED", "Please log in to continue.")
    record, user = _valid_refresh(db, token)
    record.revoked_at = utcnow()  # each refresh token works once
    return ok(_issue_tokens(db, response, user))


@router.post("/logout", status_code=204, summary="Revoke the refresh token and clear cookies")
def logout(request: Request, db: DB, body: RefreshRequest | None = None):
    token = (body.refresh_token if body else None) or request.cookies.get(REFRESH_COOKIE)
    if token:
        try:
            record, user = _valid_refresh(db, token)
            record.revoked_at = utcnow()
            db.commit()
            log_event("logout", user_id=user.id)
        except AppError:
            pass  # already invalid: logging out still succeeds
    response = Response(status_code=204)
    _clear_cookies(response)
    return response


@router.get("/me", summary="The logged-in user")
def me(user: CurrentUser):
    return ok(user_out(user))
