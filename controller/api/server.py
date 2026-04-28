from fastapi import FastAPI

from orchestrator import get_orchestrator

from api.sessions import router as sessions_router
from api.filesystem import router as filesystem_router
from api.patch import router as patch_router
from api.sandbox import router as sandbox_router
from api.system import router as system_router
from api.docker import router as docker_router


app = FastAPI(title="AI Runtime Service")

app.include_router(sessions_router, prefix="/sessions")
app.include_router(filesystem_router, prefix="/filesystem")
app.include_router(patch_router, prefix="/patch")
app.include_router(sandbox_router, prefix="/sandbox")
app.include_router(system_router, prefix="/system")
app.include_router(docker_router, prefix="/docker")


@app.on_event("startup")
def startup():
    get_orchestrator().start()