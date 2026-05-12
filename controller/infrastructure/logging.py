"""
infrastructure/logging.py — Structured JSON logging, PII masking, and HTTP middleware.

All logging infrastructure for the sandbox-generator service lives here:
  - _JsonFormatter      : emits one JSON line per log record
  - PiiScrubber         : logging.Filter that masks PII fields before formatting
  - mask_user_id()      : helper for masking user IDs in log calls
  - mask_url_credentials(): strips tokens/passwords from URLs
  - RequestLoggingMiddleware : Starlette middleware for HTTP request/response logs
  - get_logger()        : factory — attaches formatter + scrubber to every logger
"""
from __future__ import annotations

import logging
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp


# ---------------------------------------------------------------------------
# PII masking helpers
# ---------------------------------------------------------------------------

def mask_user_id(uid: str) -> str:
    """Return a partially-masked user ID safe for log output.

    Examples:
        "abc12345"  -> "usr_****2345"
        "x"         -> "usr_****"
        ""          -> "usr_****"
    """
    if not uid or len(uid) < 4:
        return "usr_****"
    return f"usr_****{uid[-4:]}"


def mask_url_credentials(url: str) -> str:
    """Strip embedded credentials from a URL, keeping the host/path.

    Examples:
        "https://token:x@github.com/org/repo" -> "https://github.com/org/repo"
        "https://user:pass@host/path"          -> "https://host/path"
        "https://github.com/org/repo"          -> "https://github.com/org/repo"
    """
    return re.sub(r"(https?://)([^@\s]+@)", r"\1", url)


def mask_ip(ip: str) -> str:
    """Mask the last octet of an IPv4 address for /24-level anonymisation.

    Example: "192.168.1.42" -> "192.168.1.x"
    """
    if not ip:
        return "x.x.x.x"
    parts = ip.split(".")
    if len(parts) == 4:
        return f"{parts[0]}.{parts[1]}.{parts[2]}.x"
    return ip  # IPv6 or unexpected format — leave as-is


# ---------------------------------------------------------------------------
# PII scrubber — attached as a logging.Filter on every logger
# ---------------------------------------------------------------------------

# Fields that PiiScrubber will automatically mask if present on a LogRecord.
# Add to this set any time a new PII field is introduced.
_PII_FIELDS: frozenset[str] = frozenset({"user_id", "repo_url", "client_ip"})


class PiiScrubber(logging.Filter):
    """Mutates LogRecord fields in-place to remove PII before formatting.

    Designed to never drop records — it only masks, then returns True.
    """

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        if hasattr(record, "user_id") and record.user_id:  # type: ignore[attr-defined]
            record.user_id = mask_user_id(record.user_id)  # type: ignore[attr-defined]
        if hasattr(record, "repo_url") and record.repo_url:  # type: ignore[attr-defined]
            record.repo_url = mask_url_credentials(record.repo_url)  # type: ignore[attr-defined]
        if hasattr(record, "client_ip") and record.client_ip:  # type: ignore[attr-defined]
            record.client_ip = mask_ip(record.client_ip)  # type: ignore[attr-defined]
        return True


# ---------------------------------------------------------------------------
# JSON formatter
# ---------------------------------------------------------------------------

# Standard LogRecord attributes we never want in the JSON payload
_RECORD_BUILTIN_KEYS: frozenset[str] = frozenset({
    "args", "asctime", "created", "exc_info", "exc_text",
    "filename", "funcName", "id", "levelname", "levelno",
    "lineno", "module", "msecs", "message", "msg", "name",
    "pathname", "process", "processName", "relativeCreated",
    "stack_info", "thread", "threadName",
})


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key, val in record.__dict__.items():
            if key not in _RECORD_BUILTIN_KEYS:
                payload[key] = val
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


# ---------------------------------------------------------------------------
# Logger factory
# ---------------------------------------------------------------------------

def get_logger(name: str) -> logging.Logger:
    """Return a JSON-structured logger with PII scrubbing enabled.

    Log level is controlled by the ``LOG_LEVEL`` environment variable
    (default: ``INFO``).  Set ``LOG_LEVEL=DEBUG`` in development.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(_JsonFormatter())
        logger.addHandler(handler)
        logger.addFilter(PiiScrubber())
        level = os.environ.get("LOG_LEVEL", "INFO").upper()
        logger.setLevel(getattr(logging, level, logging.INFO))
        logger.propagate = False
    return logger


# ---------------------------------------------------------------------------
# HTTP request/response middleware
# ---------------------------------------------------------------------------

_http_logger = get_logger("http.access")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log every HTTP request and its response at the access layer.

    What IS logged:
      - method, path, query string (truncated to 200 chars)
      - status_code, duration_ms
      - client_ip (masked to /24 subnet by PiiScrubber)

    What is NEVER logged:
      - Request or response body (may contain file content, commands, secrets)
      - Authorization / Cookie headers
      - Any header value (header names only, if needed for debugging)
    """

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start = time.monotonic()
        client_ip = (request.client.host if request.client else "unknown")
        path = request.url.path
        query = str(request.url.query)[:200] or None

        _http_logger.info(
            "http_request",
            extra={
                "event": "http_request",
                "method": request.method,
                "path": path,
                "query": query,
                "client_ip": client_ip,  # masked by PiiScrubber
            },
        )

        try:
            response: Response = await call_next(request)
        except Exception as exc:
            duration_ms = round((time.monotonic() - start) * 1000)
            _http_logger.error(
                "http_request_error",
                extra={
                    "event": "http_request_error",
                    "method": request.method,
                    "path": path,
                    "duration_ms": duration_ms,
                    "error": str(exc),
                },
                exc_info=True,
            )
            raise

        duration_ms = round((time.monotonic() - start) * 1000)
        level = logging.WARNING if response.status_code >= 400 else logging.INFO
        _http_logger.log(
            level,
            "http_response",
            extra={
                "event": "http_response",
                "method": request.method,
                "path": path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response