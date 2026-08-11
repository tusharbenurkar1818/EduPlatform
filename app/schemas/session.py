"""Pydantic schemas for Session resources."""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.session import SessionStatus


class SessionBase(BaseModel):
    title: str = Field(..., examples=["Algebra Fundamentals - Week 3"])
    description: str | None = Field(None, examples=["Covering linear equations."])
    scheduled_at: datetime = Field(..., examples=["2026-08-15T10:00:00Z"])


class SessionCreate(SessionBase):
    student_id: uuid.UUID = Field(..., examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"])


class SessionUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    scheduled_at: datetime | None = None
    status: SessionStatus | None = None


class SessionRead(SessionBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    teacher_id: uuid.UUID
    student_id: uuid.UUID
    status: SessionStatus
    created_at: datetime
    updated_at: datetime
