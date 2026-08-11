"""Business logic for registration and login."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User, UserRole
from app.repositories.user_repo import UserRepository
from app.schemas.auth import TokenResponse
from app.schemas.user import UserCreate
from app.utils.exceptions import ConflictError, UnauthorizedError


class AuthService:
    def __init__(self, db: AsyncSession):
        self.repo = UserRepository(db)

    async def register(self, payload: UserCreate) -> User:
        # Public registration must never be able to mint an administrator account.
        if payload.role == UserRole.ADMIN:
            raise ConflictError(detail="Administrator accounts cannot be self-registered")

        email = str(payload.email).strip().lower()
        existing = await self.repo.get_by_email(email)
        if existing:
            raise ConflictError(detail="A user with this email already exists")

        user = User(
            name=payload.name,
            email=email,
            role=payload.role,
            password_hash=hash_password(payload.password),
        )
        return await self.repo.create(user)

    async def login(self, email: str, password: str) -> TokenResponse:
        user = await self.repo.get_by_email(email.strip().lower())
        if not user or not verify_password(password, user.password_hash):
            raise UnauthorizedError(detail="Invalid email or password")

        token = create_access_token(
            subject=str(user.id), extra_claims={"role": user.role.value}
        )
        return TokenResponse(access_token=token)
