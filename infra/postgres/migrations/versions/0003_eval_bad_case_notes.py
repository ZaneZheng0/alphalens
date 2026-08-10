"""Add bounded M22 human notes for immutable Eval Bad Cases."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_eval_bad_case_notes"
down_revision: str | None = "0002_research_sql_market"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "eval_bad_case_notes",
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("case_id", sa.String(length=160), nullable=False),
        sa.Column("resolution_status", sa.String(length=24), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "resolution_status IN ('OPEN', 'REVIEWED', 'RESOLVED', 'WONT_FIX')",
            name="ck_eval_bad_case_notes_resolution_status",
        ),
        sa.CheckConstraint(
            "char_length(note) BETWEEN 1 AND 2000",
            name="ck_eval_bad_case_notes_note_length",
        ),
        sa.CheckConstraint(
            "row_version >= 1",
            name="ck_eval_bad_case_notes_row_version",
        ),
        sa.PrimaryKeyConstraint("run_id", "case_id"),
    )
    op.create_index(
        "ix_eval_bad_case_notes_status_updated",
        "eval_bad_case_notes",
        ["resolution_status", "updated_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_eval_bad_case_notes_status_updated",
        table_name="eval_bad_case_notes",
    )
    op.drop_table("eval_bad_case_notes")
