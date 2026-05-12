# Sandbox Generator — Logging Conventions

All logging infrastructure lives in `infrastructure/logging.py`.

## Adding a log call

```python
from infrastructure.logging import get_logger

class MyService:
    def __init__(self):
        self.logger = get_logger(self.__class__.__name__)

    def do_thing(self, session_id: str) -> None:
        self.logger.info(
            "thing_done",                    # short snake_case event name = first arg
            extra={
                "event": "thing_done",       # always repeat as field for log querying
                "session_id": session_id,
            },
        )
```

## Event naming

`<domain>_<verb>_<noun>` in snake_case. Examples:

| ✅ Good | ❌ Bad |
|---|---|
| `session_created` | `SessionCreated` |
| `fs_file_written` | `file write` |
| `git_op_dispatched` | `git dispatched job` |
| `execution_job_cancelled` | `cancelJob` |

## Log levels

| Level | When to use |
|---|---|
| `DEBUG` | Routine reads, reaper ticks, registry lookups — high volume, filtered in prod |
| `INFO` | State changes, job dispatch, lifecycle events — always visible |
| `WARNING` | Recoverable errors, security violations, unexpected state |
| `ERROR` | Unrecoverable failures (use `exc_info=True` to attach stack trace) |

`LOG_LEVEL` env var controls the threshold (default: `INFO`; set `DEBUG` locally).

## PII masking rules

| Field | Rule | Helper |
|---|---|---|
| `user_id` | Auto-masked by `PiiScrubber` if passed in `extra={}` | Pass raw; scrubber handles it |
| `repo_url` | Auto-masked by `PiiScrubber` | Pass raw OR call `mask_url_credentials()` |
| `client_ip` | Auto-masked by `PiiScrubber` to /24 subnet | Middleware handles this |
| `env var values` | **Never log values** — log key names only | `"var_names": list(env.keys())` |
| `file content` | **Never log** | Log `content_bytes=len(content.encode())` |
| `diff content` | **Never log** | Log `file_path` only |
| `command` (full) | Truncate to 120 chars | `command[:120]` as `command_preview` |
| `JWT token` | **Never log** | Already handled by middleware exclusion |
| `MinIO secret` | **Never log** | Read from env, never referenced in logs |

## Fields that are always safe to log

- `session_id` (random UUID — not PII)
- `job_id` (random UUID)
- `artifact_name`, `version`
- `path` (filesystem path within workspace)
- `action`, `event`, `status`
- `duration_ms`, `exit_code`, `content_bytes`, `size_bytes`
- `method`, `path`, `status_code` (HTTP fields)
- `error` (exception message — but avoid including user input verbatim)

## PII fields that require masking

| Field | Auto-masked by PiiScrubber? | Manual helper needed? |
|---|---|---|
| `user_id` | ✅ Yes | Optional: `mask_user_id()` for Redis payloads |
| `repo_url` | ✅ Yes | Optional: `mask_url_credentials()` for Redis payloads |
| `client_ip` | ✅ Yes (middleware only) | `mask_ip()` if used elsewhere |
| Env var values | ❌ No — just don't log them | Log `var_names` list instead |
| File/diff content | ❌ No — just don't log them | Log byte count only |

## HTTP middleware

`RequestLoggingMiddleware` (in `infrastructure/logging.py`) automatically logs:
- `http_request` — `method`, `path`, `query` (truncated), `client_ip` (masked)
- `http_response` — `method`, `path`, `status_code`, `duration_ms`

`4xx/5xx` responses are logged at `WARNING` level; `2xx/3xx` at `INFO`.

The middleware **never** logs request/response bodies or the `Authorization` header.
