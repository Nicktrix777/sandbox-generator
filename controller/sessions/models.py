"""sessions/models.py — Session state machine definition."""
from enum import Enum, auto


class SessionState(Enum):
    RUNNING = auto()
    STOPPED = auto()
    EXPIRED = auto()


# Valid state transitions: from_state -> set of allowed to_states
VALID_TRANSITIONS: dict[SessionState, set[SessionState]] = {
    SessionState.RUNNING: {SessionState.STOPPED, SessionState.EXPIRED},
    SessionState.STOPPED: {SessionState.RUNNING},
    SessionState.EXPIRED: set(),
}


def is_valid_transition(from_state: SessionState, to_state: SessionState) -> bool:
    return to_state in VALID_TRANSITIONS.get(from_state, set())