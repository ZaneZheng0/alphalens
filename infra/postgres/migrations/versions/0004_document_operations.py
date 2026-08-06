"""Add the bounded M23 document-operation and failure-history ledger."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_document_operations"
down_revision: str | None = "0003_eval_bad_case_notes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "document_operations",
        sa.Column("operation_id", sa.String(length=35), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("document_id", sa.String(length=160), nullable=False),
        sa.Column("action", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("stage", sa.String(length=16), nullable=False),
        sa.Column("execution_mode", sa.String(length=24), nullable=False),
        sa.Column("trace_id", sa.String(length=160), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_code", sa.String(length=160), nullable=True),
        sa.Column("public_detail", sa.Text(), nullable=False),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "action IN ('VERIFY_PIPELINE', 'REPARSE', 'RECHUNK', "
            "'REEMBED', 'REINDEX', 'DELETE')",
            name="ck_document_operations_action",
        ),
        sa.CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED', 'BLOCKED')",
            name="ck_document_operations_status",
        ),
        sa.CheckConstraint(
            "stage IN ('uploaded', 'parsing', 'cleaning', 'chunking', "
            "'embedding', 'indexed', 'failed')",
            name="ck_document_operations_stage",
        ),
        sa.CheckConstraint(
            "execution_mode IN ('api_verify', 'explicit_cli')",
            name="ck_document_operations_execution_mode",
        ),
        sa.CheckConstraint(
            "char_length(public_detail) BETWEEN 1 AND 2000",
            name="ck_document_operations_public_detail_length",
        ),
        sa.CheckConstraint(
            "row_version >= 1",
            name="ck_document_operations_row_version",
        ),
        sa.PrimaryKeyConstraint("operation_id"),
        sa.UniqueConstraint(
            "idempotency_key",
            name="uq_document_operations_idempotency_key",
        ),
    )
    op.create_index(
        "ix_document_operations_document_requested",
        "document_operations",
        ["document_id", "requested_at"],
        unique=False,
    )
    op.create_index(
        "ix_document_operations_status_requested",
        "document_operations",
        ["status", "requested_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_document_operations_status_requested",
        table_name="document_operations",
    )
    op.drop_index(
        "ix_document_operations_document_requested",
        table_name="document_operations",
    )
    op.drop_table("document_operations")
