"""sessions/router.py — Session management HTTP endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import get_service
from common import ApiResponse, OkData
from sessions.schemas import (
    CreateSessionData,
    CreateSessionRequest,
    SessionData,
    SessionListData,
    SetEnvRequest,
)
from sessions.service import SessionNotFoundError

router = APIRouter()


@router.post("/", response_model=ApiResponse[CreateSessionData], status_code=201)
def create_session(req: CreateSessionRequest):
    svc = get_service("session")
    try:
        session_id = svc.create_session(
            user_id=req.user_id,
            image=req.image,
            ttl_minutes=req.ttl_minutes,
            git_token=req.git_token,
        )
        return ApiResponse(status="success", data=CreateSessionData(session_id=session_id))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{session_id}/env", response_model=ApiResponse[OkData])
def set_env(session_id: str, req: SetEnvRequest):
    svc = get_service("session")
    try:
        svc.set_env(session_id, req.vars)
        return ApiResponse(status="success", data=OkData())
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.delete("/{session_id}", response_model=ApiResponse[OkData])
def stop_session(session_id: str):
    svc = get_service("session")
    try:
        svc.stop_session(session_id)
        return ApiResponse(status="success", data=OkData())
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{session_id}/restart", response_model=ApiResponse[OkData])
def restart_session(session_id: str):
    svc = get_service("session")
    try:
        svc.restart_session(session_id)
        return ApiResponse(status="success", data=OkData())
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/", response_model=ApiResponse[SessionListData])
def list_sessions():
    svc = get_service("session")
    raw = svc.list_sessions()
    sessions = [SessionData(**s) if isinstance(s, dict) else SessionData.model_validate(s) for s in raw]
    return ApiResponse(status="success", data=SessionListData(sessions=sessions))


@router.get("/{session_id}", response_model=ApiResponse[SessionData])
def get_session(session_id: str):
    svc = get_service("session")
    try:
        raw = svc.get_session(session_id)
        data = SessionData(**raw) if isinstance(raw, dict) else SessionData.model_validate(raw)
        return ApiResponse(status="success", data=data)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
