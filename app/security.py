"""Password hashing, JWT creation/verification and auth dependencies.

Browser: access/refresh tokens live in HttpOnly cookies (JavaScript can't read
them). API clients (Postman, Requests): send `Authorization: Bearer <token>`.
"""

import uuid
from datetime import timedelta
from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, utcnow
from app.errors import AppError
from app.models import User

ACCESS_COOKIE = "shopqa_access"
REFRESH_COOKIE = "shopqa_refresh"
ALGORITHM = "HS256"

_hasher = PasswordHash.recommended()  # Argon2id
_bearer = HTTPBearer(auto_error=False, description="Access token from POST /auth/login")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(password, hashed)
    except Exception:
        return False


# Used to keep login timing similar whether or not the email exists.
_DUMMY_HASH = hash_password("not-a-real-password-Aa1!")


def dummy_verify() -> None:
    verify_password("wrong-password", _DUMMY_HASH)


def create_token(user_id: int, token_type: str, lifetime: timedelta, roles: list[str] | None = None) -> tuple[str, str]:
    jti = uuid.uuid4().hex
    now = utcnow()
    payload = {"sub": str(user_id), "type": token_type, "jti": jti, "iat": now, "exp": now + lifetime}
    if roles is not None:
        payload["roles"] = roles
    return jwt.encode(payload, get_settings().secret_key, algorithm=ALGORITHM), jti


def decode_token(token: str, expected_type: str) -> dict:
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise AppError(401, "TOKEN_EXPIRED", "Your session has expired. Please log in again.")
    except jwt.InvalidTokenError:
        raise AppError(401, "TOKEN_INVALID", "Invalid authentication token.")
    if payload.get("type") != expected_type:
        raise AppError(401, "TOKEN_INVALID", "Invalid authentication token.")
    return payload


def _unauthenticated() -> AppError:
    return AppError(
        401, "UNAUTHENTICATED", "Please log in to continue.", headers={"WWW-Authenticate": "Bearer"}
    )


def get_optional_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User | None:
    token = creds.credentials if creds else request.cookies.get(ACCESS_COOKIE)
    if not token:
        return None
    payload = decode_token(token, "access")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise _unauthenticated()
    request.state.user_id = user.id
    return user


def get_current_user(user: Annotated[User | None, Depends(get_optional_user)]) -> User:
    if user is None:
        raise _unauthenticated()
    return user


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if not user.has_role("admin"):
        raise AppError(403, "FORBIDDEN", "You do not have permission to perform this action.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalUser = Annotated[User | None, Depends(get_optional_user)]
AdminUser = Annotated[User, Depends(require_admin)]
DB = Annotated[Session, Depends(get_db)]
