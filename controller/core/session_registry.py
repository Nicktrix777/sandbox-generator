from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional

from core.logger import get_logger
from core.state_machine import SessionState


class SessionRegistry:
    def __init__(self, registry_path: Path):
        self.registry_path = registry_path
        self.logger = get_logger(self.__class__.__name__)

        self.registry_path.parent.mkdir(parents=True, exist_ok=True)

        if not self.registry_path.exists():
            self.registry_path.write_text(json.dumps({}, indent=2))

    def _load(self) -> Dict:
        try:
            return json.loads(self.registry_path.read_text())
        except json.JSONDecodeError:
            self.logger.warning("Registry file corrupted or empty, initializing to empty dict")
            self._save({})
            return {}

    def _save(self, data: Dict):
        self.registry_path.write_text(json.dumps(data, indent=2))

    def create_session(
        self,
        session_id: str,
        container_id: str,
        user_id: str,
        expires_at: str,
        image: str,
    ):
        data = self._load()

        data[session_id] = {
            "container_id": container_id,
            "user_id": user_id,
            "created_at": datetime.utcnow().isoformat(),
            "expires_at": expires_at,
            "state": SessionState.RUNNING.name,
            "image": image,
        }

        self._save(data)

        self.logger.info(
            "registry_session_created",
            extra={"session_id": session_id, "container_id": container_id},
        )

    def update_state(self, session_id: str, state: SessionState):
        data = self._load()

        if session_id not in data:
            raise ValueError("Session not found")

        data[session_id]["state"] = state.name
        self._save(data)

    def update_container_id(self, session_id: str, container_id: str):
        data = self._load()

        if session_id not in data:
            raise ValueError("Session not found")

        data[session_id]["container_id"] = container_id
        self._save(data)

    def update_expires_at(self, session_id: str, expires_at: str):
        data = self._load()

        if session_id not in data:
            raise ValueError("Session not found")

        data[session_id]["expires_at"] = expires_at
        self._save(data)

    def update_image(self, session_id: str, image: str):
        """Change the image associated with a session (used by build)."""
        data = self._load()

        if session_id not in data:
            raise ValueError("Session not found")

        data[session_id]["image"] = image
        self._save(data)

    def get_session(self, session_id: str) -> Optional[Dict]:
        data = self._load()
        return data.get(session_id)

    def list_sessions(self) -> Dict:
        return self._load()