"""Import all models here so Alembic/SQLAlchemy metadata discovers them."""
from app.models.evaluation import Evaluation, EvaluationStatus  # noqa: F401
from app.models.session import Session, SessionStatus  # noqa: F401
from app.models.student import Student  # noqa: F401
from app.models.user import User, UserRole  # noqa: F401
