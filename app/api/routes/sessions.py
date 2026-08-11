"""Session CRUD endpoints, protected by RBAC."""
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.evaluation import EvaluationQueuedResponse
from app.schemas.session import SessionCreate, SessionRead, SessionUpdate
from app.services.evaluation_service import EvaluationService
from app.services.session_service import SessionService

router = APIRouter(tags=["sessions"])


@router.post("/sessions", response_model=SessionRead, status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: SessionCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SessionRead:
    """Create a session. Teachers create for their own students; admins for anyone."""
    service = SessionService(db)
    session = await service.create_session(payload, user)
    return SessionRead.model_validate(session)


@router.get("/sessions", response_model=list[SessionRead])
async def list_sessions(
    db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> list[SessionRead]:
    """List sessions visible to the current user (scoped by role)."""
    service = SessionService(db)
    sessions = await service.list_sessions(user)
    return [SessionRead.model_validate(s) for s in sessions]


@router.get("/sessions/{session_id}", response_model=SessionRead)
async def get_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SessionRead:
    """Fetch a single session (cached for 60s)."""
    service = SessionService(db)
    session = await service.get_session(session_id, user)
    return SessionRead.model_validate(session)


@router.put("/sessions/{session_id}", response_model=SessionRead)
async def update_session(
    session_id: uuid.UUID,
    payload: SessionUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SessionRead:
    """Update a session. Only the owning teacher or an admin may update."""
    service = SessionService(db)
    session = await service.update_session(session_id, payload, user)
    return SessionRead.model_validate(session)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    """Delete a session. Only the owning teacher or an admin may delete."""
    service = SessionService(db)
    await service.delete_session(session_id, user)


@router.post(
    "/sessions/{session_id}/evaluate",
    response_model=EvaluationQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def evaluate_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> EvaluationQueuedResponse:
    """Queue a session for evaluation (processed asynchronously by the worker)."""
    service = EvaluationService(db)
    return await service.queue_evaluation(session_id, user)
