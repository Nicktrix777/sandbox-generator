"""
sessions/registry.py — Session Registry

Owns the Redis registry of all active/stopped sessions.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Dict, Optional
import redis

from infrastructure.logging import get_logger
from sessions.models import SessionState, is_valid_transition


class SessionRegistry:
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = get_logger(self.__class__.__name__)

    # ------------------------------------------------------------------
    # writes
    # ------------------------------------------------------------------

    def create_session(
        self,
        session_id: str,
        container_id: str,
        user_id: str,
        expires_at: str,
        image: str,
    ) -> None:
        data = {
            "container_id": container_id,
            "user_id": user_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": expires_at,
            "state": SessionState.RUNNING.name,
            "image": image,
        }
        self.redis.hset(f"session:{session_id}", mapping=data)
        self.logger.debug(
            "registry_session_created",
            extra={"event": "registry_session_created", "session_id": session_id},
        )

    def update_state(self, session_id: str, state: SessionState):
        if not self.redis.exists(f"session:{session_id}"):
            raise ValueError("Session not found")

        current_state_str = self.redis.hget(f"session:{session_id}", "state")
        if current_state_str:
            current_state = SessionState[current_state_str]
            if not is_valid_transition(current_state, state):
                self.logger.warning(
                    "registry_invalid_transition",
                    extra={
                        "event": "registry_invalid_transition",
                        "session_id": session_id,
                        "from_state": current_state.name,
                        "to_state": state.name,
                    },
                )
                raise ValueError(f"Invalid state transition from {current_state.name} to {state.name}")

        updates = {"state": state.name}

        if state.name in ("STOPPED", "EXPIRED"):
            stopped_at = self.redis.hget(f"session:{session_id}", "stopped_at")
            if not stopped_at:
                updates["stopped_at"] = datetime.now(timezone.utc).isoformat()

        self.redis.hset(f"session:{session_id}", mapping=updates)
        self.logger.info(
            "registry_state_transition",
            extra={
                "event": "registry_state_transition",
                "session_id": session_id,
                "to_state": state.name,
            },
        )

    def update_container_id(self, session_id: str, container_id: str):
        if not self.redis.exists(f"session:{session_id}"):
            raise ValueError("Session not found")

        self.redis.hset(f"session:{session_id}", "container_id", container_id)

    def set_env(self, session_id: str, env_vars: dict[str, str]) -> None:
        if not self.redis.exists(f"session:{session_id}"):
            raise ValueError("Session not found")
        if env_vars:
            self.redis.hset(f"session:{session_id}:env", mapping=env_vars)

    # ------------------------------------------------------------------
    # reads
    # ------------------------------------------------------------------

    def get_session(self, session_id: str) -> Optional[Dict]:
        data = self.redis.hgetall(f"session:{session_id}")
        if not data:
            return None
        return data

    def get_env(self, session_id: str) -> dict[str, str]:
        return self.redis.hgetall(f"session:{session_id}:env")

    def get_active_minutes(self, session_id: str) -> float:
        session = self.get_session(session_id)
        if not session:
            return 0.0

        created_str = session.get("created_at")
        if not created_str:
            return 0.0

        created_at = datetime.fromisoformat(created_str)
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)

        end_str = session.get("stopped_at")
        if end_str:
            end_at = datetime.fromisoformat(end_str)
            if end_at.tzinfo is None:
                end_at = end_at.replace(tzinfo=timezone.utc)
        else:
            end_at = datetime.now(timezone.utc)

        delta = (end_at - created_at).total_seconds()
        return round(max(delta, 0.0) / 60, 4)

    def list_sessions(self) -> Dict:
        keys = self.redis.keys("session:*")
        result = {}
        for key in keys:
            if key.count(":") == 1:
                session_id = key.split(":", 1)[1]
                result[session_id] = self.redis.hgetall(key)
        return result