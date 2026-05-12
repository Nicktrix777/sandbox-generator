"""execution/schemas.py — Pydantic request/response models for the Execution domain."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------


class RunBashRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    command: str = Field(..., min_length=1, description="Shell command to execute")


class RunExecRequest(BaseModel):
    command: str = Field(..., min_length=1, description="Command to run inside the container")
    timeout: int = Field(120, ge=1, le=3600, description="Max execution time in seconds")
    workdir: str = Field(".", description="Working directory inside the container")


# ---------------------------------------------------------------------------
# Response data payloads
# ---------------------------------------------------------------------------


class JobData(BaseModel):
    job_id: str
    status: str
    exit_code: Optional[int] = None
    output: Optional[str] = None
    error: Optional[str] = None
    duration_ms: Optional[int] = None
    extra: Optional[dict[str, Any]] = None


class LogsData(BaseModel):
    session_id: str
    logs: list[str]
