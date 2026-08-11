"""Pydantic schemas for User resources."""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.user import UserRole


class UserBase(BaseModel):
    name: str = Field(..., examples=["Jane Teacher"])
    email: EmailStr = Field(..., examples=["jane.teacher@example.com"])
    role: UserRole = Field(..., examples=[UserRole.TEACHER])


class UserCreate(UserBase):
    password: str = Field(..., min_length=8, examples=["StrongPass123!"])


class UserRead(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
