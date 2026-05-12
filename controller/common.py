"""
common.py — Shared API envelope models used by every domain router.

All endpoints return ApiResponse[T] so consumers always get a consistent
{status, data, error} shape regardless of which domain they call.
"""
from __future__ import annotations

from typing import Generic, Optional, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """Standard service-wide response envelope.

    status:  "success" | "pending" | "error"
    data:    domain-specific payload (None on errors / async-accepted)
    error:   human-readable error detail (None on success)
    """

    status: str
    data: Optional[T] = None
    error: Optional[str] = None

    model_config = {"populate_by_name": True}


# ---------------------------------------------------------------------------
# Reusable payload models shared across multiple domains
# ---------------------------------------------------------------------------


class JobAcceptedData(BaseModel):
    """Returned when a task has been queued for async execution."""

    job_id: str


class OkData(BaseModel):
    """Returned for simple success acknowledgements with no payload."""

    message: str = "ok"
