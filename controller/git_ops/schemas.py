"""git/schemas.py — Pydantic request/response models for the Git domain.

All Git operations are async (queued to the Redis worker), so responses
use JobAcceptedData from common.py rather than domain-specific payloads.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------


class CloneRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    repo_url: str = Field(..., min_length=1, description="Remote repository URL to clone")
    branch: str = Field("main", description="Branch to checkout after clone")


class CommitRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1, description="Commit message")
    paths: list[str] = Field(default=["."], description="Paths to stage before committing")


class PushRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    remote: str = Field("origin", description="Remote name")
    branch: str = Field("main", description="Branch to push to")


class BranchRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    action: str = Field("list", description="Action: list | create | delete")
    branch: str = Field("", description="Branch name (required for create/delete)")


class CheckoutRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    branch: str = Field(..., min_length=1, description="Branch to checkout")
    create: bool = Field(False, description="Create the branch if it does not exist")


class MergeRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    branch: str = Field(..., min_length=1, description="Source branch to merge into HEAD")


class AddRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    paths: list[str] = Field(default=["."], description="Paths to stage")


class RemoteRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    action: str = Field("add", description="Action: add | remove | list")
    name: str = Field("origin", description="Remote name")
    url: str = Field("", description="Remote URL (required for add)")


class PullRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    remote: str = Field("origin", description="Remote name")
    branch: str = Field("main", description="Branch to pull from")
