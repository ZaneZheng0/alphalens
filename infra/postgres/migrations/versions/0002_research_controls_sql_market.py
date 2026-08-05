"""Add M18 QueryBundle lineage and read-only SQL market tables."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_research_sql_market"
down_revision: str | None = "0001_durable_tasks_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    json_type = postgresql.JSONB(astext_type=sa.Text())
    op.add_column(
        "research_tasks",
        sa.Column("query_bundle_payload", json_type, nullable=True),
    )
    op.add_column(
        "research_tasks",
        sa.Column(
            "operation",
            sa.String(length=32),
            nullable=False,
            server_default="CREATE",
        ),
    )
    op.add_column(
        "research_tasks",
        sa.Column("parent_task_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "research_tasks",
        sa.Column("root_task_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "research_tasks",
        sa.Column("retry_from_call_id", sa.String(length=120), nullable=True),
    )
    op.create_foreign_key(
        "fk_research_tasks_parent_task_id",
        "research_tasks",
        "research_tasks",
        ["parent_task_id"],
        ["task_id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_research_tasks_root_task_id",
        "research_tasks",
        "research_tasks",
        ["root_task_id"],
        ["task_id"],
        ondelete="RESTRICT",
    )
    op.execute("UPDATE research_tasks SET root_task_id = task_id")
    op.alter_column("research_tasks", "root_task_id", nullable=False)
    op.alter_column("research_tasks", "operation", server_default=None)
    op.create_check_constraint(
        "ck_research_tasks_operation",
        "research_tasks",
        "operation IN ('CREATE', 'RERUN', 'RETRY_FAILED_STEP')",
    )
    op.create_index(
        "ix_research_tasks_parent",
        "research_tasks",
        ["parent_task_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_research_tasks_root",
        "research_tasks",
        ["root_task_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "market_datasets",
        sa.Column("dataset_id", sa.String(length=120), nullable=False),
        sa.Column("dataset_version", sa.String(length=160), nullable=False),
        sa.Column("dataset_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("frozen_on", sa.Date(), nullable=False),
        sa.Column("provider_payload", json_type, nullable=False),
        sa.Column("boundaries_payload", json_type, nullable=False),
        sa.Column("limitations_payload", json_type, nullable=False),
        sa.Column(
            "seeded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("dataset_id"),
        sa.UniqueConstraint("dataset_version"),
        sa.UniqueConstraint("dataset_fingerprint"),
    )
    op.create_table(
        "market_instruments",
        sa.Column("symbol", sa.String(length=24), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("instrument_type", sa.String(length=40), nullable=False),
        sa.Column("company_code", sa.String(length=24), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("calendar_code", sa.String(length=24), nullable=False),
        sa.CheckConstraint(
            "instrument_type IN ('EQUITY', 'MARKET_BENCHMARK', 'INDUSTRY_BENCHMARK')"
        ),
        sa.PrimaryKeyConstraint("symbol"),
    )
    op.create_table(
        "market_sources",
        sa.Column("source_id", sa.String(length=160), nullable=False),
        sa.Column("symbol", sa.String(length=24), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("source_response_sha256", sa.String(length=64), nullable=False),
        sa.CheckConstraint("end_date >= start_date"),
        sa.ForeignKeyConstraint(
            ["symbol"],
            ["market_instruments.symbol"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("source_id"),
    )
    op.create_table(
        "market_sessions",
        sa.Column("calendar_code", sa.String(length=24), nullable=False),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("is_trading_day", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("calendar_code", "session_date"),
    )
    op.create_table(
        "market_daily_prices",
        sa.Column("dataset_id", sa.String(length=120), nullable=False),
        sa.Column("symbol", sa.String(length=24), nullable=False),
        sa.Column("calendar_code", sa.String(length=24), nullable=False),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("adjusted_close", sa.Numeric(precision=20, scale=6), nullable=False),
        sa.Column("source_id", sa.String(length=160), nullable=False),
        sa.CheckConstraint("adjusted_close > 0"),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["market_datasets.dataset_id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["symbol"],
            ["market_instruments.symbol"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["calendar_code", "session_date"],
            ["market_sessions.calendar_code", "market_sessions.session_date"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["market_sources.source_id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("dataset_id", "symbol", "session_date"),
    )
    op.create_index(
        "ix_market_daily_prices_lookup",
        "market_daily_prices",
        ["symbol", "session_date", "dataset_id"],
        unique=False,
    )
    op.create_table(
        "market_event_documents",
        sa.Column("document_id", sa.String(length=160), nullable=False),
        sa.Column("event_id", sa.String(length=160), nullable=False),
        sa.Column("company_code", sa.String(length=24), nullable=False),
        sa.Column("published_date", sa.Date(), nullable=False),
        sa.Column("default_benchmark", sa.String(length=24), nullable=False),
        sa.Column("industry_benchmark", sa.String(length=24), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_code"],
            ["market_instruments.symbol"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["default_benchmark"],
            ["market_instruments.symbol"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["industry_benchmark"],
            ["market_instruments.symbol"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("document_id"),
        sa.UniqueConstraint("event_id"),
    )
    op.create_table(
        "market_query_audits",
        sa.Column("audit_id", sa.String(length=64), nullable=False),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("call_id", sa.String(length=120), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("query_template_id", sa.String(length=160), nullable=False),
        sa.Column("parameter_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("reader_role", sa.String(length=120), nullable=False),
        sa.Column("transaction_read_only", sa.Boolean(), nullable=False),
        sa.Column("statement_timeout_milliseconds", sa.Integer(), nullable=False),
        sa.Column("row_limit", sa.Integer(), nullable=False),
        sa.Column("rows_returned", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_milliseconds", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("error_code", sa.String(length=160), nullable=True),
        sa.CheckConstraint("retry_count >= 0"),
        sa.CheckConstraint("rows_returned >= 0"),
        sa.CheckConstraint("duration_milliseconds >= 0"),
        sa.CheckConstraint("status IN ('COMPLETED', 'FAILED')"),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["research_tasks.task_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("audit_id"),
    )
    op.create_index(
        "ix_market_query_audits_task_call",
        "market_query_audits",
        ["task_id", "call_id", "started_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_market_query_audits_task_call", table_name="market_query_audits")
    op.drop_table("market_query_audits")
    op.drop_table("market_event_documents")
    op.drop_index("ix_market_daily_prices_lookup", table_name="market_daily_prices")
    op.drop_table("market_daily_prices")
    op.drop_table("market_sessions")
    op.drop_table("market_sources")
    op.drop_table("market_instruments")
    op.drop_table("market_datasets")
    op.drop_index("ix_research_tasks_root", table_name="research_tasks")
    op.drop_index("ix_research_tasks_parent", table_name="research_tasks")
    op.drop_constraint("ck_research_tasks_operation", "research_tasks", type_="check")
    op.drop_constraint(
        "fk_research_tasks_root_task_id",
        "research_tasks",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_research_tasks_parent_task_id",
        "research_tasks",
        type_="foreignkey",
    )
    op.drop_column("research_tasks", "retry_from_call_id")
    op.drop_column("research_tasks", "root_task_id")
    op.drop_column("research_tasks", "parent_task_id")
    op.drop_column("research_tasks", "operation")
    op.drop_column("research_tasks", "query_bundle_payload")
