"""Business logic for triggering and reading evaluations."""
import json
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.redis import get_redis_pool
from app.models.evaluation import Evaluation, EvaluationStatus
from app.models.user import User, UserRole
from app.repositories.evaluation_repo import EvaluationRepository
from app.repositories.session_repo import SessionRepository
from app.repositories.student_repo import StudentRepository
from app.schemas.evaluation import EvaluationQueuedResponse
from app.utils.exceptions import ForbiddenError, NotFoundError

settings = get_settings()
logger = get_logger(__name__)


class EvaluationService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.session_repo = SessionRepository(db)
        self.student_repo = StudentRepository(db)
        self.eval_repo = EvaluationRepository(db)
        self.redis = get_redis_pool()

    async def queue_evaluation(
        self, session_id: uuid.UUID, user: User
    ) -> EvaluationQueuedResponse:
        session = await self.session_repo.get_by_id(session_id)
        if not session:
            raise NotFoundError(detail="Session not found")

        if user.role == UserRole.PARENT:
            raise ForbiddenError(detail="Parents cannot trigger evaluations")
        if user.role == UserRole.TEACHER and session.teacher_id != user.id:
            raise NotFoundError(detail="Session not found")

        existing = await self.eval_repo.get_by_session_id(session_id)
        evaluation: Evaluation = existing or await self.eval_repo.create(session_id)

        # The endpoint is idempotent: do not enqueue the same evaluation more than once.
        # This prevents duplicate work when clients retry after a timeout.
        if existing is not None:
            if evaluation.status in {
                EvaluationStatus.QUEUED,
                EvaluationStatus.PROCESSING,
                EvaluationStatus.COMPLETED,
            }:
                return EvaluationQueuedResponse(
                    evaluation_id=evaluation.id, status=evaluation.status
                )

        job = json.dumps(
            {"evaluation_id": str(evaluation.id), "session_id": str(session_id)}
        )
        await self.redis.lpush(settings.evaluation_queue_name, job)
        logger.info("Queued evaluation %s for session %s", evaluation.id, session_id)

        return EvaluationQueuedResponse(
            evaluation_id=evaluation.id, status=evaluation.status
        )

    async def get_evaluation(self, evaluation_id: uuid.UUID, user: User) -> Evaluation:
        evaluation = await self.eval_repo.get_by_id(evaluation_id)
        if not evaluation:
            raise NotFoundError(detail="Evaluation not found")

        session = await self.session_repo.get_by_id(evaluation.session_id)
        if not session:
            raise NotFoundError(detail="Evaluation not found")

        if user.role == UserRole.ADMIN:
            return evaluation
        if user.role == UserRole.TEACHER and session.teacher_id == user.id:
            return evaluation
        if user.role == UserRole.PARENT:
            student = await self.student_repo.get_by_id(session.student_id)
            if student and student.parent_id == user.id:
                return evaluation

        raise NotFoundError(detail="Evaluation not found")
