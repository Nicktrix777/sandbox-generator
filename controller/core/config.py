"""Configuration handling for the AI controller."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict


class Config:
    """Simple configuration container backed by environment variables."""

    def __init__(self, env: Dict[str, str] = None) -> None:
        self._env = env or {}

    def get(self, key: str, default: Any = None) -> Any:
        return self._env.get(key, default)
