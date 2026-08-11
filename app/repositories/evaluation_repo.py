"""Data-access layer for Evaluation entities."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evaluation import Evaluation, EvaluationStatus


class EvaluationRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(self, evaluation_id: uuid.UUID) -> Evaluation | None:
        result = await self.db.execute(
            select(Evaluation).where(Evaluation.id == evaluation_id)
        )
        return result.scalar_one_or_none()

    async def get_by_session_id(self, session_id: uuid.UUID) -> Evaluation | None:
        result = await self.db.execute(
            select(Evaluation).where(Evaluation.session_id == session_id)
        )
        return result.scalar_one_or_none()

    async def create(self, session_id: uuid.UUID) -> Evaluation:
        evaluation = Evaluation(session_id=session_id, status=EvaluationStatus.QUEUED)
        self.db.add(evaluation)
        await self.db.commit()
        await self.db.refresh(evaluation)
        return evaluation

    async def mark_processing(self, evaluation: Evaluation) -> Evaluation:
        evaluation.status = EvaluationStatus.PROCESSING
        evaluation.started_at = datetime.now(timezone.utc)
        await self.db.commit()
        await self.db.refresh(evaluation)
        return evaluation

    async def mark_completed(self, evaluation: Evaluation, result: str) -> Evaluation:
        evaluation.status = EvaluationStatus.COMPLETED
        evaluation.result = result
        evaluation.completed_at = datetime.now(timezone.utc)
        await self.db.commit()
        await self.db.refresh(evaluation)
        return evaluation
