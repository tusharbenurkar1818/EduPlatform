# Suggested Commit History

A realistic incremental history for this project, oldest first:

1. `chore: initial FastAPI project setup and dependencies`
2. `feat: add Pydantic Settings-based config and structured logging`
3. `feat: add SQLAlchemy async engine/session and declarative base`
4. `feat: define User, Student, Session, Evaluation ORM models`
5. `feat: add initial Alembic migration for core schema`
6. `feat: add JWT security utils (hashing, token create/decode)`
7. `feat: implement /auth/register, /auth/login, /me endpoints`
8. `feat: add repository layer for users/students/sessions/evaluations`
9. `feat: add role-based access control dependency (require_roles)`
10. `feat: implement session CRUD endpoints with RBAC enforcement`
11. `feat: add Redis client factory and cache session reads (60s TTL)`
12. `feat: invalidate session cache on update/delete`
13. `feat: implement evaluation queue endpoint (Redis LPUSH)`
14. `feat: add background evaluation worker (BRPOP + status lifecycle)`
15. `chore: add Dockerfile and docker-compose (api, db, redis, worker)`
16. `feat: add database seed script with demo users/students/sessions`
17. `test: add pytest fixtures with in-memory DB and fake Redis`
18. `test: add auth, RBAC, session CRUD, evaluation, and cache tests`
19. `ci: add GitHub Actions workflow (lint + test with coverage gate)`
20. `docs: add README with architecture, ER diagram, and run instructions`
21. `docs: add assessment note and suggested commit history`
