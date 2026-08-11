"""Tests for Redis-based session caching and invalidation."""
from datetime import datetime, timezone

import pytest

from app.models.student import Student
from app.repositories.user_repo import UserRepository
from tests.conftest import auth_headers, fake_redis, register_and_login

pytestmark = pytest.mark.asyncio


async def _make_student(db_session, teacher_email, parent_email):
    repo = UserRepository(db_session)
    teacher = await repo.get_by_email(teacher_email)
    parent = await repo.get_by_email(parent_email)
    student = Student(name="Sam Student", teacher_id=teacher.id, parent_id=parent.id)
    db_session.add(student)
    await db_session.commit()
    await db_session.refresh(student)
    return student


async def test_get_session_populates_cache(client, db_session):
    t_token = await register_and_login(client, "Jane", "cache_t1@example.com", "teacher")
    await register_and_login(client, "Paula", "cache_p1@example.com", "parent")
    student = await _make_student(db_session, "cache_t1@example.com", "cache_p1@example.com")

    create_resp = await client.post(
        "/sessions",
        headers=auth_headers(t_token),
        json={
            "title": "Algebra",
            "scheduled_at": datetime.now(timezone.utc).isoformat(),
            "student_id": str(student.id),
        },
    )
    session_id = create_resp.json()["id"]

    assert f"session:{session_id}" not in fake_redis.store
    await client.get(f"/sessions/{session_id}", headers=auth_headers(t_token))
    assert f"session:{session_id}" in fake_redis.store


async def test_update_invalidates_cache(client, db_session):
    t_token = await register_and_login(client, "Jane", "cache_t2@example.com", "teacher")
    await register_and_login(client, "Paula", "cache_p2@example.com", "parent")
    student = await _make_student(db_session, "cache_t2@example.com", "cache_p2@example.com")

    create_resp = await client.post(
        "/sessions",
        headers=auth_headers(t_token),
        json={
            "title": "Algebra",
            "scheduled_at": datetime.now(timezone.utc).isoformat(),
            "student_id": str(student.id),
        },
    )
    session_id = create_resp.json()["id"]

    await client.get(f"/sessions/{session_id}", headers=auth_headers(t_token))
    assert f"session:{session_id}" in fake_redis.store

    await client.put(
        f"/sessions/{session_id}", headers=auth_headers(t_token), json={"title": "Updated"}
    )
    assert f"session:{session_id}" not in fake_redis.store
