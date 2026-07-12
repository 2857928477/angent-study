"""Create the baseline learning-assistant schema."""

from collections.abc import Sequence

from alembic import op
from sqlmodel import SQLModel

from backend.app import models  # noqa: F401
from backend.app.services.auth import SessionToken  # noqa: F401

revision: str = "20260712_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    SQLModel.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    SQLModel.metadata.drop_all(bind=op.get_bind())
