"""Pytest fixtures: isolated in-memory DB per test + fake Redis + test client."""
import asyncio
import uuid
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.db.base import Base
from app.db import redis as redis_module
from app.main import app
from app.models import *  # noqa: F401,F403


class FakeRedis:
    """Minimal in-memory stand-in for redis.asyncio.Redis used in tests."""

    def __init__(self):
        self.store: dict[str, str] = {}
        self.queues: dict[str, list[str]] = {}

    async def get(self, key: str):
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None):
        self.store[key] = value
        return True

    async def delete(self, key: str):
        self.store.pop(key, None)
        return 1

    async def lpush(self, key: str, value: str):
        self.queues.setdefault(key, []).insert(0, value)
        return 1

    async def brpop(self, key: str, timeout: int = 5):
        queue = self.queues.get(key, [])
        if queue:
            return key, queue.pop()
        return None

    async def aclose(self):
        pass


fake_redis = FakeRedis()


@pytest_asyncio.fixture
async def db_engine():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    session_factory = async_sessionmaker(bind=db_engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(db_session, monkeypatch) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db():
        yield db_session

    monkeypatch.setattr(redis_module, "get_redis_pool", lambda: fake_redis)
    # Also patch already-imported references in service modules.
    from app.services import evaluation_service, session_service

    monkeypatch.setattr(session_service, "get_redis_pool", lambda: fake_redis)
    monkeypatch.setattr(evaluation_service, "get_redis_pool", lambda: fake_redis)

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()
    fake_redis.store.clear()
    fake_redis.queues.clear()


async def register_and_login(client: AsyncClient, name: str, email: str, role: str) -> str:
    await client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": "Password123!", "role": role},
    )
    resp = await client.post("/auth/login", json={"email": email, "password": "Password123!"})
    return resp.json()["access_token"]


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
