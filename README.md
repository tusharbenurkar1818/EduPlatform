# EduPlatform API

A backend service for an educational platform managing **users**, **sessions**, and
**evaluations**, built with FastAPI, PostgreSQL, Redis, and Docker.

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.12 |
| Framework | FastAPI (async) |
| ORM | SQLAlchemy 2.0 (async, `asyncpg`) |
| Migrations | Alembic |
| Database | PostgreSQL 16 |
| Cache / Queue | Redis 7 |
| Auth | JWT (`python-jose`) + `pwdlib`/Argon2 |
| Testing | pytest, pytest-asyncio, httpx, aiosqlite |
| Lint | Ruff |
| CI | GitHub Actions |
| Containerization | Docker & Docker Compose |

## Architecture

The project follows a layered / clean-architecture style so that HTTP concerns,
business rules, and data access are each isolated and independently testable:

```
Request
  -> app/api/routes      (HTTP layer: parses request, calls a service)
      -> app/services     (business logic, RBAC decisions, orchestration)
          -> app/repositories  (data access only — no business rules)
              -> app/models     (SQLAlchemy ORM models)
  -> app/middleware/rbac.py     (role-guard dependency, composable per-route)
  -> app/core                   (config, security, logging — cross-cutting)
  -> app/db                     (DB session + Redis client factories)
  -> app/workers                (background evaluation worker, separate process)
```

Benefits of this split:
- **Repositories** never see an `HTTPException` — they only do queries.
- **Services** hold all authorization + business rules, and are reusable outside HTTP
  (e.g. called from the worker or a script) if needed.
- **Routes** stay thin: parse → call service → return schema.

## Folder Structure

```
edu-platform/
├── app/
│   ├── api/
│   │   ├── deps.py            # get_db, get_current_user
│   │   └── routes/            # auth.py, sessions.py, evaluations.py
│   ├── core/                  # config.py, security.py, logging.py
│   ├── db/                    # base.py, session.py, redis.py
│   ├── middleware/
│   │   └── rbac.py            # require_roles() dependency factory
│   ├── models/                # SQLAlchemy ORM: User, Student, Session, Evaluation
│   ├── repositories/          # pure data-access classes
│   ├── schemas/                # Pydantic v2 request/response models
│   ├── services/                # business logic (auth, session, evaluation)
│   ├── workers/
│   │   └── evaluation_worker.py
│   └── main.py
├── alembic/                    # migrations
├── scripts/seed.py             # demo data seeder
├── tests/                      # pytest suite
├── .github/workflows/ci.yml
├── Dockerfile
├── docker-compose.yml
├── ASSESSMENT_NOTE.md
├── COMMIT_HISTORY.md
└── README.md
```

## ER Diagram

```
┌────────────┐        ┌──────────────┐        ┌────────────┐        ┌──────────────┐
│   users    │        │   students   │        │  sessions  │        │ evaluations  │
├────────────┤        ├──────────────┤        ├────────────┤        ├──────────────┤
│ id (PK)    │◄──┐    │ id (PK)      │◄──┐    │ id (PK)    │◄──┐    │ id (PK)      │
│ name       │   │    │ name         │   │    │ teacher_id │   │    │ session_id   │──┐
│ email UQ   │   ├────│ teacher_id FK│   ├────│ student_id │   ├────│  (UQ, FK)    │  │
│ password_h │   │    │ parent_id FK │───┘    │ title      │   │    │ status       │  │
│ role(enum) │   └────┘              │        │ description│   │    │ result       │  │
│ created_at │                       │        │ scheduled_at│  │    │ queued_at    │  │
│ updated_at │                       │        │ status     │   └────│ started_at   │  │
└────────────┘                       │        │ created_at │        │ completed_at │  │
                                      │        │ updated_at │        │ created_at   │  │
                                      │        └──────┬─────┘        └──────────────┘  │
                                      │               └──────────────────────────────┘  │
                                      └────────────────────────────────────────────────┘
```

Relationships:
- `users.role = teacher` → many `students` (via `students.teacher_id`)
- `users.role = parent` → many `students` (via `students.parent_id`)
- `students` → many `sessions`
- `sessions` → one `evaluations` (1:1, enforced via `UNIQUE(session_id)`)

Indexes: `users.email` (unique), `users.role`, `students.teacher_id`, `students.parent_id`,
`sessions.teacher_id`, `sessions.student_id`, `sessions.status`, `evaluations.session_id`
(unique), `evaluations.status`.

## How RBAC Works

RBAC is implemented as **FastAPI dependencies**, not raw ASGI middleware, so each route
can compose exactly the guard it needs (`app/middleware/rbac.py` + per-service checks in
`app/services/*_service.py`):

| Role | Sessions | Evaluations |
|---|---|---|
| **admin** | full CRUD on all sessions | can trigger/read all evaluations |
| **teacher** | CRUD only on sessions where `teacher_id == self.id` | can trigger/read only for own sessions |
| **parent** | read-only, only sessions belonging to their own children | read-only, only for their children's sessions |

Status codes:
- **401** — missing/invalid/expired JWT (`get_current_user` dependency)
- **403** — authenticated, but the role is fundamentally not allowed to do this
  action (e.g. a parent trying to `POST /sessions`)
- **404** — authenticated and role-eligible in general, but this *specific* resource
  isn't theirs (e.g. a teacher requesting another teacher's session, or a parent
  requesting a session for a child that isn't theirs). This is intentional: returning
  404 instead of 403 avoids leaking the existence of resources the user has no
  relationship to.

## How Redis Works (Caching)

- `GET /sessions/{id}` checks Redis first (`session:{id}` key).
- On a miss, it loads from Postgres, runs the RBAC check, and populates the cache with a
  **60 second TTL** (`SESSION_CACHE_TTL_SECONDS`).
- `PUT /sessions/{id}` and `DELETE /sessions/{id}` explicitly `DEL` the cache key so
  stale data is never served after a write.

## How the Queue Works

- `POST /sessions/{id}/evaluate` creates (or reuses) an `Evaluation` row in `QUEUED`
  status and `LPUSH`es a JSON job (`{evaluation_id, session_id}`) onto the Redis list
  `evaluation_queue`.
- A separate **worker process** (`app/workers/evaluation_worker.py`, started
  automatically by `docker compose up`) runs `BRPOP` in a loop, and for each job:
  1. Marks the evaluation `PROCESSING` (`started_at` set).
  2. Simulates work with `await asyncio.sleep(3)` (no external/LLM call).
  3. Marks it `COMPLETED` with the dummy result `"Evaluation completed successfully."`
     (`completed_at` set).
- `GET /evaluations/{id}` lets the caller poll for status/result, RBAC-scoped the same
  way as sessions.

## How to Run

```bash
cp .env.example .env   # adjust SECRET_KEY for anything beyond local dev
docker compose up --build
```

This starts Postgres, Redis, the API (after running `alembic upgrade head`), and the
worker. The API is then available at `http://localhost:8000`, with interactive docs at
`http://localhost:8000/docs`.

Seed demo data (1 admin, 2 teachers, 2 parents, 4 students, 4 sessions):

```bash
docker compose exec api python -m scripts.seed
```

Demo credentials (password for all: `Password123!`):
- `admin@eduplatform.com`
- `jane.teacher@eduplatform.com`, `mark.teacher@eduplatform.com`
- `paula.parent@eduplatform.com`, `peter.parent@eduplatform.com`

## How to Test

```bash
pip install -r requirements-dev.txt
pytest --cov=app --cov-report=term-missing
```

Tests run against an in-memory SQLite database and a fake in-memory Redis stand-in
(see `tests/conftest.py`), so the full suite runs without Docker. They cover:
authentication, RBAC (teacher/parent/admin boundaries, 401/403/404 semantics), session
CRUD, the evaluation queue endpoint, and cache population/invalidation.

## API Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/auth/register` | none | Create a teacher/parent user |
| POST | `/auth/login` | none | Get a JWT access token |
| GET | `/me` | any | Current user profile |
| POST | `/sessions` | teacher/admin | Create a session |
| GET | `/sessions` | any | List sessions scoped to role |
| GET | `/sessions/{id}` | any (scoped) | Fetch one session (cached) |
| PUT | `/sessions/{id}` | owning teacher/admin | Update a session |
| DELETE | `/sessions/{id}` | owning teacher/admin | Delete a session |
| POST | `/sessions/{id}/evaluate` | owning teacher/admin | Queue an evaluation |
| GET | `/evaluations/{id}` | any (scoped) | Fetch evaluation status/result |
| GET | `/health` | none | Liveness/readiness probe |

Full request/response schemas and examples are available via Swagger at `/docs`
(OpenAPI JSON at `/openapi.json`).

## Screenshots

_Add screenshots after running the app locally:_

- `docs/screenshots/swagger-overview.png` — Swagger UI endpoint list
- `docs/screenshots/auth-flow.png` — register/login flow
- `docs/screenshots/evaluation-flow.png` — queue → worker logs → completed evaluation

## Further Reading

- [`ASSESSMENT_NOTE.md`](./ASSESSMENT_NOTE.md) — design rationale, tradeoffs, and
  production readiness gaps.
- [`COMMIT_HISTORY.md`](./COMMIT_HISTORY.md) — suggested incremental commit history.
