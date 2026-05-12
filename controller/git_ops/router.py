"""git/router.py — Git operations HTTP endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import get_service
from common import ApiResponse, JobAcceptedData
from git_ops.schemas import (
    AddRequest,
    BranchRequest,
    CheckoutRequest,
    CloneRequest,
    CommitRequest,
    MergeRequest,
    PullRequest,
    PushRequest,
    RemoteRequest,
)
from sessions.service import SessionNotFoundError

router = APIRouter()


@router.post("/clone", response_model=ApiResponse[JobAcceptedData])
def clone_repo(req: CloneRequest):
    svc = get_service("git")
    try:
        job_id = svc.clone(req.session_id, req.repo_url, req.branch)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{session_id}/status", response_model=ApiResponse[JobAcceptedData])
def get_status(session_id: str):
    svc = get_service("git")
    try:
        job_id = svc.status(session_id)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/commit", response_model=ApiResponse[JobAcceptedData])
def commit_changes(req: CommitRequest):
    svc = get_service("git")
    try:
        job_id = svc.commit(req.session_id, req.message, req.paths)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/push", response_model=ApiResponse[JobAcceptedData])
def push_changes(req: PushRequest):
    svc = get_service("git")
    try:
        job_id = svc.push(req.session_id, req.remote, req.branch)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/branch", response_model=ApiResponse[JobAcceptedData])
def branch(req: BranchRequest):
    svc = get_service("git")
    try:
        job_id = svc.branch(req.session_id, req.action, req.branch)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/checkout", response_model=ApiResponse[JobAcceptedData])
def checkout(req: CheckoutRequest):
    svc = get_service("git")
    try:
        job_id = svc.checkout(req.session_id, req.branch, req.create)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/merge", response_model=ApiResponse[JobAcceptedData])
def merge(req: MergeRequest):
    svc = get_service("git")
    try:
        job_id = svc.merge(req.session_id, req.branch)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/add", response_model=ApiResponse[JobAcceptedData])
def add_files(req: AddRequest):
    svc = get_service("git")
    try:
        job_id = svc.add(req.session_id, req.paths)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/remote", response_model=ApiResponse[JobAcceptedData])
def remote(req: RemoteRequest):
    svc = get_service("git")
    try:
        job_id = svc.remote(req.session_id, req.action, req.name, req.url)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/pull", response_model=ApiResponse[JobAcceptedData])
def pull(req: PullRequest):
    svc = get_service("git")
    try:
        job_id = svc.pull(req.session_id, req.remote, req.branch)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
