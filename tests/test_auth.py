"""Tests for registration, login, and /me."""
import pytest

from tests.conftest import auth_headers, register_and_login

pytestmark = pytest.mark.asyncio


async def test_register_creates_user(client):
    resp = await client.post(
        "/auth/register",
        json={
            "name": "Jane Teacher",
            "email": "jane@example.com",
            "password": "Password123!",
            "role": "teacher",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "jane@example.com"
    assert "password" not in body


async def test_register_duplicate_email_conflicts(client):
    payload = {
        "name": "Jane Teacher",
        "email": "dup@example.com",
        "password": "Password123!",
        "role": "teacher",
    }
    await client.post("/auth/register", json=payload)
    resp = await client.post("/auth/register", json=payload)
    assert resp.status_code == 409


async def test_login_success_returns_token(client):
    await client.post(
        "/auth/register",
        json={
            "name": "Jane Teacher",
            "email": "login@example.com",
            "password": "Password123!",
            "role": "teacher",
        },
    )
    resp = await client.post(
        "/auth/login", json={"email": "login@example.com", "password": "Password123!"}
    )
    assert resp.status_code == 200
    assert "access_token" in resp.json()


async def test_login_wrong_password_returns_401(client):
    await client.post(
        "/auth/register",
        json={
            "name": "Jane Teacher",
            "email": "wrongpw@example.com",
            "password": "Password123!",
            "role": "teacher",
        },
    )
    resp = await client.post(
        "/auth/login", json={"email": "wrongpw@example.com", "password": "WrongPass!"}
    )
    assert resp.status_code == 401


async def test_me_requires_auth(client):
    resp = await client.get("/me")
    assert resp.status_code == 401


async def test_me_returns_current_user(client):
    token = await register_and_login(client, "Jane Teacher", "me@example.com", "teacher")
    resp = await client.get("/me", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.json()["email"] == "me@example.com"


async def test_public_registration_cannot_create_admin(client):
    resp = await client.post(
        "/auth/register",
        json={
            "name": "Attacker",
            "email": "attacker@example.com",
            "password": "Password123!",
            "role": "admin",
        },
    )
    assert resp.status_code == 409
