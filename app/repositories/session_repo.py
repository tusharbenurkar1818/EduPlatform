"""Data-access layer for Session entities."""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.session import Session


class SessionRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(self, session_id: uuid.UUID) -> Session | None:
        result = await self.db.execute(select(Session).where(Session.id == session_id))
        return result.scalar_one_or_none()

    async def list_all(self) -> list[Session]:
        result = await self.db.execute(select(Session).order_by(Session.scheduled_at.desc()))
        return list(result.scalars().all())

    async def list_for_teacher(self, teacher_id: uuid.UUID) -> list[Session]:
        result = await self.db.execute(
            select(Session)
            .where(Session.teacher_id == teacher_id)
            .order_by(Session.scheduled_at.desc())
        )
        return list(result.scalars().all())

    async def list_for_parent(self, parent_id: uuid.UUID) -> list[Session]:
        from app.models.student import Student

        result = await self.db.execute(
            select(Session)
            .join(Student, Session.student_id == Student.id)
            .where(Student.parent_id == parent_id)
            .order_by(Session.scheduled_at.desc())
        )
        return list(result.scalars().all())

    async def create(self, session: Session) -> Session:
        self.db.add(session)
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def update(self, session: Session, **fields) -> Session:
        for key, value in fields.items():
            setattr(session, key, value)
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def delete(self, session: Session) -> None:
        await self.db.delete(session)
        await self.db.commit()
