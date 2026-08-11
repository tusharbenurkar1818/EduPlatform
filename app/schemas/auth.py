"""Pydantic schemas for authentication endpoints."""
from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr = Field(..., examples=["jane.teacher@example.com"])
    password: str = Field(..., examples=["StrongPass123!"])


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
