"""Centralized logging, phone masking, token redaction, and exception handling."""

import logging
import re
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

_ACK_PATH_PATTERN = re.compile(r'(/api/ack/)[^\s?#"]+')
_PHONE_IN_TEXT_PATTERN = re.compile(r"(\+?\d[\d\s\-]{5,})(\d{4})\b")

_HTTP_STATUS_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    410: "GONE",
    422: "VALIDATION_ERROR",
}


class AppError(Exception):
    """Domain error carrying an HTTP status code, machine-readable code, and detail message."""

    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail


def mask_phone(phone: str) -> str:
    """Mask all but the last 4 digits of a phone number (e.g. `+91 ******1234`)."""
    cleaned = " ".join(phone.strip().split())
    digits = [ch for ch in cleaned if ch.isdigit()]
    if len(digits) <= 4:
        return "****"
    last4 = "".join(digits[-4:])
    if cleaned.startswith("+") and " " in cleaned:
        country_code = cleaned.split(" ", 1)[0]
        return f"{country_code} ******{last4}"
    if cleaned.startswith("+91") and len(digits) >= 12:
        return f"+91 ******{last4}"
    return f"******{last4}"


def redact_log_path(path: str) -> str:
    """Redact token path segments after `/api/ack/` and strip query/fragment parts."""
    clean_path = path.split("?", 1)[0].split("#", 1)[0]
    return _ACK_PATH_PATTERN.sub(r"\1[redacted]", clean_path)


class _SensitiveLogFilter(logging.Filter):
    """Ensure application and uvicorn access logs never emit raw `/api/ack/` tokens or phone numbers."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
        except Exception:
            rendered = str(record.msg)

        mutated = False
        if "/api/ack/" in rendered:
            rendered = _ACK_PATH_PATTERN.sub(r"\1[redacted]", rendered)
            mutated = True
        if _PHONE_IN_TEXT_PATTERN.search(rendered):
            rendered = _PHONE_IN_TEXT_PATTERN.sub(
                lambda m: mask_phone(m.group(0)), rendered
            )
            mutated = True

        if mutated:
            record.msg = rendered
            record.args = None
        return True


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure root application logger and attach sensitive-data log redaction."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    app_logger = logging.getLogger("eldershield")
    uvicorn_access = logging.getLogger("uvicorn.access")
    for target in (app_logger, uvicorn_access):
        if not any(isinstance(f, _SensitiveLogFilter) for f in target.filters):
            target.addFilter(_SensitiveLogFilter())
    return app_logger


def register_exception_handlers(app: FastAPI) -> None:
    """Register global FastAPI exception handlers returning consistent {detail, code} payloads."""

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.detail,
                "code": exc.code,
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.detail,
                "code": _HTTP_STATUS_CODES.get(
                    exc.status_code, f"HTTP_{exc.status_code}"
                ),
            },
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": "Validation Error",
                "detail": jsonable_encoder(exc.errors()),
                "code": "VALIDATION_ERROR",
            },
        )

    @app.exception_handler(Exception)
    async def generic_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger = logging.getLogger("eldershield")
        safe_path = redact_log_path(request.url.path)
        logger.error(
            "Unhandled server error on %s (%s)",
            safe_path,
            type(exc).__name__,
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal Server Error",
                "detail": "An unexpected error occurred.",
                "code": "INTERNAL_SERVER_ERROR",
            },
        )
