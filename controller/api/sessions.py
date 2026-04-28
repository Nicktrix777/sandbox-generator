from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from orchestrator import get_orchestrator, SessionNotFoundError

router = APIRouter()


from typing import Optional

class CreateSessionRequest(BaseModel):
    user_id: str
    image: Optional[str] = None
    ttl_minutes: int = 60


class CreateSessionResponse(BaseModel):
    status: str
    data: dict


class ListSessionsResponse(BaseModel):
    status: str
    data: dict


class StopSessionResponse(BaseModel):
    status: str
    data: dict


class RestartSessionResponse(BaseModel):
    status: str
    data: dict


class GetLogsResponse(BaseModel):
    status: str
    data: dict


@router.post("/", response_model=CreateSessionResponse)
def create_session(req: CreateSessionRequest):
    try:
        session_id = get_orchestrator().create_session(
            user_id=req.user_id, image=req.image, ttl_minutes=req.ttl_minutes
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "success", "data": {"session_id": session_id}}


@router.get("/", response_model=ListSessionsResponse)
def list_sessions():
    sessions = get_orchestrator().list_sessions()
    return {"status": "success", "data": sessions}


@router.delete("/{session_id}", response_model=StopSessionResponse)
def stop_session(session_id: str):
    try:
        get_orchestrator().stop_session(session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"status": "success", "data": {"session_id": session_id}}


@router.post("/{session_id}/restart", response_model=RestartSessionResponse)
def restart_session(session_id: str):
    try:
        get_orchestrator().restart_session(session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "success", "data": {"session_id": session_id}}


@router.get("/{session_id}/logs", response_model=GetLogsResponse)
def get_session_logs(session_id: str):
    try:
        logs = get_orchestrator().get_session_logs(session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"status": "success", "data": {"logs": logs}}

