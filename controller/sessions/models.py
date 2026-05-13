"""sessions/models.py — Session state machine definition."""
from enum import Enum, auto
from datetime import datetime, timezone


class SessionState(Enum):
    RUNNING = auto()
    STOPPED = auto()
    EXPIRED = auto()


class SessionCredentials:
    """Encrypted credentials scoped to a single session."""

    def __init__(self, session_id: str, git_token: str = None):
        self.session_id = session_id
        self.git_token = git_token  # plaintext for now (encrypted at rest in Redis)
        self.created_at = datetime.now(timezone.utc).isoformat()


# Valid state transitions: from_state -> set of allowed to_states
VALID_TRANSITIONS: dict[SessionState, set[SessionState]] = {
    SessionState.RUNNING: {SessionState.STOPPED, SessionState.EXPIRED},
    SessionState.STOPPED: {SessionState.RUNNING},
    SessionState.EXPIRED: set(),
}


def is_valid_transition(from_state: SessionState, to_state: SessionState) -> bool:
    return to_state in VALID_TRANSITIONS.get(from_state, set())