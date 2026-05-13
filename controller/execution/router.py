"""execution/router.py — Code execution and Docker build HTTP endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app import get_service
from common import ApiResponse, JobAcceptedData, OkData
from execution.schemas import JobData, LogsData, RunBashRequest, RunExecRequest
from sessions.service import SessionNotFoundError

router = APIRouter()


@router.post("/bash", response_model=ApiResponse[JobAcceptedData])
def run_bash(req: RunBashRequest):
    svc = get_service("execution")
    try:
        job_id = svc.run_bash(req.session_id, req.command)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{session_id}/exec", response_model=ApiResponse[JobAcceptedData])
def run_exec(session_id: str, req: RunExecRequest):
    svc = get_service("execution")
    try:
        job_id = svc.run_exec(session_id, req.command, req.timeout, req.workdir)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{session_id}/build", response_model=ApiResponse[JobAcceptedData])
def build_image(session_id: str):
    svc = get_service("execution")
    try:
        job_id = svc.build_image(session_id)
        return ApiResponse(status="pending", data=JobAcceptedData(job_id=job_id))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/jobs/{job_id}", response_model=ApiResponse[JobData])
def get_job_status(job_id: str):
    svc = get_service("execution")
    job = svc.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    data = JobData(**job) if isinstance(job, dict) else JobData.model_validate(job)
    return ApiResponse(status="success", data=data)


@router.get("/jobs/{job_id}/stream")
async def stream_job_output(job_id: str):
    """Server-sent events stream — not wrapped in ApiResponse (streaming transport)."""
    svc = get_service("execution")
    job = svc.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return StreamingResponse(
        svc.redis_bus.stream_output(job_id),
        media_type="text/event-stream",
    )


@router.delete("/jobs/{job_id}", response_model=ApiResponse[OkData])
def cancel_job(job_id: str):
    svc = get_service("execution")
    try:
        svc.cancel_job(job_id)
        return ApiResponse(status="success", data=OkData(message="Job cancelled"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/{session_id}/logs", response_model=ApiResponse[LogsData])
def get_logs(session_id: str):
    svc = get_service("execution")
    try:
        logs = svc.get_session_logs(session_id)
        return ApiResponse(status="success", data=LogsData(session_id=session_id, logs=logs))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
