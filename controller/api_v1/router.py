"""
api_v1/router.py — Versioned API aggregator.

Mounts all domain routers under /api/v1 with a shared auth dependency.
To add v2 in the future: create an api_v2/ package and mount it in app.py
alongside this router.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from infrastructure.auth import require_auth
from sessions.router import router as sessions_router
from execution.router import router as execution_router
from filesystem.router import router as filesystem_router
from artifacts.router import router as artifacts_router
from git_ops.router import router as git_router

v1_router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(require_auth)],
)

v1_router.include_router(sessions_router,   prefix="/sessions",   tags=["v1 · sessions"])
v1_router.include_router(execution_router,  prefix="/execution",  tags=["v1 · execution"])
v1_router.include_router(filesystem_router, prefix="/filesystem", tags=["v1 · filesystem"])
v1_router.include_router(artifacts_router,  prefix="/artifacts",  tags=["v1 · artifacts"])
v1_router.include_router(git_router,        prefix="/git",        tags=["v1 · git"])
