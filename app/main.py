"""ShopQA application entry point.

Everything is served under BASE_PATH (default /shopqa):
  /shopqa/               web pages (frontend/)
  /shopqa/api/v1/...     REST API
  /shopqa/docs           Swagger UI
  /shopqa/health, /ready health checks
"""

import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.config import get_settings
from app.database import SessionLocal
from app.errors import error_body, register_error_handlers
from app.logging_config import configure_logging, correlation_id_var, log_event
from app.routes import account, admin, auth, catalog, shopping

settings = get_settings()
settings.validate_for_production()
configure_logging(settings.log_level)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
BASE = settings.base_path


@asynccontextmanager
async def lifespan(_: FastAPI):
    log_event("app_started", env=settings.app_env)
    yield
    log_event("app_stopped")


app = FastAPI(
    title="ShopQA API",
    version="1.0.0",
    description=(
        "Practice e-commerce API by **Prashant Testing Academy**. All transactions are fictional.\n\n"
        "Authenticate with `POST /auth/login`, then click **Authorize** and paste the `access_token`."
    ),
    docs_url=f"{BASE}/docs",
    redoc_url=f"{BASE}/redoc",
    openapi_url=f"{BASE}/openapi.json",
    lifespan=lifespan,
)
register_error_handlers(app)

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
# Pages load only our own scripts/styles. Swagger/ReDoc pull assets from a CDN, so they're excluded.
_CSP = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
_DOCS_PATHS = (f"{BASE}/docs", f"{BASE}/redoc")


@app.middleware("http")
async def request_context(request: Request, call_next):
    incoming = request.headers.get("X-Correlation-ID", "")
    cid = incoming if 8 <= len(incoming) <= 64 and incoming.replace("-", "").isalnum() else uuid.uuid4().hex
    token = correlation_id_var.set(cid)
    start = time.perf_counter()
    try:
        try:
            response = await call_next(request)
        except Exception as exc:
            # Full details go to the private server log only; the client gets a generic message.
            logging.getLogger("shopqa").error(
                "unhandled_error",
                exc_info=exc,
                extra={"event": "unhandled_error", "endpoint": request.url.path, "error_code": "INTERNAL_ERROR",
                       "error_type": type(exc).__name__},
            )
            response = JSONResponse(status_code=500, content=error_body(
                "INTERNAL_ERROR", "Something went wrong on our side. Please try again."))
        response.headers["X-Correlation-ID"] = cid
        for key, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        if not request.url.path.startswith(_DOCS_PATHS):
            response.headers.setdefault("Content-Security-Policy", _CSP)
        if request.url.path.startswith(f"{BASE}/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
            log_event(
                "api_request",
                method=request.method,
                endpoint=request.url.path,
                http_status=response.status_code,
                duration_ms=round((time.perf_counter() - start) * 1000, 1),
                user_id=getattr(request.state, "user_id", None),
            )
        return response
    finally:
        correlation_id_var.reset(token)


for module in (auth, account, catalog, shopping, admin):
    app.include_router(module.router, prefix=settings.api_prefix)


@app.get(f"{BASE}/health", tags=["Health"], summary="Liveness check")
def health():
    return {"status": "ok"}


_DB_REASONS = (
    ("password authentication failed", "AUTH_FAILED"),
    ("tenant or user not found", "UNKNOWN_DATABASE_USER"),
    ("could not translate host name", "HOST_NOT_FOUND"),
    ("failed to resolve host", "HOST_NOT_FOUND"),
    ("name or service not known", "HOST_NOT_FOUND"),
    ("nodename nor servname", "HOST_NOT_FOUND"),
    ("timeout", "TIMEOUT"),
    ("timed out", "TIMEOUT"),
    ("connection refused", "CONNECTION_REFUSED"),
    ("ssl", "SSL_ERROR"),
    ("does not exist", "DATABASE_OR_TABLE_MISSING"),
    ("max client connections", "TOO_MANY_CONNECTIONS"),
)


def _db_failure_reason(exc: Exception) -> str:
    """A coarse, non-sensitive category for operators checking /ready."""
    text_ = str(exc).lower()
    return next((reason for needle, reason in _DB_REASONS if needle in text_), "OTHER")


@app.get(f"{BASE}/ready",tags=["Health"], summary="Readiness check (database reachable)")
def ready():
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception as exc:
        logging.getLogger("shopqa").error(
            "readiness_failed", exc_info=exc,
            extra={"event": "readiness_failed", "error_type": type(exc).__name__},
        )
        # Only the error class and a coarse reason are public — never the message, which can name hosts.
        return JSONResponse(status_code=503, content={"status": "unavailable", "database": "unreachable",
                                                      "error_type": type(exc).__name__,
                                                      "reason": _db_failure_reason(exc)})
    return {"status": "ready", "database": "ok"}


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(f"{BASE}/")


# Must be last: catches every remaining path under BASE and serves the pages.
app.mount(BASE, StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
