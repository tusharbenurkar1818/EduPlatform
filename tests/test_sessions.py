"""Tests for Session CRUD and role-scoped listing."""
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


async def test_teacher_can_create_and_read_own_session(client, db_session):
    t_token = await register_and_login(client, "Jane", "t1@example.com", "teacher")
    await register_and_login(client, "Paula", "p1@example.com", "parent")
    student = await _make_student(db_session, "t1@example.com", "p1@example.com")

    resp = await client.post(
        "/sessions",
        headers=auth_headers(t_token),
        json={
            "title": "Algebra",
            "description": "Linear equations",
            "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "student_id": str(student.id),
        },
    )
    assert resp.status_code == 201
    session_id = resp.json()["id"]

    get_resp = await client.get(f"/sessions/{session_id}", headers=auth_headers(t_token))
    assert get_resp.status_code == 200
    assert get_resp.json()["title"] == "Algebra"


async def test_session_create_requires_auth(client):
    resp = await client.post(
        "/sessions",
        json={
            "title": "X",
            "scheduled_at": datetime.now(timezone.utc).isoformat(),
            "student_id": "00000000-0000-0000-0000-000000000000",
        },
    )
    assert resp.status_code == 401


async def test_update_and_delete_session(client, db_session):
    t_token = await register_and_login(client, "Jane", "t2@example.com", "teacher")
    await register_and_login(client, "Paula", "p2@example.com", "parent")
    student = await _make_student(db_session, "t2@example.com", "p2@example.com")

    create_resp = await client.post(
        "/sessions",
        headers=auth_headers(t_token),
        json={
            "title": "Chemistry",
            "scheduled_at": datetime.now(timezone.utc).isoformat(),
            "student_id": str(student.id),
        },
    )
    session_id = create_resp.json()["id"]

    update_resp = await client.put(
        f"/sessions/{session_id}",
        headers=auth_headers(t_token),
        json={"title": "Chemistry 101"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["title"] == "Chemistry 101"

    delete_resp = await client.delete(f"/sessions/{session_id}", headers=auth_headers(t_token))
    assert delete_resp.status_code == 204

    get_resp = await client.get(f"/sessions/{session_id}", headers=auth_headers(t_token))
    assert get_resp.status_code == 404


async def test_update_can_clear_description(client, db_session):
    t_token = await register_and_login(client, "Jane", "clear_desc@example.com", "teacher")
    await register_and_login(client, "Paula", "clear_desc_parent@example.com", "parent")
    student = await _make_student(
        db_session, "clear_desc@example.com", "clear_desc_parent@example.com"
    )

    create_resp = await client.post(
        "/sessions",
        headers=auth_headers(t_token),
        json={
            "title": "Chemistry",
            "description": "Remove me",
            "scheduled_at": datetime.now(timezone.utc).isoformat(),
            "student_id": str(student.id),
        },
    )
    session_id = create_resp.json()["id"]

    update_resp = await client.put(
        f"/sessions/{session_id}", headers=auth_headers(t_token), json={"description": None}
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["description"] is None
