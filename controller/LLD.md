# Controller Package — Low-Level Design

## Purpose

The `controller` package is the application entrypoint for the sandbox generator service. It assembles the domain services, configures the FastAPI application, mounts the versioned API router, and exposes operational health endpoints.

The package contains:
- `app.py` — primary entrypoint, DI container, lifecycle management, and HTTP app configuration
- `common.py` — shared API response envelope and reusable payload models
- `LOGGING.md` — logging conventions for the broader service
- `requirements.txt` — runtime dependencies for controller and the service

## Package Boundaries

The controller package is intentionally thin. It does not contain business logic. Instead it:
- wires infrastructure and domain services together
- builds the global service registry
- configures FastAPI lifecycle hooks and middleware
- mounts versioned routers under `/api/v1`
- exposes lightweight system health endpoints outside the versioned prefix

The package depends on the following domains and infrastructure packages:
- `infrastructure` (logging, db, redis_bus, auth)
- `sessions` (registry, service)
- `execution` (docker manager, sandbox, service)
- `filesystem` (secure filesystem, patch engine, service)
- `artifacts` (service)
- `metrics` (repository)
- `git_ops` (service)

## Files

### `app.py`

Responsibilities:
- build and maintain a process-global `_services` registry
- construct FastAPI app with versioned routing and middleware
- initialize database and background session reaper
- provide lightweight `health` and `deep_health` endpoints
- defer import of `api_v1.router` until after app initialization to avoid circular imports

Key functions and objects:

#### `_build_services()`

Builds all required service objects and returns them in a dictionary.

It performs these steps:
1. resolve workspace roots from environment variables:
   - `WORKSPACE_PATH` → default `/workspace`
   - `AUDIT_PATH` → default `/audit`
2. create the `audit_root` directory if missing
3. instantiate infrastructure objects:
   - `RedisBus`
   - `SessionRegistry`
   - `PostgresMetricsRepository`
4. instantiate execution objects:
   - `DockerSessionManager`
   - `Sandbox`
5. instantiate filesystem objects:
   - `SecureFilesystem`
   - `PatchEngine`
6. instantiate domain services:
   - `SessionService`
   - `ExecutionService`
   - `FilesystemService`
   - `ArtifactService`
   - `GitService`
7. associate the Docker manager with the session registry via `docker.registry`
8. return a service dictionary keyed by domain name

Return object keys:
- `session`
- `execution`
- `filesystem`
- `artifact`
- `git`
- `metrics`
- `redis_bus`

#### `get_service(name: str)`

A simple accessor for retrieving wired services from the global `_services` registry.

#### `lifespan(app: FastAPI)`

Implements FastAPI lifespan semantics via `asynccontextmanager`.

Startup behavior:
- call `init_db()` to prepare database connectivity
- build service graph via `_build_services()`
- start the session reaper background task via `session.start_reaper()`
- log `sandbox_service_started`

Shutdown behavior:
- log `sandbox_service_stopped`

#### `app = FastAPI(...)`

FastAPI app configuration:
- `title`: `Sandbox Generator`
- `description`: `Secure, isolated code execution and artifact export service.`
- `version`: `1.0.0`
- `lifespan`: controller package lifespan function
- `docs_url`, `redoc_url`, `openapi_url` configured under `/api/v1`

Router and middleware:
- adds `RequestLoggingMiddleware`
- includes `v1_router` from `api_v1.router`

#### Health endpoints

The controller exposes two endpoints outside `/api/v1`:
- `GET /health`
- `GET /health/deep`

`/health` returns a simple JSON status.

`/health/deep` performs dependency checks for:
- Docker API connectivity
- Redis connectivity
- PostgreSQL connectivity
- MinIO bucket accessibility

Deep health uses the global `_services` registry to verify each dependency.

### `common.py`

Defines common response models used by all API routers.

Models:
- `ApiResponse[T]`
  - `status`: `success` | `pending` | `error`
  - `data`: optional payload
  - `error`: optional error string
- `JobAcceptedData`
  - `job_id`: string
- `OkData`
  - `message`: defaults to `ok`

Purpose:
- ensure a consistent response envelope across all controllers
- reduce repeated schema definitions in domain routers

### `LOGGING.md`

Documents logging conventions for the service.

Its primary guidance includes:
- log naming conventions
- log level usage
- PII masking rules
- safe and forbidden log fields
- HTTP request/response logging policy

### `requirements.txt`

Defines Python runtime dependencies for the controller package and the full service.

Notable packages:
- `fastapi`
- `uvicorn[standard]`
- `pydantic`
- `sqlalchemy`
- `redis`
- `docker`
- `boto3`

## API Routing and Versioning

The controller package mounts domain routers using a versioned aggregator in `api_v1/router.py`.

Routes are grouped under `/api/v1` and protected by shared auth:
- `/api/v1/sessions`
- `/api/v1/execution`
- `/api/v1/filesystem`
- `/api/v1/artifacts`
- `/api/v1/git`

All routers are included under the `v1_router` object and share `Depends(require_auth)`.

### Router composition

The FastAPI application setup follows this composition:

- `app` (FastAPI)
  - `RequestLoggingMiddleware`
  - `v1_router` mounted under `/api/v1`
    - `sessions_router`
    - `execution_router`
    - `filesystem_router`
    - `artifacts_router`
    - `git_router`

## Runtime Behavior

### Startup

When the process starts:
1. FastAPI calls `lifespan` startup logic
2. `init_db()` initializes database connection and schema as needed
3. `_build_services()` constructs the service graph
4. `SessionService.start_reaper()` begins periodic cleanup of stale sessions
5. Logging emits `sandbox_service_started`

### Request handling

For each incoming request:
- request logging middleware captures request metadata (without bodies)
- auth dependency validates access for `/api/v1/*`
- router dispatch sends request to the appropriate domain router
- domain logic executes using service instances from the global registry where needed

### Shutdown

On graceful shutdown:
- FastAPI triggers lifespan teardown
- the controller logs `sandbox_service_stopped`
- background tasks and connections are expected to stop via domain service implementations

## Data Flow and Dependency Graph

The controller package builds the following core dependency graph:

- `RedisBus` → communication bus for pub/sub and status
- `SessionRegistry` → session lifecycle storage, backed by Redis client
- `PostgresMetricsRepository` → metrics persistence
- `DockerSessionManager` → container orchestration in workspace
- `Sandbox` → temporary execution environment management
- `SecureFilesystem` → workspace file access guard
- `PatchEngine` → file patch application layer
- `SessionService` → session lifecycle orchestration
- `ExecutionService` → execution job orchestration
- `FilesystemService` → filesystem operations and patching
- `ArtifactService` → artifact generation and MinIO upload
- `GitService` → git operation orchestration

The controller wires these objects so domain services can coordinate across infrastructure layers.

## Environment and Configuration

Environment variables used by the controller package:
- `WORKSPACE_PATH` — root path for workspace mounts (`/workspace` default)
- `AUDIT_PATH` — audit artifact root (`/audit` default)
- logging configuration is inherited from `infrastructure/logging.py`

## Non-Functional Considerations

- The controller package is designed for testability: individual services can be overridden at the package boundary for tests.
- The `app.py` startup path is intentionally minimal and deterministic.
- Health endpoints are lightweight and suitable for readiness/liveness probes.
- API versioning is explicit, with a clear path to future versions.

## Notes for Maintainers

- Add new domain routers by updating `api_v1/router.py`.
- If new shared response types are required, add them in `common.py` and reuse `ApiResponse`.
- Keep controller logic limited to wiring and HTTP concerns; business rules belong in domain packages.
- Avoid importing domain routers before `app` creation to prevent circular import issues.

## Diagram

```mermaid
flowchart TD
  subgraph Controller
    A[app.py] --> B[FastAPI app]
    B --> C[RequestLoggingMiddleware]
    B --> D[v1_router]
    B --> E[/health]
    B --> F[/health/deep]
    A --> G[_services registry]
  end

  subgraph Versioned API
    D --> H[sessions_router]
    D --> I[execution_router]
    D --> J[filesystem_router]
    D --> K[artifacts_router]
    D --> L[git_router]
  end

  subgraph Infrastructure
    M[RedisBus]
    N[PostgresMetricsRepository]
    O[DockerSessionManager]
    P[Sandbox]
    Q[SecureFilesystem]
    R[PatchEngine]
  end

  subgraph Services
    S[SessionService]
    T[ExecutionService]
    U[FilesystemService]
    V[ArtifactService]
    W[GitService]
  end

  G --> S
  G --> T
  G --> U
  G --> V
  G --> W
  S --> M
  S --> O
  T --> O
  T --> P
  U --> Q
  U --> R
  V --> O
  V --> S
```
