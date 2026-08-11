# Assessment Note

## 1. Why this database schema was chosen

The schema mirrors the real-world relationships in the domain directly: a `User` table
with a `role` enum covers admin/teacher/parent without three near-identical tables, while
`Student` sits as the join point between a teacher and a parent (each student has exactly
one teacher and one parent in this simplified model). `Session` belongs to a student
(and, redundantly but usefully, denormalizes `teacher_id` onto the session itself — see
below), and `Evaluation` is a 1:1 child of `Session`, enforced with a unique constraint on
`session_id` rather than making evaluation columns part of the sessions table. Keeping
evaluations separate lets the row carry its own lifecycle (`QUEUED` → `PROCESSING` →
`COMPLETED`) and timestamps without cluttering the session record, and lets the queue
worker update evaluations without touching session rows at all — smaller transactions,
less lock contention.

Foreign keys are `ON DELETE CASCADE` so that deleting a user or session cleans up
dependent rows rather than leaving orphans, which is appropriate for this assessment
scope (in production, soft deletes would likely replace hard cascades — see below).

## 2. Normalization tradeoffs

The schema is in 3NF for the core entities, with one deliberate denormalization:
`sessions.teacher_id` duplicates information reachable via `sessions.student_id ->
students.teacher_id`. This trades a small amount of redundancy (and a theoretical risk of
the two disagreeing if a student's teacher assignment changes after sessions already
exist) for two real benefits: RBAC checks on sessions become a single indexed
`WHERE teacher_id = :user_id` instead of a join through `students`, and the query planner
has less work to do on the hottest read path (`GET /sessions`). Given that student → teacher
reassignment is expected to be rare and auditable, this tradeoff favors read
performance and simpler authorization code over strict normalization purity.

## 3. How RBAC would change

**A fourth role** (e.g. `coordinator`, who oversees several teachers): the RBAC layer
already isolates all authorization logic in `app/services/*_service.py` methods (not
scattered across routes), so adding a role means adding one more branch per method
(`if user.role == UserRole.COORDINATOR: ...`) plus deciding its scope — most naturally, "all
sessions/evaluations belonging to teachers assigned to this coordinator," which would
require a new `coordinator_id` column on `users` (self-referential) or a join table if
coordinators can oversee overlapping groups of teachers.

**Nested organizations** (e.g. schools containing teachers/parents/students, with
platform admins vs. school admins): this is a bigger structural change. It would mean
introducing an `Organization` table, adding `organization_id` to `User` (and possibly
`Student`), and changing every scoping query from "is this the same user" to "is this
resource within a scope the user can see," most naturally implemented with a
`get_accessible_organization_ids(user)` helper injected into repository queries. Role
checks would become two-dimensional (role × organization), which is a good signal to
move from ad-hoc `if` branches into a small policy/permission table if the number of
roles keeps growing.

## 4. What is missing before production

- **Secrets management** — `.env` files are fine for local dev; production needs a
  secrets manager (AWS Secrets Manager, Vault, etc.) with rotation, and `SECRET_KEY`
  must never be a static default.
- **Rate limiting** — none currently exists; `/auth/login` in particular needs
  brute-force protection (e.g. Redis-backed token bucket per IP/email).
- **Monitoring & Observability** — no metrics (Prometheus/OpenTelemetry), tracing, or
  APM. Worker queue depth and evaluation latency are exactly the kind of thing that
  needs dashboards and alerts in production.
- **Logging** — current logging is structured but local-only; production needs
  centralized log shipping (e.g. to a log aggregator) with correlation/request IDs.
- **Alembic migration strategy** — currently a single hand-written baseline migration;
  production needs a policy for backward-compatible migrations (expand/contract),
  migration review in CI, and a rollback plan.
- **CI/CD** — CI runs lint + tests; there's no CD (build/push image, deploy, smoke test)
  and no environment promotion (staging → prod) or gated approvals.
- **Horizontal scaling** — the API is stateless and scales horizontally as-is, but the
  worker is a single consumer; production would need multiple worker replicas with
  idempotent job handling.
- **Background jobs** — a raw Redis list works for this assessment, but lacks retries,
  dead-letter handling, and visibility timeouts; a proper task queue (Celery, RQ, or
  Redis Streams with consumer groups) would be worth it at scale.
- **Distributed locking** — not needed yet since each evaluation job is independent, but
  would become necessary if multiple workers could race on the same resource (e.g. a
  Redis-based lock via `redlock` or a Postgres advisory lock).
- **Security improvements** — no refresh tokens/token revocation, no email
  verification, no password complexity policy beyond a minimum length, no audit log of
  who accessed/modified what, and CORS/security headers aren't configured yet.
