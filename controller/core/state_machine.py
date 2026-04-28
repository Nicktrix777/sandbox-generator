"""Placeholder for state machine implementation."""

# TODO: implement controller state transitions
from enum import Enum

class SessionState(Enum):
    CREATED = "created"
    RUNNING = "running"
    STOPPED = "stopped"
    EXPIRED = "expired"
    ERROR = "error"