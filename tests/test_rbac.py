"""Tests enforcing RBAC rules across roles."""
from datetime import datetime, timedelta, timezone

import pytest

from app.models.student import Student
from app.repositories.user_repo import UserRepository
from tests.conftest import auth_headers, register_and_login

pytestmark = pytest.mark.asyncio


async def _make_student(db_session, teacher_email, parent_email, name="Sam Student"):
    repo = UserRepository(db_session)
    teacher = await repo.get_by_email(teacher_email)
    parent = await repo.get_by_email(parent_email)
    student = Student(name=name, teacher_id=teacher.id, parent_id=parent.id)
    db_session.add(student)
    await db_session.commit()
    await db_session.refresh(student)
    return student


async def test_teacher_cannot_access_other_teachers_session(client, db_session):
    t1_token = await register_and_login(client, "Jane", "rbac_t1@example.com", "teacher")
    t2_token = await register_and_login(client, "Mark", "rbac_t2@example.com", "teacher")
    await register_and_login(client, "Paula", "rbac_p1@example.com", "parent")
    student = await _make_student(db_session, "rbac_t1@example.com", "rbac_p1@example.com")

    create_resp = await client.post(
        "/sessions",
        headers=auth_headers(t1_token),
        json={
            "title": "Algebra",
            "scheduled_at": datetime.now(timezone.utc).isoformat(),
            "student_id": str(student.id),
        },
    )
    session_id = create_resp.json()["id"]

    resp = await client.get(f"/sessions/{session_id}", headers=auth_headers(t2_token))
    assert resp.status_code == 404

    update_resp = await client.put(
        f"/sessions/{session_id}", headers=auth_headers(t2_token), json={"title": "Hacked"}
    )
    assert update_resp.status_code == 404

    delete_resp = await client.delete(f"/sessions/{session_id}", headers=auth_headers(t2_token))
    assert delete_resp.status_code == 404


async def test_parent_can_read_own_childs_session_but_not_create(client, db_session):
    t_token = await register_and_login(client, "Jane", "rbac_t3@example.com", "teacher")
    parent_token = await register_and_login(client, "Paula", "rbac_p2@example.com", "parent")
    student = await _make_student(db_session, "rbac_t3@example.com", "rbac_p2@example.com")

    create_resp = await client.post(
        "/sessions",
        headers=auth_headers(t_token),
        json={
            "title": "Reading",
            "scheduled_at": datetime.now(timezone.utc).isoformat(),
            "student_id": str(student.id),
        },
    )
    session_id = create_resp.json()["id"]

    read_resp = await client.get(f"/sessions/{session_id}", headers=auth_headers(parent_token))
    assert read_resp.status_code == 200

    create_attempt = await client.post(
        "/sessions",
        headers=auth_headers(parent_token),
        json={
            "title": "Should fail",
            "scheduled_at": datetime.now(timezone.utc).isoformat(),
            "student_id": str(student.id),
        },
    )
    assert create_attempt.status_code == 403

    update_attempt = await client.put(
        f"/sessions/{session_id}",
        headers=auth_headers(parent_token),
        json={"title": "Should fail"},
    )
    assert update_attempt.status_code == 403


async def test_parent_cannot_view_other_parents_child_session(client, db_session):
    t_token = await register_and_login(client, "Jane", "rbac_t4@example.com", "teacher")
    await register_and_login(client, "Paula", "rbac_p3@example.com", "parent")
    other_parent_token = await register_and_login(
        client, "Peter", "rbac_p4@example.com", "parent"
    )
    student = await _make_student(db_session, "rbac_t4@example.com", "rbac_p3@example.com")

    create_resp = await client.post(
        "/sessions",
        headers=auth_headers(t_token),
        json={
            "title": "History",
            "scheduled_at": datetime.now(timezone.utc).isoformat(),
            "student_id": str(student.id),
        },
    )
    session_id = create_resp.json()["id"]

    resp = await client.get(
        f"/sessions/{session_id}", headers=auth_headers(other_parent_token)
    )
    assert resp.status_code == 404


async def test_invalid_token_returns_401(client):
    resp = await client.get("/sessions", headers=auth_headers("not-a-real-token"))
    assert resp.status_code == 401
