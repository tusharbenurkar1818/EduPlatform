"""Shared FastAPI dependencies: DB session and current-user resolution."""
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.repositories.user_repo import UserRepository
from app.utils.exceptions import UnauthorizedError

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


async def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not token:
        raise UnauthorizedError(detail="Not authenticated")

    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise UnauthorizedError(detail="Invalid or expired token")

    user_repo = UserRepository(db)
    try:
        user = await user_repo.get_by_id(payload["sub"])
    except Exception:
        user = None

    if not user:
        raise UnauthorizedError(detail="User not found")

    return user
