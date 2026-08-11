"""Pydantic schemas for Evaluation resources."""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.evaluation import EvaluationStatus


class EvaluationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    status: EvaluationStatus
    result: str | None
    queued_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class EvaluationQueuedResponse(BaseModel):
    evaluation_id: uuid.UUID
    status: EvaluationStatus
    message: str = "Evaluation has been queued for processing."
