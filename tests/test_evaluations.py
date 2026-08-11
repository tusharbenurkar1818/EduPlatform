"""Tests for the evaluation queue endpoint and evaluation retrieval."""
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


async def test_evaluate_session_queues_job(client, db_session):
    t_token = await register_and_login(client, "Jane", "eval_t1@example.com", "teacher")
    await register_and_login(client, "Paula", "eval_p1@example.com", "parent")
    student = await _make_student(db_session, "eval_t1@example.com", "eval_p1@example.com")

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

    eval_resp = await client.post(
        f"/sessions/{session_id}/evaluate", headers=auth_headers(t_token)
    )
    assert eval_resp.status_code == 202
    body = eval_resp.json()
    assert body["status"] == "QUEUED"
    assert "evaluation_queue" in fake_redis.queues
    assert len(fake_redis.queues["evaluation_queue"]) == 1


async def test_parent_cannot_trigger_evaluation(client, db_session):
    t_token = await register_and_login(client, "Jane", "eval_t2@example.com", "teacher")
    parent_token = await register_and_login(client, "Paula", "eval_p2@example.com", "parent")
    student = await _make_student(db_session, "eval_t2@example.com", "eval_p2@example.com")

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

    resp = await client.post(
        f"/sessions/{session_id}/evaluate", headers=auth_headers(parent_token)
    )
    assert resp.status_code == 403


async def test_get_evaluation_by_id(client, db_session):
    t_token = await register_and_login(client, "Jane", "eval_t3@example.com", "teacher")
    await register_and_login(client, "Paula", "eval_p3@example.com", "parent")
    student = await _make_student(db_session, "eval_t3@example.com", "eval_p3@example.com")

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

    eval_resp = await client.post(
        f"/sessions/{session_id}/evaluate", headers=auth_headers(t_token)
    )
    evaluation_id = eval_resp.json()["evaluation_id"]

    get_resp = await client.get(f"/evaluations/{evaluation_id}", headers=auth_headers(t_token))
    assert get_resp.status_code == 200
    assert get_resp.json()["status"] == "QUEUED"
