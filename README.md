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

---

## Prerequisites

Make sure you have the following installed before running the project:

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (includes Docker Compose)
- [Git](https://git-scm.com/)
- Python 3.12+ _(only needed if running tests locally without Docker)_

---

## Setup & Installation

### 1. Clone the repository

```bash
git clone https://github.com/yourusername/edu-platform.git
cd edu-platform
```

### 2. Create the environment file

```bash
cp .env.example .env
```

The default `.env` works out of the box for local development. If you're deploying anywhere beyond localhost, update `SECRET_KEY` with a strong random value:

```bash
# Generate a secure key
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Paste the output as the value of `SECRET_KEY` in your `.env`.

### 3. Build and start all services

```bash
docker compose up --build
```

This single command:
- Builds the API and worker Docker images
- Starts PostgreSQL 16 and Redis 7
- Runs `alembic upgrade head` to apply all database migrations
- Starts the FastAPI server on port `8000`
- Starts the background evaluation worker

Wait until you see:
```
api-1  | INFO: Uvicorn running on http://0.0.0.0:8000
```

### 4. Seed demo data

In a new terminal tab, run:

```bash
docker compose exec api python -m scripts.seed
```

This creates:
- 1 admin, 2 teachers, 2 parents
- 4 students linked to teachers and parents
- 4 sessions across various statuses (scheduled, completed, cancelled)

---

## Running the API

Once the stack is up, the API is available at:

| URL | Description |
|---|---|
| `http://localhost:8000/docs` | Swagger UI — interactive API explorer |
| `http://localhost:8000/redoc` | ReDoc — clean read-only docs |
| `http://localhost:8000/health` | Health check (no auth needed) |
| `http://localhost:8000/openapi.json` | Raw OpenAPI schema |

---

## How to Use the API (Step by Step)

### Step 1 — Login and get a token

Open `http://localhost:8000/docs`, find `POST /auth/login`, click **Try it out**, and execute with:

```json
{
  "email": "admin@eduplatform.com",
  "password": "Password123!"
}
```

Copy the `access_token` from the response.

### Step 2 — Authorize in Swagger

1. Click the **Authorize** button (top right, padlock icon)
2. Scroll to **BearerAuth (http, Bearer)**
3. Paste your token → click **Authorize** → **Close**

All protected endpoints will now work.

### Step 3 — Try the endpoints

**Get your profile:**
```
GET /me
```

**List all sessions:**
```
GET /sessions
```

**Get a single session:**
```
GET /sessions/{id}
```

**Create a session** (teacher or admin only):
```json
POST /sessions
{
  "title": "Algebra Class",
  "description": "Linear equations",
  "student_id": "<student_id>",
  "scheduled_at": "2026-09-01T10:00:00Z"
}
```

**Update a session:**
```json
PUT /sessions/{id}
{
  "title": "Updated Title",
  "status": "completed"
}
```

**Delete a session:**
```
DELETE /sessions/{id}
→ HTTP 204 (no body)
```

**Queue an evaluation:**
```
POST /sessions/{id}/evaluate
→ Returns evaluation_id and status QUEUED
```

**Poll evaluation result** (worker processes it in ~3 seconds):
```
GET /evaluations/{id}
→ Returns status COMPLETED with result
```

---

## Demo Credentials

Password for all accounts: `Password123!`

| Role | Email |
|---|---|
| Admin | `admin@eduplatform.com` |
| Teacher | `jane.teacher@eduplatform.com` |
| Teacher | `mark.teacher@eduplatform.com` |
| Parent | `paula.parent@eduplatform.com` |
| Parent | `peter.parent@eduplatform.com` |

---

## Seeded Data IDs

Use these IDs directly in Swagger to test endpoints without creating new records.

**Sessions:**

| Title | ID |
|---|---|
| Algebra Fundamentals | `8782e819-602b-48f0-832c-b4bd4dea2b04` |
| Intro to Chemistry | `5ffeeea2-b7e0-48ae-9b8a-99930e21cd05` |
| Reading Comprehension | `b91cc8f7-4b5e-4cfd-9d9e-1a7139e01e44` |
| World History | `e520d13d-b62a-4f4f-b2f8-1eb62ffb76a5` |

**Students:**

| Name | ID |
|---|---|
| Sam Student | `3e66d10e-c78a-4bce-8a3e-28f77b2b1527` |
| Sara Student | `298280bd-b894-4d75-a902-69703972543e` |
| Leo Student | `4940b0c8-472d-4a95-a2b6-0fabb60dbf8e` |
| Lily Student | `a603fcad-b39e-4a79-8d8b-ed1968d8ccc1` |

---

## How to Run Tests

Tests use an in-memory SQLite database and a fake Redis — no Docker needed.

```bash
# Install dev dependencies
pip install -r requirements-dev.txt

# Run the full test suite
pytest --cov=app --cov-report=term-missing
```

Test coverage includes: authentication, RBAC boundaries (401/403/404), session CRUD, evaluation queue, and Redis cache population/invalidation.

---

## Stopping the Stack

```bash
# Stop all containers (preserves data volumes)
docker compose down

# Stop and wipe all data (clean slate)
docker compose down -v
```

---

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
│   ├── schemas/               # Pydantic v2 request/response models
│   ├── services/              # business logic (auth, session, evaluation)
│   ├── workers/
│   │   └── evaluation_worker.py
│   └── main.py
├── alembic/                   # migrations
├── scripts/seed.py            # demo data seeder
├── tests/                     # pytest suite
├── .github/workflows/ci.yml
├── Dockerfile
├── docker-compose.yml
└── README.md
```

## ER Diagram

```
┌────────────┐        ┌──────────────┐        ┌────────────┐        ┌──────────────┐
│   users    │        │   students   │        │  sessions  │        │ evaluations  │
├────────────┤        ├──────────────┤        ├────────────┤        ├──────────────┤
│ id (PK)    │◄──┐    │ id (PK)      │◄──┐    │ id (PK)    │◄──┐    │ id (PK)      │
│ name       │   │    │ name         │   │    │ teacher_id │   │    │ session_id   │
│ email UQ   │   ├────│ teacher_id FK│   ├────│ student_id │   ├────│ status       │
│ password_h │   │    │ parent_id FK │───┘    │ title      │   │    │ result       │
│ role(enum) │   └────┘              │        │ description│   │    │ queued_at    │
│ created_at │                       │        │ scheduled_at│  │    │ started_at   │
│ updated_at │                       │        │ status     │   │    │ completed_at │
└────────────┘                       │        │ created_at │   │    │ created_at   │
                                      │        │ updated_at │   └────┘              │
                                      │        └────────────┘                       │
                                      └─────────────────────────────────────────────┘
```

## How RBAC Works

| Role | Sessions | Evaluations |
|---|---|---|
| **admin** | full CRUD on all sessions | can trigger/read all evaluations |
| **teacher** | CRUD only on own sessions (`teacher_id == self.id`) | can trigger/read only for own sessions |
| **parent** | read-only, only sessions for their own children | read-only, only for their children's sessions |

Status codes:
- **401** — missing/invalid/expired JWT
- **403** — authenticated but role not allowed for this action
- **404** — authenticated and role-eligible, but resource doesn't belong to you (intentional: avoids leaking resource existence)

## How Redis Works (Caching)

- `GET /sessions/{id}` checks Redis first (`session:{id}` key, 60s TTL).
- On a miss, loads from Postgres, runs RBAC check, then populates cache.
- `PUT` and `DELETE` on a session explicitly invalidate its cache key.

## How the Evaluation Queue Works

- `POST /sessions/{id}/evaluate` creates an `Evaluation` row in `QUEUED` status and pushes a job onto the `evaluation_queue` Redis list.
- The worker process runs `BRPOP` in a loop and for each job:
  1. Marks evaluation `PROCESSING`
  2. Simulates work with `asyncio.sleep(3)`
  3. Marks it `COMPLETED` with result `"Evaluation completed successfully."`
- `GET /evaluations/{id}` lets you poll for status and result.

## API Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/auth/register` | none | Create a teacher/parent user |
| POST | `/auth/login` | none | Get a JWT access token |
| GET | `/me` | any | Current user profile |
| POST | `/sessions` | teacher/admin | Create a session |
| GET | `/sessions` | any | List sessions scoped to role |
| GET | `/sessions/{id}` | any (scoped) | Fetch one session (Redis cached) |
| PUT | `/sessions/{id}` | owning teacher/admin | Update a session |
| DELETE | `/sessions/{id}` | owning teacher/admin | Delete a session |
| POST | `/sessions/{id}/evaluate` | owning teacher/admin | Queue an evaluation |
| GET | `/evaluations/{id}` | any (scoped) | Fetch evaluation status/result |
| GET | `/health` | none | Liveness/readiness probe |

## Further Reading

- [`ASSESSMENT_NOTE.md`](./ASSESSMENT_NOTE.md) — design rationale, tradeoffs, and production readiness gaps.
- [`COMMIT_HISTORY.md`](./COMMIT_HISTORY.md) — suggested incremental commit history.
