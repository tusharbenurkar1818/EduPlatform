"""Business logic for Session CRUD, enforcing RBAC and cache invalidation."""
import json
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.redis import get_redis_pool
from app.models.session import Session
from app.models.student import Student
from app.models.user import User, UserRole
from app.repositories.session_repo import SessionRepository
from app.repositories.student_repo import StudentRepository
from app.schemas.session import SessionCreate, SessionUpdate
from app.utils.exceptions import ForbiddenError, NotFoundError

settings = get_settings()


def _cache_key(session_id: uuid.UUID) -> str:
    return f"session:{session_id}"


class SessionService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = SessionRepository(db)
        self.student_repo = StudentRepository(db)
        self.redis = get_redis_pool()

    async def _assert_can_view(self, session: Session, user: User) -> None:
        if user.role == UserRole.ADMIN:
            return
        if user.role == UserRole.TEACHER and session.teacher_id == user.id:
            return
        if user.role == UserRole.PARENT:
            student = await self.student_repo.get_by_id(session.student_id)
            if student and student.parent_id == user.id:
                return
        # Deliberately 404 (not 403) so a parent/teacher can't probe existence
        # of sessions they have no relationship to.
        raise NotFoundError(detail="Session not found")

    async def create_session(self, payload: SessionCreate, user: User) -> Session:
        if user.role != UserRole.TEACHER and user.role != UserRole.ADMIN:
            raise ForbiddenError(detail="Only teachers can create sessions")

        student = await self.student_repo.get_by_id(payload.student_id)
        if not student:
            raise NotFoundError(detail="Student not found")

        if user.role == UserRole.TEACHER and student.teacher_id != user.id:
            raise ForbiddenError(detail="You can only create sessions for your own students")

        session = Session(
            teacher_id=student.teacher_id if user.role == UserRole.ADMIN else user.id,
            student_id=payload.student_id,
            title=payload.title,
            description=payload.description,
            scheduled_at=payload.scheduled_at,
        )
        return await self.repo.create(session)

    async def list_sessions(self, user: User) -> list[Session]:
        if user.role == UserRole.ADMIN:
            return await self.repo.list_all()
        if user.role == UserRole.TEACHER:
            return await self.repo.list_for_teacher(user.id)
        return await self.repo.list_for_parent(user.id)

    async def get_session(self, session_id: uuid.UUID, user: User) -> Session:
        cache_key = _cache_key(session_id)
        cached = await self.redis.get(cache_key)
        if cached:
            data = json.loads(cached)
            session = await self.repo.get_by_id(session_id)
            if not session:
                raise NotFoundError(detail="Session not found")
            await self._assert_can_view(session, user)
            return session

        session = await self.repo.get_by_id(session_id)
        if not session:
            raise NotFoundError(detail="Session not found")
        await self._assert_can_view(session, user)

        await self.redis.set(
            cache_key,
            json.dumps({"id": str(session.id)}),
            ex=settings.session_cache_ttl_seconds,
        )
        return session

    async def update_session(
        self, session_id: uuid.UUID, payload: SessionUpdate, user: User
    ) -> Session:
        session = await self.repo.get_by_id(session_id)
        if not session:
            raise NotFoundError(detail="Session not found")

        if user.role == UserRole.PARENT:
            raise ForbiddenError(detail="Parents cannot update sessions")
        if user.role == UserRole.TEACHER and session.teacher_id != user.id:
            raise NotFoundError(detail="Session not found")

        updated = await self.repo.update(session, **payload.model_dump(exclude_unset=True))
        await self.redis.delete(_cache_key(session_id))
        return updated

    async def delete_session(self, session_id: uuid.UUID, user: User) -> None:
        session = await self.repo.get_by_id(session_id)
        if not session:
            raise NotFoundError(detail="Session not found")

        if user.role == UserRole.PARENT:
            raise ForbiddenError(detail="Parents cannot delete sessions")
        if user.role == UserRole.TEACHER and session.teacher_id != user.id:
            raise NotFoundError(detail="Session not found")

        await self.repo.delete(session)
        await self.redis.delete(_cache_key(session_id))
