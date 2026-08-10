"""Privilege-separated allowlisted SQL market query and audit repository."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from time import perf_counter
from typing import Literal, cast
from uuid import uuid4

from alphalens_core.agent import (
    MarketDataObservation,
    MarketSqlPolicy,
    QueryMarketDataToolInput,
    QueryMarketDataToolOutput,
)
from alphalens_core.market import MarketSqlSeed
from pydantic import JsonValue
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Text,
    desc,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from alphalens_api.agent.persistence import Base

_JSON = JSON().with_variant(JSONB(none_as_null=True), "postgresql")

_ALIGNED_WINDOW_SQL = """
WITH event_scope AS (
    SELECT document_id, company_code, published_date,
           default_benchmark, industry_benchmark
    FROM market_event_documents
    WHERE document_id = :document_id
      AND company_code = :symbol
      AND published_date = :published_date
      AND (
        default_benchmark = :benchmark
        OR industry_benchmark = :benchmark
      )
),
symbol_window AS (
    SELECT
        symbol_price.session_date AS session_date,
        symbol_price.adjusted_close AS adjusted_close
    FROM event_scope
    JOIN market_datasets AS dataset
      ON dataset.dataset_id = :dataset_id
    JOIN market_daily_prices AS symbol_price
      ON symbol_price.dataset_id = dataset.dataset_id
     AND symbol_price.symbol = :symbol
    JOIN market_sessions AS session
      ON session.calendar_code = symbol_price.calendar_code
     AND session.session_date = symbol_price.session_date
     AND session.is_trading_day = TRUE
    WHERE symbol_price.session_date BETWEEN :start_date AND :end_date
),
benchmark_window AS (
    SELECT
        benchmark_price.session_date AS session_date,
        benchmark_price.adjusted_close AS adjusted_close
    FROM event_scope
    JOIN market_datasets AS dataset
      ON dataset.dataset_id = :dataset_id
    JOIN market_daily_prices AS benchmark_price
      ON benchmark_price.dataset_id = dataset.dataset_id
     AND benchmark_price.symbol = :benchmark
    JOIN market_sessions AS session
      ON session.calendar_code = benchmark_price.calendar_code
     AND session.session_date = benchmark_price.session_date
     AND session.is_trading_day = TRUE
    WHERE benchmark_price.session_date BETWEEN :start_date AND :end_date
),
aligned AS (
    SELECT
        symbol_window.session_date AS session_date,
        symbol_window.adjusted_close AS symbol_adjusted_close,
        benchmark_window.adjusted_close AS benchmark_adjusted_close
    FROM symbol_window
    JOIN benchmark_window
      ON benchmark_window.session_date = symbol_window.session_date
),
counts AS (
    SELECT
        dataset.dataset_version AS dataset_version,
        dataset.dataset_fingerprint AS dataset_fingerprint,
        (SELECT COUNT(*) FROM event_scope) AS event_scope_count,
        (SELECT COUNT(*) FROM symbol_window) AS symbol_session_count,
        (SELECT COUNT(*) FROM benchmark_window) AS benchmark_session_count,
        (SELECT COUNT(*) FROM aligned) AS aligned_session_count
    FROM market_datasets AS dataset
    WHERE dataset.dataset_id = :dataset_id
)
SELECT aligned.session_date, aligned.symbol_adjusted_close,
       aligned.benchmark_adjusted_close, counts.dataset_version,
       counts.dataset_fingerprint, counts.event_scope_count,
       counts.symbol_session_count, counts.benchmark_session_count,
       counts.aligned_session_count
FROM counts
LEFT JOIN aligned ON TRUE
ORDER BY aligned.session_date
LIMIT :query_row_limit
""".strip()


class MarketDatasetRow(Base):
    __tablename__ = "market_datasets"

    dataset_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    dataset_version: Mapped[str] = mapped_column(String(160), unique=True)
    dataset_fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    frozen_on: Mapped[date] = mapped_column(Date)
    provider_payload: Mapped[dict[str, JsonValue]] = mapped_column(_JSON)
    boundaries_payload: Mapped[dict[str, JsonValue]] = mapped_column(_JSON)
    limitations_payload: Mapped[list[JsonValue]] = mapped_column(_JSON)
    seeded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MarketInstrumentRow(Base):
    __tablename__ = "market_instruments"

    symbol: Mapped[str] = mapped_column(String(24), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(160))
    instrument_type: Mapped[str] = mapped_column(String(40))
    company_code: Mapped[str | None] = mapped_column(String(24))
    currency: Mapped[str] = mapped_column(String(8))
    calendar_code: Mapped[str] = mapped_column(String(24))


class MarketSourceRow(Base):
    __tablename__ = "market_sources"

    source_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    symbol: Mapped[str] = mapped_column(
        String(24),
        ForeignKey("market_instruments.symbol", ondelete="RESTRICT"),
    )
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    source_url: Mapped[str] = mapped_column(Text)
    source_response_sha256: Mapped[str] = mapped_column(String(64))


class MarketSessionRow(Base):
    __tablename__ = "market_sessions"

    calendar_code: Mapped[str] = mapped_column(String(24), primary_key=True)
    session_date: Mapped[date] = mapped_column(Date, primary_key=True)
    is_trading_day: Mapped[bool] = mapped_column(Boolean)


class MarketDailyPriceRow(Base):
    __tablename__ = "market_daily_prices"

    dataset_id: Mapped[str] = mapped_column(
        String(120),
        ForeignKey("market_datasets.dataset_id", ondelete="RESTRICT"),
        primary_key=True,
    )
    symbol: Mapped[str] = mapped_column(
        String(24),
        ForeignKey("market_instruments.symbol", ondelete="RESTRICT"),
        primary_key=True,
    )
    calendar_code: Mapped[str] = mapped_column(String(24))
    session_date: Mapped[date] = mapped_column(Date, primary_key=True)
    adjusted_close: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    source_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("market_sources.source_id", ondelete="RESTRICT"),
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["calendar_code", "session_date"],
            ["market_sessions.calendar_code", "market_sessions.session_date"],
            ondelete="RESTRICT",
        ),
    )


class MarketEventDocumentRow(Base):
    __tablename__ = "market_event_documents"

    document_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(160), unique=True)
    company_code: Mapped[str] = mapped_column(
        String(24),
        ForeignKey("market_instruments.symbol", ondelete="RESTRICT"),
    )
    published_date: Mapped[date] = mapped_column(Date)
    default_benchmark: Mapped[str] = mapped_column(
        String(24),
        ForeignKey("market_instruments.symbol", ondelete="RESTRICT"),
    )
    industry_benchmark: Mapped[str] = mapped_column(
        String(24),
        ForeignKey("market_instruments.symbol", ondelete="RESTRICT"),
    )


class MarketQueryAuditRow(Base):
    __tablename__ = "market_query_audits"

    audit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    task_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("research_tasks.task_id", ondelete="CASCADE"),
    )
    call_id: Mapped[str] = mapped_column(String(120))
    retry_count: Mapped[int] = mapped_column(Integer)
    query_template_id: Mapped[str] = mapped_column(String(160))
    parameter_fingerprint: Mapped[str] = mapped_column(String(64))
    reader_role: Mapped[str] = mapped_column(String(120))
    transaction_read_only: Mapped[bool] = mapped_column(Boolean)
    statement_timeout_milliseconds: Mapped[int] = mapped_column(Integer)
    row_limit: Mapped[int] = mapped_column(Integer)
    rows_returned: Mapped[int] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_milliseconds: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(24))
    error_code: Mapped[str | None] = mapped_column(String(160))

    __table_args__ = (
        CheckConstraint("retry_count >= 0"),
        CheckConstraint("rows_returned >= 0"),
        CheckConstraint("duration_milliseconds >= 0"),
    )


@dataclass(frozen=True)
class MarketQueryAudit:
    audit_id: str
    task_id: str
    call_id: str
    retry_count: int
    query_template_id: str
    parameter_fingerprint: str
    reader_role: str
    transaction_read_only: bool
    statement_timeout_milliseconds: int
    row_limit: int
    rows_returned: int
    started_at: datetime
    completed_at: datetime
    duration_milliseconds: float
    status: Literal["COMPLETED", "FAILED"]
    error_code: str | None


class MarketSqlQueryError(RuntimeError):
    def __init__(self, *, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class SqlMarketQueryRepository:
    """Execute one fixed SQL template with a reader role and writer audit."""

    def __init__(
        self,
        *,
        reader_session_factory: sessionmaker[Session],
        writer_session_factory: sessionmaker[Session],
        policy: MarketSqlPolicy,
        seed: MarketSqlSeed,
    ) -> None:
        if (
            policy.dataset_id != seed.dataset_id
            or policy.dataset_version != seed.dataset_version
            or policy.dataset_fingerprint != seed.fingerprint
        ):
            raise ValueError("market SQL policy and frozen seed identity drifted")
        self._reader_session_factory = reader_session_factory
        self._writer_session_factory = writer_session_factory
        self._policy = policy
        self._seed = seed

    @property
    def policy(self) -> MarketSqlPolicy:
        return self._policy

    def query_aligned_window(
        self,
        arguments: QueryMarketDataToolInput,
        *,
        document_id: str,
        published_date: date,
        task_id: str,
        call_id: str,
        retry_count: int,
    ) -> QueryMarketDataToolOutput:
        parameters: dict[str, JsonValue] = {
            "dataset_id": self._policy.dataset_id,
            "document_id": document_id,
            "published_date": published_date.isoformat(),
            "symbol": arguments.symbol,
            "benchmark": arguments.benchmark,
            "start_date": arguments.start_date.isoformat(),
            "end_date": arguments.end_date.isoformat(),
            "row_limit": self._policy.row_limit,
        }
        parameter_fingerprint = _fingerprint(parameters)
        started_at = datetime.now(UTC)
        started = perf_counter()
        rows_returned = 0
        read_only = False
        try:
            span = (arguments.end_date - arguments.start_date).days
            if span > self._policy.maximum_calendar_span_days:
                raise MarketSqlQueryError(
                    code="agent_market_sql_span_exceeded",
                    message=(
                        "market SQL date range exceeds the configured boundary"
                    ),
                )
            try:
                event = self._seed.event_document(
                    document_id=document_id,
                    company_code=arguments.symbol,
                )
            except ValueError as error:
                raise MarketSqlQueryError(
                    code="agent_market_sql_event_scope_invalid",
                    message=(
                        "selected Filing is outside the frozen SQL market scope"
                    ),
                ) from error
            if (
                event.published_date != published_date
                or arguments.benchmark
                not in self._seed.allowed_benchmarks(arguments.symbol)
            ):
                raise MarketSqlQueryError(
                    code="agent_market_sql_event_scope_invalid",
                    message=(
                        "selected Filing, publication date, or benchmark is "
                        "outside the frozen SQL market scope"
                    ),
                )
            with self._reader_session_factory() as session:
                session.execute(text("SET TRANSACTION READ ONLY"))
                session.execute(
                    text(
                        "SELECT set_config('statement_timeout', :timeout, true)"
                    ),
                    {
                        "timeout": (
                            f"{self._policy.statement_timeout_milliseconds}ms"
                        )
                    },
                )
                identity = session.execute(
                    text(
                        "SELECT current_user AS current_user, "
                        "current_setting('transaction_read_only') AS read_only"
                    )
                ).mappings().one()
                read_only = identity["read_only"] == "on"
                if identity["current_user"] != self._policy.reader_role or not read_only:
                    raise MarketSqlQueryError(
                        code="agent_market_sql_privilege_invalid",
                        message="market SQL connection is not the configured read-only role",
                    )
                raw_rows = tuple(
                    session.execute(
                        text(_ALIGNED_WINDOW_SQL),
                        {
                            **parameters,
                            "published_date": published_date,
                            "start_date": arguments.start_date,
                            "end_date": arguments.end_date,
                            "query_row_limit": self._policy.row_limit + 1,
                        },
                    ).mappings()
                )
            if not raw_rows:
                raise MarketSqlQueryError(
                    code="agent_market_sql_dataset_drift",
                    message="SQL market dataset identity does not match the Config",
                )
            versions = {cast(str, row["dataset_version"]) for row in raw_rows}
            fingerprints = {
                cast(str, row["dataset_fingerprint"])
                for row in raw_rows
            }
            if versions != {self._policy.dataset_version} or fingerprints != {
                self._policy.dataset_fingerprint
            }:
                raise MarketSqlQueryError(
                    code="agent_market_sql_dataset_drift",
                    message="SQL market dataset identity does not match the Config",
                )
            event_scope_counts = {
                int(cast(int, row["event_scope_count"]))
                for row in raw_rows
            }
            symbol_counts = {
                int(cast(int, row["symbol_session_count"]))
                for row in raw_rows
            }
            benchmark_counts = {
                int(cast(int, row["benchmark_session_count"]))
                for row in raw_rows
            }
            aligned_counts = {
                int(cast(int, row["aligned_session_count"]))
                for row in raw_rows
            }
            if (
                len(event_scope_counts) != 1
                or len(symbol_counts) != 1
                or len(benchmark_counts) != 1
                or len(aligned_counts) != 1
            ):
                raise MarketSqlQueryError(
                    code="agent_market_sql_count_drift",
                    message="SQL market session counts are internally inconsistent",
                )
            event_scope_count = next(iter(event_scope_counts))
            symbol_count = next(iter(symbol_counts))
            benchmark_count = next(iter(benchmark_counts))
            aligned_count = next(iter(aligned_counts))
            rows_returned = aligned_count
            if event_scope_count != 1:
                raise MarketSqlQueryError(
                    code="agent_market_sql_event_scope_drift",
                    message="SQL market event scope does not match the frozen Seed",
                )
            if (
                symbol_count != benchmark_count
                or aligned_count != symbol_count
            ):
                raise MarketSqlQueryError(
                    code="agent_market_sql_sessions_misaligned",
                    message=(
                        "symbol and benchmark market sessions are not fully aligned"
                    ),
                )
            if aligned_count > self._policy.row_limit:
                raise MarketSqlQueryError(
                    code="agent_market_sql_row_limit_invalid",
                    message="SQL market query exceeded its configured row limit",
                )
            if aligned_count < 3:
                raise MarketSqlQueryError(
                    code="agent_market_sql_window_unavailable",
                    message="SQL market seed does not cover the requested aligned window",
                )
            rows = tuple(
                row for row in raw_rows if row["session_date"] is not None
            )
            if len(rows) != aligned_count:
                raise MarketSqlQueryError(
                    code="agent_market_sql_result_count_invalid",
                    message="SQL market query returned an incomplete aligned window",
                )
            output = QueryMarketDataToolOutput(
                dataset_id=self._policy.dataset_id,
                dataset_version=self._policy.dataset_version,
                dataset_fingerprint=self._policy.dataset_fingerprint,
                source_name=(
                    "PostgreSQL market_daily_prices · "
                    f"{self._policy.query_template_id}"
                ),
                symbol=arguments.symbol,
                benchmark=arguments.benchmark,
                requested_start_date=arguments.start_date,
                requested_end_date=arguments.end_date,
                observations=tuple(
                    MarketDataObservation(
                        date=cast(date, row["session_date"]),
                        symbol_adjusted_close=float(
                            cast(Decimal, row["symbol_adjusted_close"])
                        ),
                        benchmark_adjusted_close=float(
                            cast(Decimal, row["benchmark_adjusted_close"])
                        ),
                    )
                    for row in rows
                ),
                runtime_network_access=False,
            )
        except MarketSqlQueryError as error:
            self._write_audit(
                task_id=task_id,
                call_id=call_id,
                retry_count=retry_count,
                parameter_fingerprint=parameter_fingerprint,
                read_only=read_only,
                rows_returned=rows_returned,
                started_at=started_at,
                duration_milliseconds=round((perf_counter() - started) * 1_000, 6),
                status="FAILED",
                error_code=error.code,
            )
            raise
        except Exception as error:
            error_code = _sql_execution_error_code(error)
            self._write_audit(
                task_id=task_id,
                call_id=call_id,
                retry_count=retry_count,
                parameter_fingerprint=parameter_fingerprint,
                read_only=read_only,
                rows_returned=rows_returned,
                started_at=started_at,
                duration_milliseconds=round((perf_counter() - started) * 1_000, 6),
                status="FAILED",
                error_code=error_code,
            )
            raise MarketSqlQueryError(
                code=error_code,
                message=(
                    "allowlisted market SQL template exceeded its statement "
                    "timeout"
                    if error_code == "agent_market_sql_timeout"
                    else "allowlisted market SQL template failed"
                ),
            ) from error
        self._write_audit(
            task_id=task_id,
            call_id=call_id,
            retry_count=retry_count,
            parameter_fingerprint=parameter_fingerprint,
            read_only=read_only,
            rows_returned=rows_returned,
            started_at=started_at,
            duration_milliseconds=round((perf_counter() - started) * 1_000, 6),
            status="COMPLETED",
            error_code=None,
        )
        return output

    def latest_audit(self, *, task_id: str, call_id: str) -> MarketQueryAudit | None:
        with self._writer_session_factory() as session:
            row = session.scalar(
                select(MarketQueryAuditRow)
                .where(
                    MarketQueryAuditRow.task_id == task_id,
                    MarketQueryAuditRow.call_id == call_id,
                )
                .order_by(desc(MarketQueryAuditRow.started_at))
                .limit(1)
            )
        return _audit(row) if row is not None else None

    def _write_audit(
        self,
        *,
        task_id: str,
        call_id: str,
        retry_count: int,
        parameter_fingerprint: str,
        read_only: bool,
        rows_returned: int,
        started_at: datetime,
        duration_milliseconds: float,
        status: Literal["COMPLETED", "FAILED"],
        error_code: str | None,
    ) -> None:
        completed_at = datetime.now(UTC)
        with self._writer_session_factory.begin() as session:
            session.add(
                MarketQueryAuditRow(
                    audit_id=f"mqa_{uuid4().hex}",
                    task_id=task_id,
                    call_id=call_id,
                    retry_count=retry_count,
                    query_template_id=self._policy.query_template_id,
                    parameter_fingerprint=parameter_fingerprint,
                    reader_role=self._policy.reader_role,
                    transaction_read_only=read_only,
                    statement_timeout_milliseconds=(
                        self._policy.statement_timeout_milliseconds
                    ),
                    row_limit=self._policy.row_limit,
                    rows_returned=rows_returned,
                    started_at=started_at,
                    completed_at=completed_at,
                    duration_milliseconds=duration_milliseconds,
                    status=status,
                    error_code=error_code,
                )
            )


def _audit(row: MarketQueryAuditRow) -> MarketQueryAudit:
    return MarketQueryAudit(
        audit_id=row.audit_id,
        task_id=row.task_id,
        call_id=row.call_id,
        retry_count=row.retry_count,
        query_template_id=row.query_template_id,
        parameter_fingerprint=row.parameter_fingerprint,
        reader_role=row.reader_role,
        transaction_read_only=row.transaction_read_only,
        statement_timeout_milliseconds=row.statement_timeout_milliseconds,
        row_limit=row.row_limit,
        rows_returned=row.rows_returned,
        started_at=row.started_at.astimezone(UTC),
        completed_at=row.completed_at.astimezone(UTC),
        duration_milliseconds=row.duration_milliseconds,
        status=cast(Literal["COMPLETED", "FAILED"], row.status),
        error_code=row.error_code,
    )


def _fingerprint(parameters: dict[str, JsonValue]) -> str:
    payload = json.dumps(
        parameters,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def _sql_execution_error_code(error: Exception) -> str:
    current: BaseException | None = error
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        sqlstate = getattr(current, "sqlstate", None) or getattr(
            current,
            "pgcode",
            None,
        )
        if sqlstate == "57014":
            return "agent_market_sql_timeout"
        current = current.__cause__ or current.__context__
    return "agent_market_sql_execution_failed"


__all__ = [
    "MarketDailyPriceRow",
    "MarketDatasetRow",
    "MarketEventDocumentRow",
    "MarketInstrumentRow",
    "MarketQueryAudit",
    "MarketQueryAuditRow",
    "MarketSessionRow",
    "MarketSourceRow",
    "MarketSqlQueryError",
    "SqlMarketQueryRepository",
]
