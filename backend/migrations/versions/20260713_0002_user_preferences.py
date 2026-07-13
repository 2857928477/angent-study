"""Add per-user knowledge assistant preferences."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260713_0002"
down_revision: str | None = "20260712_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if "userpreference" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "userpreference",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("default_search_mode", sa.String(), nullable=False),
        sa.Column("answer_language", sa.String(), nullable=False),
        sa.Column("default_qa_scope", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index(op.f("ix_userpreference_user_id"), "userpreference", ["user_id"], unique=True)


def downgrade() -> None:
    if "userpreference" not in sa.inspect(op.get_bind()).get_table_names():
        return
    op.drop_index(op.f("ix_userpreference_user_id"), table_name="userpreference")
    op.drop_table("userpreference")
