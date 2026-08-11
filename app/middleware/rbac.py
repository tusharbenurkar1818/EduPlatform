"""RBAC dependencies: role-based access guards used by route handlers.

These are FastAPI dependencies (not raw ASGI middleware) so they can be
composed per-route while still centralizing the authorization rules.
"""
from collections.abc import Callable

from fastapi import Depends

from app.api.deps import get_current_user
from app.models.user import User, UserRole
from app.utils.exceptions import ForbiddenError


def require_roles(*allowed_roles: UserRole) -> Callable:
    """Dependency factory: raises 403 unless the current user has one of the
    allowed roles. Admins are NOT automatically included — pass UserRole.ADMIN
    explicitly if admins should be allowed too."""

    async def _dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise ForbiddenError(
                detail=f"Role '{user.role.value}' is not permitted to perform this action"
            )
        return user

    return _dependency
