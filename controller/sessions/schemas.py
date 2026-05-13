"""sessions/schemas.py — Pydantic request/response models for the Sessions domain."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------


class CreateSessionRequest(BaseModel):
    user_id: str = Field(..., min_length=1, description="Owner of the session")
    image: Optional[str] = Field(None, description="Docker image to use; defaults to service default")
    ttl_minutes: int = Field(60, ge=1, le=1440, description="Session lifetime in minutes")
    git_token: Optional[str] = Field(None, description="Per-session git token for authenticated git operations")


class SetEnvRequest(BaseModel):
    vars: dict[str, str] = Field(..., description="Environment variables to inject into the container")


# ---------------------------------------------------------------------------
# Response data payloads  (wrapped in ApiResponse[T] by the router)
# ---------------------------------------------------------------------------


class CreateSessionData(BaseModel):
    session_id: str


class SessionData(BaseModel):
    session_id: str
    user_id: str
    state: str
    image: Optional[str] = None
    created_at: Optional[str] = None
    ttl_minutes: Optional[int] = None


class SessionListData(BaseModel):
    sessions: list[SessionData]
