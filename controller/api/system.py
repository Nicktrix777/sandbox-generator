from fastapi import APIRouter, HTTPException

from orchestrator import get_orchestrator, SessionNotFoundError

router = APIRouter()


@router.get("/health")
def health():
    # delegate to orchestrator for potential expanded diagnostics
    state = get_orchestrator().system_health()
    return {"status": "success", "data": state}


@router.post("/reaper/run-once")
def run_reaper():
    try:
        result = get_orchestrator().run_reaper_once()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return {"status": "success", "data": {"result": result}}

