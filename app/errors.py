"""One error shape for every failure.

    {"error": {"code": "...", "message": "...", "details": [{"field": ..., "message": ...}],
               "correlation_id": "..."}}

Stack traces are never returned to clients.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.logging_config import correlation_id_var

log = logging.getLogger("shopqa")


class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict] | None = None,
        headers: dict | None = None,
        extra: dict | None = None,
    ):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or []
        self.headers = headers
        self.extra = extra or {}


def field_error(field: str, message: str, code: str = "VALIDATION_ERROR") -> AppError:
    return AppError(422, code, message, [{"field": field, "message": message}])


def not_found(what: str = "Resource") -> AppError:
    return AppError(404, "NOT_FOUND", f"{what} not found.")


def error_body(code: str, message: str, details: list | None = None, extra: dict | None = None) -> dict:
    body = {"code": code, "message": message, "details": details or [], "correlation_id": correlation_id_var.get()}
    body.update(extra or {})
    return {"error": body}


_STATUS_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
}


_FRIENDLY = {
    "int_type": "Must be a whole number.",
    "int_parsing": "Must be a whole number.",
    "int_from_float": "Must be a whole number.",
    "missing": "This field is required.",
    "extra_forbidden": "This field is not allowed.",
    "bool_type": "Must be true or false.",
    "bool_parsing": "Must be true or false.",
    "string_type": "Must be text.",
    "decimal_parsing": "Must be a number.",
    "decimal_type": "Must be a number.",
    "json_invalid": "The request body is not valid JSON.",
    "model_attributes_type": "The request body must be a JSON object.",
    "dict_type": "The request body must be a JSON object.",
}


def _field_name(loc: tuple) -> str:
    parts = [str(p) for p in loc if p not in ("body", "query", "path", "header", "cookie")]
    return ".".join(parts) or "request"


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(exc.code, exc.message, exc.details, exc.extra),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        details = []
        for err in exc.errors():
            msg = _FRIENDLY.get(err.get("type", ""), err.get("msg", "Invalid value"))
            # Pydantic prefixes custom validator messages with "Value error, ".
            msg = msg.removeprefix("Value error, ")
            if err.get("type") in ("greater_than_equal", "less_than_equal", "greater_than", "less_than"):
                msg = f"{msg[0].upper()}{msg[1:]}."
            details.append({"field": _field_name(tuple(err.get("loc", ()))), "message": msg})
        return JSONResponse(
            status_code=422,
            content=error_body("VALIDATION_ERROR", "One or more fields are invalid.", details),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException):
        code = _STATUS_CODES.get(exc.status_code, "ERROR")
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        if exc.status_code == 404 and message == "Not Found":
            message = "The requested resource was not found."
        return JSONResponse(status_code=exc.status_code, content=error_body(code, message), headers=exc.headers)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        log.exception("unhandled_error", extra={"event": "unhandled_error", "error_code": "INTERNAL_ERROR"})
        return JSONResponse(
            status_code=500,
            content=error_body("INTERNAL_ERROR", "Something went wrong on our side. Please try again."),
        )
