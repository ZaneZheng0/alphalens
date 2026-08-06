from __future__ import annotations

import json
import urllib.parse
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

import pytest
from alphalens_eval.final_corpus import (
    FinalExpectedCalculation,
    parse_final_market_calculation_bytes,
)
from alphalens_eval.final_market import (
    FinalMarketBuildError,
    FinalMarketConfig,
    FinalMarketRequirement,
    FinalMarketSnapshotBuilder,
    canonical_final_market_config_bytes,
    parse_final_market_case_snapshot_bytes,
    parse_final_market_config_bytes,
    parse_yahoo_chart_response,
)

_UNIVERSE: tuple[
    tuple[str, Literal["XLK", "XLF", "XLP"]],
    ...,
] = (
    ("AAPL", "XLK"),
    ("MSFT", "XLK"),
    ("JPM", "XLF"),
    ("WMT", "XLP"),
    ("KO", "XLP"),
    ("NVDA", "XLK"),
    ("GS", "XLF"),
    ("COST", "XLP"),
    ("GOOGL", "XLK"),
    ("BAC", "XLF"),
)


def test_final_market_builder_writes_and_offline_verifies_exact_scope(tmp_path: Path) -> None:
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "data" / "market" / "alphalens-final-market-calculations-v1.json"
    client = _FakeYahooClient()
    builder = FinalMarketSnapshotBuilder(
        repository_root=tmp_path,
        config_path=config_path,
        output_path=output_path,
        client=client,
    )

    with pytest.raises(FinalMarketBuildError, match="explicit M21 market build"):
        builder.build_requirements(
            corpus_fingerprint="f" * 64,
            requirements=_requirements(),
            write=False,
        )

    built = builder.build_requirements(
        corpus_fingerprint="f" * 64,
        requirements=_requirements(),
        write=True,
    )

    assert built.status == "FINAL_MARKET_BUILT"
    assert built.record_count == 35
    assert built.raw_snapshot_count == 13
    assert len(client.calls) == 13
    manifest = parse_final_market_calculation_bytes(output_path.read_bytes())
    assert manifest.company_symbols == tuple(sorted(value[0] for value in _UNIVERSE))
    assert manifest.benchmark_symbols == ("XLF", "XLK", "XLP")
    assert len(manifest.raw_snapshot_sha256s) == 13
    first_record = manifest.records[0]
    snapshot_hash = first_record.calculation.market_snapshot_sha256
    assert snapshot_hash is not None
    snapshot = parse_final_market_case_snapshot_bytes(
        (
            tmp_path
            / "data"
            / "market"
            / "snapshots"
            / "alphalens-final-v1"
            / f"{snapshot_hash}.json"
        ).read_bytes()
    )
    assert snapshot.baseline_date >= snapshot.event_date
    assert len(snapshot.aligned_points) == snapshot.event_window_sessions + 1
    assert snapshot.excess_return == first_record.calculation.expected_value

    verifier = FinalMarketSnapshotBuilder(
        repository_root=tmp_path,
        config_path=config_path,
        output_path=output_path,
        client=_FailingClient(),
    )
    verified = verifier.build_requirements(
        corpus_fingerprint="f" * 64,
        requirements=_requirements(),
        write=False,
    )
    assert verified.status == "FINAL_MARKET_VERIFIED"
    assert verified.manifest_fingerprint == built.manifest_fingerprint


def test_final_market_verification_rejects_tampered_raw_response(tmp_path: Path) -> None:
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "data" / "market" / "alphalens-final-market-calculations-v1.json"
    builder = FinalMarketSnapshotBuilder(
        repository_root=tmp_path,
        config_path=config_path,
        output_path=output_path,
        client=_FakeYahooClient(),
    )
    builder.build_requirements(
        corpus_fingerprint="e" * 64,
        requirements=_requirements(),
        write=True,
    )
    raw_path = next(
        (tmp_path / "data" / "market" / "raw" / "alphalens-final-v1" / "responses").iterdir()
    )
    raw_path.write_bytes(b"{}")

    with pytest.raises(FinalMarketBuildError, match=r"artifact (?:size|SHA-256) conflicts"):
        builder.build_requirements(
            corpus_fingerprint="e" * 64,
            requirements=_requirements(),
            write=False,
        )


def test_final_market_builder_rejects_insufficient_aligned_sessions(tmp_path: Path) -> None:
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "data" / "market" / "alphalens-final-market-calculations-v1.json"
    builder = FinalMarketSnapshotBuilder(
        repository_root=tmp_path,
        config_path=config_path,
        output_path=output_path,
        client=_FakeYahooClient(session_limit=8),
    )

    with pytest.raises(FinalMarketBuildError, match=r"lacks .* aligned sessions"):
        builder.build_requirements(
            corpus_fingerprint="d" * 64,
            requirements=_requirements(),
            write=True,
        )
    assert not output_path.exists()


def test_yahoo_parser_rejects_parallel_array_mismatch() -> None:
    payload = json.dumps(
        {
            "chart": {
                "error": None,
                "result": [
                    {
                        "meta": {"symbol": "AAPL"},
                        "timestamp": [1735776000, 1735862400],
                        "indicators": {"adjclose": [{"adjclose": [100.0]}]},
                    }
                ],
            }
        }
    ).encode()

    with pytest.raises(FinalMarketBuildError, match="different lengths"):
        parse_yahoo_chart_response(
            payload,
            expected_symbol="AAPL",
            start_date=date(2025, 1, 1),
            end_date_exclusive=date(2025, 1, 10),
        )


def test_final_market_config_is_canonical() -> None:
    config = _config()
    payload = canonical_final_market_config_bytes(config)
    assert parse_final_market_config_bytes(payload) == config

    with pytest.raises(FinalMarketBuildError, match="not canonical"):
        parse_final_market_config_bytes(payload.replace(b'":', b'": '))


class _FakeYahooClient:
    def __init__(self, *, session_limit: int | None = None) -> None:
        self.calls: list[str] = []
        self._session_limit = session_limit

    def get(
        self,
        url: str,
        *,
        timeout_seconds: int,
        maximum_bytes: int,
        user_agent: str,
    ) -> bytes:
        assert timeout_seconds == 30
        assert maximum_bytes == 8388608
        assert user_agent == "AlphaLens/0.1 reproducible-final-market-snapshot"
        self.calls.append(url)
        parsed = urllib.parse.urlsplit(url)
        symbol = parsed.path.rsplit("/", maxsplit=1)[-1]
        query = urllib.parse.parse_qs(parsed.query)
        start = datetime.fromtimestamp(int(query["period1"][0]), UTC).date()
        end = datetime.fromtimestamp(int(query["period2"][0]), UTC).date()
        dates: list[date] = []
        cursor = start
        while cursor < end:
            if cursor.weekday() < 5:
                dates.append(cursor)
            cursor += timedelta(days=1)
        if self._session_limit is not None:
            dates = dates[: self._session_limit]
        base = 50.0 + sum(ord(value) for value in symbol) % 200
        timestamps = [
            int(datetime(value.year, value.month, value.day, 16, tzinfo=UTC).timestamp())
            for value in dates
        ]
        adjusted = [round(base + index * 0.375, 6) for index in range(len(dates))]
        return json.dumps(
            {
                "chart": {
                    "error": None,
                    "result": [
                        {
                            "meta": {"symbol": symbol},
                            "timestamp": timestamps,
                            "indicators": {"adjclose": [{"adjclose": adjusted}]},
                        }
                    ],
                }
            },
            separators=(",", ":"),
        ).encode()


class _FailingClient:
    def get(
        self,
        url: str,
        *,
        timeout_seconds: int,
        maximum_bytes: int,
        user_agent: str,
    ) -> bytes:
        raise AssertionError(f"offline verification attempted network access: {url}")


def _requirements() -> tuple[FinalMarketRequirement, ...]:
    requirements: list[FinalMarketRequirement] = []
    for index in range(35):
        symbol, benchmark = _UNIVERSE[index % len(_UNIVERSE)]
        event_date = date(2025, 1, 2) + timedelta(days=index * 2)
        requirements.append(
            FinalMarketRequirement(
                case_id=f"final_agent_market_development_{index + 1:03d}",
                calculation=FinalExpectedCalculation(
                    company_symbol=symbol,
                    benchmark_symbol=benchmark,
                    event_date=event_date,
                    event_window_sessions=(5, 10, 20)[index % 3],
                    calculation_kind="excess_return",
                ),
            )
        )
    return tuple(requirements)


def _write_config(root: Path) -> Path:
    path = root / "configs" / "market" / "alphalens-final-market-v1.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_final_market_config_bytes(_config()))
    return path


def _config() -> FinalMarketConfig:
    return FinalMarketConfig(
        schema_version="1.0",
        config_id="alphalens_final_market",
        config_version="alphalens_final_market_v1",
        created_on=date(2026, 8, 5),
        provider_name="Yahoo Finance Chart API",
        provider_host="query1.finance.yahoo.com",
        endpoint_path_template="/v8/finance/chart/{symbol}",
        user_agent="AlphaLens/0.1 reproducible-final-market-snapshot",
        timeout_seconds=30,
        max_response_bytes=8388608,
        request_end_padding_days=60,
        calendar_code="XNYS",
        normalization="utc_session_date_and_adjusted_close_rounded_6dp_v1",
        calculation_method="first_aligned_close_on_or_after_event_v1",
        maximum_event_window_sessions=20,
        production_approved=False,
    )
