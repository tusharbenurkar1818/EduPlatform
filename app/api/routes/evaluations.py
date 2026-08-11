"""Evaluation read endpoints."""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.evaluation import EvaluationRead
from app.services.evaluation_service import EvaluationService

router = APIRouter(tags=["evaluations"])


@router.get("/evaluations/{evaluation_id}", response_model=EvaluationRead)
async def get_evaluation(
    evaluation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> EvaluationRead:
    """Fetch the status/result of an evaluation."""
    service = EvaluationService(db)
    evaluation = await service.get_evaluation(evaluation_id, user)
    return EvaluationRead.model_validate(evaluation)
