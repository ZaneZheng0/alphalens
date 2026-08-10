from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest
from alphalens_api.market.repository import (
    MarketSqlQueryError,
    SqlMarketQueryRepository,
)
from alphalens_core.agent import (
    QueryMarketDataToolInput,
    load_research_controls_config,
)
from alphalens_core.market import MarketSqlSeed, load_market_sql_seed


class _Result:
    def __init__(self, rows: tuple[dict[str, object], ...] = ()) -> None:
        self._rows = rows

    def mappings(self) -> _Result:
        return self

    def one(self) -> dict[str, object]:
        if len(self._rows) != 1:
            raise AssertionError("expected exactly one fake row")
        return self._rows[0]

    def __iter__(self):
        return iter(self._rows)


class _SqlTimeout(RuntimeError):
    sqlstate = "57014"


class _ReaderSession:
    def __init__(
        self,
        *,
        rows: tuple[dict[str, object], ...],
        current_user: str = "alphalens_market_reader",
        read_only: str = "on",
        query_error: Exception | None = None,
    ) -> None:
        self._rows = rows
        self._current_user = current_user
        self._read_only = read_only
        self._query_error = query_error
        self.calls: list[tuple[str, dict[str, object] | None]] = []

    def __enter__(self) -> _ReaderSession:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def execute(
        self,
        statement: object,
        parameters: dict[str, object] | None = None,
    ) -> _Result:
        sql = str(statement)
        self.calls.append((sql, parameters))
        if "SELECT current_user AS current_user" in sql:
            return _Result(
                (
                    {
                        "current_user": self._current_user,
                        "read_only": self._read_only,
                    },
                )
            )
        if "WITH event_scope AS" in sql:
            if self._query_error is not None:
                raise self._query_error
            return _Result(self._rows)
        return _Result()


class _CapturingRepository(SqlMarketQueryRepository):
    def __init__(self, session: _ReaderSession, *, row_limit: int = 64) -> None:
        controls = _controls()
        policy = controls.market_sql.model_copy(update={"row_limit": row_limit})
        super().__init__(
            reader_session_factory=cast(Any, lambda: session),
            writer_session_factory=cast(Any, lambda: None),
            policy=policy,
            seed=_seed(),
        )
        self.audits: list[dict[str, object]] = []

    def _write_audit(self, **values: object) -> None:
        self.audits.append(values)


def test_fixed_sql_template_is_parameterized_read_only_and_audited() -> None:
    arguments = _arguments()
    session = _ReaderSession(rows=_rows(arguments))
    repository = _CapturingRepository(session)

    output = repository.query_aligned_window(
        arguments,
        document_id="document_nvidia_fy2025_q2_10q",
        published_date=date(2024, 8, 28),
        task_id=f"task_{'1' * 32}",
        call_id="call_03_query_market_data",
        retry_count=0,
    )

    query_sql, query_parameters = next(
        (sql, parameters)
        for sql, parameters in session.calls
        if "WITH event_scope AS" in sql
    )
    assert ":symbol" in query_sql
    assert ":benchmark" in query_sql
    assert "NVDA" not in query_sql
    assert query_parameters is not None
    assert query_parameters["symbol"] == "NVDA"
    assert query_parameters["benchmark"] == "SPY"
    assert query_parameters["query_row_limit"] == 65
    assert len(output.observations) >= 21
    assert output.runtime_network_access is False
    assert repository.audits[-1]["status"] == "COMPLETED"
    assert repository.audits[-1]["read_only"] is True


@pytest.mark.parametrize(
    ("current_user", "read_only"),
    [
        ("alphalens", "on"),
        ("alphalens_market_reader", "off"),
    ],
)
def test_reader_identity_or_transaction_mode_mismatch_fails_closed(
    current_user: str,
    read_only: str,
) -> None:
    arguments = _arguments()
    repository = _CapturingRepository(
        _ReaderSession(
            rows=_rows(arguments),
            current_user=current_user,
            read_only=read_only,
        )
    )

    with pytest.raises(MarketSqlQueryError) as captured:
        _query(repository, arguments)

    assert captured.value.code == "agent_market_sql_privilege_invalid"
    assert repository.audits[-1]["status"] == "FAILED"
    assert repository.audits[-1]["error_code"] == captured.value.code


def test_statement_timeout_has_a_stable_public_error_code() -> None:
    arguments = _arguments()
    repository = _CapturingRepository(
        _ReaderSession(rows=(), query_error=_SqlTimeout("canceling statement"))
    )

    with pytest.raises(MarketSqlQueryError) as captured:
        _query(repository, arguments)

    assert captured.value.code == "agent_market_sql_timeout"
    assert repository.audits[-1]["error_code"] == "agent_market_sql_timeout"
    assert repository.audits[-1]["read_only"] is True


def test_row_cap_detects_truncation_instead_of_returning_partial_data() -> None:
    arguments = _arguments(end_date=date(2024, 11, 4))
    rows = _rows(arguments)
    assert len(rows) > 25
    aligned_count = len(rows)
    repository = _CapturingRepository(
        _ReaderSession(rows=rows[:26]),
        row_limit=25,
    )

    with pytest.raises(MarketSqlQueryError) as captured:
        _query(repository, arguments)

    assert captured.value.code == "agent_market_sql_row_limit_invalid"
    assert repository.audits[-1]["rows_returned"] == aligned_count


def test_invalid_benchmark_and_oversized_span_are_audited_preflight_failures() -> None:
    invalid_benchmark = QueryMarketDataToolInput(
        symbol="AAPL",
        benchmark="SOXX",
        start_date=date(2025, 4, 25),
        end_date=date(2025, 5, 30),
    )
    scope_repository = _CapturingRepository(_ReaderSession(rows=()))

    with pytest.raises(MarketSqlQueryError) as scope_error:
        scope_repository.query_aligned_window(
            invalid_benchmark,
            document_id="document_apple_2025_q2_10q",
            published_date=date(2025, 5, 2),
            task_id=f"task_{'2' * 32}",
            call_id="call_03_query_market_data",
            retry_count=0,
        )

    assert scope_error.value.code == "agent_market_sql_event_scope_invalid"
    assert scope_repository.audits[-1]["read_only"] is False

    oversized = _arguments(end_date=date(2024, 11, 5))
    span_repository = _CapturingRepository(_ReaderSession(rows=()))
    with pytest.raises(MarketSqlQueryError) as span_error:
        _query(span_repository, oversized)

    assert span_error.value.code == "agent_market_sql_span_exceeded"
    assert span_repository.audits[-1]["error_code"] == span_error.value.code


def test_insufficient_aligned_sessions_and_dataset_drift_fail_closed() -> None:
    arguments = _arguments()
    rows = _rows(arguments)
    insufficient = _CapturingRepository(
        _ReaderSession(rows=_set_counts(rows[:2], 2, 2, 2))
    )

    with pytest.raises(MarketSqlQueryError) as window_error:
        _query(insufficient, arguments)
    assert window_error.value.code == "agent_market_sql_window_unavailable"

    drifted_rows = tuple(
        {**row, "dataset_fingerprint": "0" * 64}
        for row in rows
    )
    drifted = _CapturingRepository(_ReaderSession(rows=drifted_rows))
    with pytest.raises(MarketSqlQueryError) as drift_error:
        _query(drifted, arguments)
    assert drift_error.value.code == "agent_market_sql_dataset_drift"


def test_symbol_and_benchmark_session_misalignment_fails_closed() -> None:
    arguments = _arguments()
    rows = _rows(arguments)
    aligned_count = len(rows)
    repository = _CapturingRepository(
        _ReaderSession(
            rows=_set_counts(
                rows,
                aligned_count + 1,
                aligned_count,
                aligned_count,
            )
        )
    )

    with pytest.raises(MarketSqlQueryError) as captured:
        _query(repository, arguments)

    assert captured.value.code == "agent_market_sql_sessions_misaligned"
    assert repository.audits[-1]["rows_returned"] == aligned_count


def _query(
    repository: _CapturingRepository,
    arguments: QueryMarketDataToolInput,
):
    return repository.query_aligned_window(
        arguments,
        document_id="document_nvidia_fy2025_q2_10q",
        published_date=date(2024, 8, 28),
        task_id=f"task_{'1' * 32}",
        call_id="call_03_query_market_data",
        retry_count=0,
    )


def _arguments(
    *,
    end_date: date = date(2024, 9, 30),
) -> QueryMarketDataToolInput:
    return QueryMarketDataToolInput(
        symbol="NVDA",
        benchmark="SPY",
        start_date=date(2024, 8, 21),
        end_date=end_date,
    )


def _rows(
    arguments: QueryMarketDataToolInput,
) -> tuple[dict[str, object], ...]:
    seed = _seed()
    prices = {
        (item.symbol, item.session_date): item.adjusted_close
        for item in seed.prices
    }
    dates = tuple(
        sorted(
            session_date
            for symbol, session_date in prices
            if symbol == arguments.symbol
            and (arguments.benchmark, session_date) in prices
            and arguments.start_date <= session_date <= arguments.end_date
        )
    )
    count = len(dates)
    return tuple(
        {
            "session_date": session_date,
            "symbol_adjusted_close": Decimal(
                f"{prices[(arguments.symbol, session_date)]:.6f}"
            ),
            "benchmark_adjusted_close": Decimal(
                f"{prices[(arguments.benchmark, session_date)]:.6f}"
            ),
            "dataset_version": seed.dataset_version,
            "dataset_fingerprint": seed.fingerprint,
            "event_scope_count": 1,
            "symbol_session_count": count,
            "benchmark_session_count": count,
            "aligned_session_count": count,
        }
        for session_date in dates
    )


def _set_counts(
    rows: tuple[dict[str, object], ...],
    symbol_count: int,
    benchmark_count: int,
    aligned_count: int,
) -> tuple[dict[str, object], ...]:
    return tuple(
        {
            **row,
            "symbol_session_count": symbol_count,
            "benchmark_session_count": benchmark_count,
            "aligned_session_count": aligned_count,
        }
        for row in rows
    )


def _controls():
    return load_research_controls_config(
        _root()
        / "configs"
        / "agent"
        / "research-controls-sql-market-v1.json"
    )


def _seed() -> MarketSqlSeed:
    return load_market_sql_seed(
        _root()
        / "data"
        / "market"
        / "market-daily-sql-foundation-v1.json"
    )


def _root() -> Path:
    return Path(__file__).resolve().parents[3]
