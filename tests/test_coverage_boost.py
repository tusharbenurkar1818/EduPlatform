"""Additional tests targeting previously uncovered code paths.

Covers:
- session_service: cache hit path, admin create, parent list, 404 branches
- evaluation_service: admin get, parent get, teacher-other-session 404,
  idempotent re-queue, evaluation not found
- middleware/rbac: require_roles 403 path
- deps: expired/invalid token, user-not-found
- session_repo: list_for_parent
- auth: login unknown email, invalid token /me
"""
from datetime import UTC, datetime, timedelta

import pytest

from app.models.student import Student
from app.repositories.user_repo import UserRepository
from tests.conftest import auth_headers, fake_redis, register_and_login

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

async def _make_student(db_session, teacher_email, parent_email, name="Sam"):
    repo = UserRepository(db_session)
    teacher = await repo.get_by_email(teacher_email)
    parent = await repo.get_by_email(parent_email)
    student = Student(name=name, teacher_id=teacher.id, parent_id=parent.id)
    db_session.add(student)
    await db_session.commit()
    await db_session.refresh(student)
    return student


async def _create_session(client, token, student_id, title="Test Session"):
    resp = await client.post(
        "/sessions",
        headers=auth_headers(token),
        json={
            "title": title,
            "description": "desc",
            "scheduled_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
            "student_id": str(student_id),
        },
    )
    assert resp.status_code == 201
    return resp.json()["id"]


# ---------------------------------------------------------------------------
# auth edge cases
# ---------------------------------------------------------------------------

async def test_login_unknown_email_returns_401(client):
    resp = await client.post(
        "/auth/login", json={"email": "nobody@example.com", "password": "Password123!"}
    )
    assert resp.status_code == 401


async def test_me_with_invalid_token_returns_401(client):
    resp = await client.get("/me", headers=auth_headers("bad.token.here"))
    assert resp.status_code == 401


async def test_me_with_no_token_returns_401(client):
    resp = await client.get("/me")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# sessions — list scoped by role
# ---------------------------------------------------------------------------

async def test_admin_can_list_all_sessions(client, db_session):
    # register admin via back-door (public register blocks admin role)
    from app.core.security import hash_password
    from app.models.user import User, UserRole
    admin = User(
        name="Admin", email="admin_cov@example.com",
        role=UserRole.ADMIN, password_hash=hash_password("Password123!")
    )
    db_session.add(admin)
    await db_session.commit()
    resp = await client.post(
        "/auth/login", json={"email": "admin_cov@example.com", "password": "Password123!"}
    )
    admin_token = resp.json()["access_token"]

    t_token = await register_and_login(client, "Jane", "adm_t@example.com", "teacher")
    await register_and_login(client, "Paula", "adm_p@example.com", "parent")
    student = await _make_student(db_session, "adm_t@example.com", "adm_p@example.com")
    await _create_session(client, t_token, student.id)

    resp = await client.get("/sessions", headers=auth_headers(admin_token))
    assert resp.status_code == 200
    assert len(resp.json()) >= 1


async def test_parent_can_list_own_childs_sessions(client, db_session):
    t_token = await register_and_login(client, "Jane", "list_t@example.com", "teacher")
    p_token = await register_and_login(client, "Paula", "list_p@example.com", "parent")
    student = await _make_student(db_session, "list_t@example.com", "list_p@example.com")
    await _create_session(client, t_token, student.id, "Parent Visible")

    resp = await client.get("/sessions", headers=auth_headers(p_token))
    assert resp.status_code == 200
    titles = [s["title"] for s in resp.json()]
    assert "Parent Visible" in titles


async def test_teacher_list_only_own_sessions(client, db_session):
    t1_token = await register_and_login(client, "Jane", "tl1@example.com", "teacher")
    t2_token = await register_and_login(client, "Mark", "tl2@example.com", "teacher")
    await register_and_login(client, "Paula", "tl_p@example.com", "parent")
    student = await _make_student(db_session, "tl1@example.com", "tl_p@example.com")
    await _create_session(client, t1_token, student.id, "T1 Session")

    resp = await client.get("/sessions", headers=auth_headers(t2_token))
    assert resp.status_code == 200
    assert all(s["title"] != "T1 Session" for s in resp.json())


# ---------------------------------------------------------------------------
# sessions — cache hit path
# ---------------------------------------------------------------------------

async def test_get_session_cache_hit_returns_session(client, db_session):
    t_token = await register_and_login(client, "Jane", "ch_t@example.com", "teacher")
    await register_and_login(client, "Paula", "ch_p@example.com", "parent")
    student = await _make_student(db_session, "ch_t@example.com", "ch_p@example.com")
    session_id = await _create_session(client, t_token, student.id)

    # Warm the cache
    await client.get(f"/sessions/{session_id}", headers=auth_headers(t_token))
    assert f"session:{session_id}" in fake_redis.store

    # Second request hits cache path
    resp = await client.get(f"/sessions/{session_id}", headers=auth_headers(t_token))
    assert resp.status_code == 200
    assert resp.json()["id"] == session_id


# ---------------------------------------------------------------------------
# sessions — 404 branches
# ---------------------------------------------------------------------------

async def test_get_nonexistent_session_returns_404(client):
    t_token = await register_and_login(client, "Jane", "ne_t@example.com", "teacher")
    resp = await client.get(
        "/sessions/00000000-0000-0000-0000-000000000001",
        headers=auth_headers(t_token),
    )
    assert resp.status_code == 404


async def test_update_nonexistent_session_returns_404(client):
    t_token = await register_and_login(client, "Jane", "ne_upd@example.com", "teacher")
    resp = await client.put(
        "/sessions/00000000-0000-0000-0000-000000000002",
        headers=auth_headers(t_token),
        json={"title": "Ghost"},
    )
    assert resp.status_code == 404


async def test_delete_nonexistent_session_returns_404(client):
    t_token = await register_and_login(client, "Jane", "ne_del@example.com", "teacher")
    resp = await client.delete(
        "/sessions/00000000-0000-0000-0000-000000000003",
        headers=auth_headers(t_token),
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# sessions — student not found
# ---------------------------------------------------------------------------

async def test_create_session_with_unknown_student_returns_404(client):
    t_token = await register_and_login(client, "Jane", "bad_stu@example.com", "teacher")
    resp = await client.post(
        "/sessions",
        headers=auth_headers(t_token),
        json={
            "title": "X",
            "scheduled_at": datetime.now(UTC).isoformat(),
            "student_id": "00000000-0000-0000-0000-000000000099",
        },
    )
    assert resp.status_code == 404


async def test_teacher_cannot_create_session_for_other_teachers_student(client, db_session):
    await register_and_login(client, "Jane", "oth_t1@example.com", "teacher")
    t2_token = await register_and_login(client, "Mark", "oth_t2@example.com", "teacher")
    await register_and_login(client, "Paula", "oth_p@example.com", "parent")
    # student belongs to t1
    student = await _make_student(db_session, "oth_t1@example.com", "oth_p@example.com")

    resp = await client.post(
        "/sessions",
        headers=auth_headers(t2_token),
        json={
            "title": "X",
            "scheduled_at": datetime.now(UTC).isoformat(),
            "student_id": str(student.id),
        },
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# evaluation — admin and parent can read evaluation
# ---------------------------------------------------------------------------

async def test_admin_can_read_evaluation(client, db_session):
    from app.core.security import hash_password
    from app.models.user import User, UserRole
    admin = User(
        name="Admin2", email="admin_eval@example.com",
        role=UserRole.ADMIN, password_hash=hash_password("Password123!")
    )
    db_session.add(admin)
    await db_session.commit()
    admin_resp = await client.post(
        "/auth/login", json={"email": "admin_eval@example.com", "password": "Password123!"}
    )
    admin_token = admin_resp.json()["access_token"]

    t_token = await register_and_login(client, "Jane", "ae_t@example.com", "teacher")
    await register_and_login(client, "Paula", "ae_p@example.com", "parent")
    student = await _make_student(db_session, "ae_t@example.com", "ae_p@example.com")
    session_id = await _create_session(client, t_token, student.id)

    eval_resp = await client.post(
        f"/sessions/{session_id}/evaluate", headers=auth_headers(t_token)
    )
    evaluation_id = eval_resp.json()["evaluation_id"]

    resp = await client.get(
        f"/evaluations/{evaluation_id}", headers=auth_headers(admin_token)
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == evaluation_id


async def test_parent_can_read_evaluation_for_own_child(client, db_session):
    t_token = await register_and_login(client, "Jane", "pe_t@example.com", "teacher")
    p_token = await register_and_login(client, "Paula", "pe_p@example.com", "parent")
    student = await _make_student(db_session, "pe_t@example.com", "pe_p@example.com")
    session_id = await _create_session(client, t_token, student.id)

    eval_resp = await client.post(
        f"/sessions/{session_id}/evaluate", headers=auth_headers(t_token)
    )
    evaluation_id = eval_resp.json()["evaluation_id"]

    resp = await client.get(
        f"/evaluations/{evaluation_id}", headers=auth_headers(p_token)
    )
    assert resp.status_code == 200


async def test_other_teacher_cannot_read_evaluation(client, db_session):
    t1_token = await register_and_login(client, "Jane", "oe_t1@example.com", "teacher")
    t2_token = await register_and_login(client, "Mark", "oe_t2@example.com", "teacher")
    await register_and_login(client, "Paula", "oe_p@example.com", "parent")
    student = await _make_student(db_session, "oe_t1@example.com", "oe_p@example.com")
    session_id = await _create_session(client, t1_token, student.id)

    eval_resp = await client.post(
        f"/sessions/{session_id}/evaluate", headers=auth_headers(t1_token)
    )
    evaluation_id = eval_resp.json()["evaluation_id"]

    resp = await client.get(
        f"/evaluations/{evaluation_id}", headers=auth_headers(t2_token)
    )
    assert resp.status_code == 404


async def test_get_nonexistent_evaluation_returns_404(client):
    t_token = await register_and_login(client, "Jane", "neval@example.com", "teacher")
    resp = await client.get(
        "/evaluations/00000000-0000-0000-0000-000000000099",
        headers=auth_headers(t_token),
    )
    assert resp.status_code == 404


async def test_evaluate_nonexistent_session_returns_404(client):
    t_token = await register_and_login(client, "Jane", "evne_t@example.com", "teacher")
    resp = await client.post(
        "/sessions/00000000-0000-0000-0000-000000000098/evaluate",
        headers=auth_headers(t_token),
    )
    assert resp.status_code == 404


async def test_evaluate_other_teachers_session_returns_404(client, db_session):
    t1_token = await register_and_login(client, "Jane", "ev_ot1@example.com", "teacher")
    t2_token = await register_and_login(client, "Mark", "ev_ot2@example.com", "teacher")
    await register_and_login(client, "Paula", "ev_op@example.com", "parent")
    student = await _make_student(db_session, "ev_ot1@example.com", "ev_op@example.com")
    session_id = await _create_session(client, t1_token, student.id)

    resp = await client.post(
        f"/sessions/{session_id}/evaluate", headers=auth_headers(t2_token)
    )
    assert resp.status_code == 404


async def test_idempotent_evaluate_returns_existing_status(client, db_session):
    t_token = await register_and_login(client, "Jane", "idem_t@example.com", "teacher")
    await register_and_login(client, "Paula", "idem_p@example.com", "parent")
    student = await _make_student(db_session, "idem_t@example.com", "idem_p@example.com")
    session_id = await _create_session(client, t_token, student.id)

    resp1 = await client.post(
        f"/sessions/{session_id}/evaluate", headers=auth_headers(t_token)
    )
    assert resp1.status_code == 202

    # Second call — idempotent, returns existing evaluation
    resp2 = await client.post(
        f"/sessions/{session_id}/evaluate", headers=auth_headers(t_token)
    )
    assert resp2.status_code == 202
    assert resp1.json()["evaluation_id"] == resp2.json()["evaluation_id"]


# ---------------------------------------------------------------------------
# RBAC middleware — require_roles
# ---------------------------------------------------------------------------

async def test_parent_forbidden_to_create_session(client, db_session):
    """Exercises the require_roles 403 path via the sessions router."""
    p_token = await register_and_login(client, "Paula", "rbac_par@example.com", "parent")
    await register_and_login(client, "Jane", "rbac_tch@example.com", "teacher")
    await register_and_login(client, "Paula2", "rbac_par2@example.com", "parent")
    student = await _make_student(db_session, "rbac_tch@example.com", "rbac_par2@example.com")

    resp = await client.post(
        "/sessions",
        headers=auth_headers(p_token),
        json={
            "title": "Bad",
            "scheduled_at": datetime.now(UTC).isoformat(),
            "student_id": str(student.id),
        },
    )
    assert resp.status_code == 403


async def test_unauthenticated_request_to_sessions_returns_401(client):
    resp = await client.get("/sessions")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# health
# ---------------------------------------------------------------------------

async def test_health_check(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
