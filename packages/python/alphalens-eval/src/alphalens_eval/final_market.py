"""Frozen M21 market snapshots and deterministic event-return labels."""

from __future__ import annotations

import hashlib
import http.client
import json
import math
import os
import urllib.parse
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from alphalens_core.final_corpus import (
    FinalCorpusManifest,
    validate_final_corpus_manifest,
)
from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from alphalens_eval.final_corpus import (
    FinalExpectedCalculation,
    FinalGoldDataset,
    FinalMarketCalculationManifest,
    FinalMarketCalculationRecord,
    canonical_final_market_calculation_bytes,
    parse_final_market_calculation_bytes,
)
from alphalens_eval.final_dataset_builder import build_final_gold_dataset

_SHA256_PATTERN = r"^[0-9a-f]{64}$"
_SYMBOL_PATTERN = r"^[A-Z][A-Z0-9.-]{0,15}$"
_CASE_ID_PATTERN = r"^final_[a-z0-9_-]+$"
_HTTP_URL_ADAPTER = TypeAdapter(AnyHttpUrl)
_FORMULA = (
    "symbol_return=end_adjusted_close/start_adjusted_close-1;"
    "benchmark_return=end_adjusted_close/start_adjusted_close-1;"
    "excess_return=symbol_return-benchmark_return"
)


class FinalMarketBuildError(RuntimeError):
    """Raised when an M21 market artifact cannot be safely built or verified."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class _FinalMarketModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FinalMarketConfig(_FinalMarketModel):
    schema_version: Literal["1.0"]
    config_id: Literal["alphalens_final_market"]
    config_version: Literal["alphalens_final_market_v1"]
    created_on: date
    provider_name: Literal["Yahoo Finance Chart API"]
    provider_host: Literal["query1.finance.yahoo.com"]
    endpoint_path_template: Literal["/v8/finance/chart/{symbol}"]
    user_agent: Literal["AlphaLens/0.1 reproducible-final-market-snapshot"]
    timeout_seconds: Literal[30]
    max_response_bytes: Literal[8388608]
    request_end_padding_days: Literal[60]
    calendar_code: Literal["XNYS"]
    normalization: Literal["utc_session_date_and_adjusted_close_rounded_6dp_v1"]
    calculation_method: Literal["first_aligned_close_on_or_after_event_v1"]
    maximum_event_window_sessions: Literal[20]
    production_approved: Literal[False]

    @model_validator(mode="after")
    def validate_frozen_date(self) -> FinalMarketConfig:
        if self.created_on != date(2026, 8, 5):
            raise ValueError("M21 final-market Config must keep the frozen date")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_final_market_config_bytes(self)).hexdigest()


class FinalMarketSourceSnapshot(_FinalMarketModel):
    request_id: str = Field(pattern=_SHA256_PATTERN)
    symbol: str = Field(pattern=_SYMBOL_PATTERN)
    request_start_date: date
    request_end_date_exclusive: date
    source_url: AnyHttpUrl
    raw_response_sha256: str = Field(pattern=_SHA256_PATTERN)
    raw_response_size_bytes: int = Field(ge=1)
    first_session_date: date
    last_session_date: date
    session_count: int = Field(ge=2)

    @model_validator(mode="after")
    def validate_source(self) -> FinalMarketSourceSnapshot:
        if self.request_end_date_exclusive <= self.request_start_date:
            raise ValueError("Final market source request dates are reversed")
        if not (
            self.request_start_date
            <= self.first_session_date
            <= self.last_session_date
            < self.request_end_date_exclusive
        ):
            raise ValueError("Final market source sessions exceed the requested range")
        return self


class FinalMarketSourceRecord(_FinalMarketModel):
    schema_version: Literal["1.0"]
    record_id: Literal["alphalens_final_market_source"]
    config_version: Literal["alphalens_final_market_v1"]
    config_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    source: FinalMarketSourceSnapshot

    @model_validator(mode="after")
    def validate_request_identity(self) -> FinalMarketSourceRecord:
        expected = build_final_market_request_id(
            config_fingerprint=self.config_fingerprint,
            symbol=self.source.symbol,
            start_date=self.source.request_start_date,
            end_date_exclusive=self.source.request_end_date_exclusive,
            source_url=str(self.source.source_url),
        )
        if self.source.request_id != expected:
            raise ValueError("Final market request identity does not match its source")
        return self


class FinalMarketAlignedPoint(_FinalMarketModel):
    session_date: date
    company_adjusted_close: float = Field(gt=0)
    benchmark_adjusted_close: float = Field(gt=0)

    @model_validator(mode="after")
    def validate_prices(self) -> FinalMarketAlignedPoint:
        for value in (self.company_adjusted_close, self.benchmark_adjusted_close):
            if not math.isfinite(value) or round(value, 6) != value:
                raise ValueError("Final market adjusted close must be finite and rounded to 6dp")
        return self


class FinalMarketCaseSnapshot(_FinalMarketModel):
    schema_version: Literal["1.0"]
    snapshot_id: Literal["alphalens_final_market_case"]
    snapshot_version: Literal["alphalens_final_market_case_v1"]
    config_version: Literal["alphalens_final_market_v1"]
    config_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    case_id: str = Field(pattern=_CASE_ID_PATTERN)
    company_symbol: str = Field(pattern=_SYMBOL_PATTERN)
    benchmark_symbol: Literal["XLK", "XLF", "XLP"]
    calendar_code: Literal["XNYS"]
    event_date: date
    event_window_sessions: int = Field(ge=1, le=20)
    calculation_kind: Literal["excess_return"]
    calculation_method: Literal["first_aligned_close_on_or_after_event_v1"]
    price_field: Literal["adjusted_close"]
    sources: tuple[FinalMarketSourceSnapshot, FinalMarketSourceSnapshot]
    aligned_points: tuple[FinalMarketAlignedPoint, ...] = Field(min_length=2, max_length=21)
    baseline_date: date
    ending_date: date
    company_start_price: float = Field(gt=0)
    company_end_price: float = Field(gt=0)
    benchmark_start_price: float = Field(gt=0)
    benchmark_end_price: float = Field(gt=0)
    company_return: float
    benchmark_return: float
    excess_return: float
    formula: Literal[
        "symbol_return=end_adjusted_close/start_adjusted_close-1;"
        "benchmark_return=end_adjusted_close/start_adjusted_close-1;"
        "excess_return=symbol_return-benchmark_return"
    ]
    runtime_network_access: Literal[False]
    production_approved: Literal[False]

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_final_market_case_snapshot_bytes(self)).hexdigest()

    @model_validator(mode="after")
    def validate_snapshot(self) -> FinalMarketCaseSnapshot:
        if tuple(value.symbol for value in self.sources) != (
            self.company_symbol,
            self.benchmark_symbol,
        ):
            raise ValueError("Final market source order must be company then benchmark")
        if len({value.request_id for value in self.sources}) != 2:
            raise ValueError("Final market Case requires two distinct source requests")
        if len(self.aligned_points) != self.event_window_sessions + 1:
            raise ValueError("Final market Case must retain baseline plus N aligned sessions")
        dates = tuple(value.session_date for value in self.aligned_points)
        if dates != tuple(sorted(set(dates))):
            raise ValueError("Final market aligned sessions must be unique and sorted")
        if dates[0] < self.event_date:
            raise ValueError("Final market baseline cannot precede the Filing event date")
        if self.baseline_date != dates[0] or self.ending_date != dates[-1]:
            raise ValueError("Final market baseline or ending date drifted")
        first = self.aligned_points[0]
        last = self.aligned_points[-1]
        if (
            self.company_start_price != first.company_adjusted_close
            or self.company_end_price != last.company_adjusted_close
            or self.benchmark_start_price != first.benchmark_adjusted_close
            or self.benchmark_end_price != last.benchmark_adjusted_close
        ):
            raise ValueError("Final market start/end prices conflict with aligned points")
        company_return = _return_value(self.company_end_price, self.company_start_price)
        benchmark_return = _return_value(
            self.benchmark_end_price,
            self.benchmark_start_price,
        )
        excess_return = _rounded(company_return - benchmark_return, 10)
        if (
            self.company_return != company_return
            or self.benchmark_return != benchmark_return
            or self.excess_return != excess_return
        ):
            raise ValueError("Final market return values do not match source prices")
        return self


class FinalMarketBuildResult(_FinalMarketModel):
    status: Literal["FINAL_MARKET_BUILT", "FINAL_MARKET_VERIFIED"]
    output_path: str
    manifest_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    record_count: Literal[35]
    raw_snapshot_count: Literal[13]
    case_snapshot_count: Literal[35]
    company_count: Literal[10]
    benchmark_count: Literal[3]
    runtime_network_access: Literal[False]
    production_approved: Literal[False]


@dataclass(frozen=True)
class FinalMarketRequirement:
    case_id: str
    calculation: FinalExpectedCalculation


@dataclass(frozen=True)
class _SeriesArtifact:
    source: FinalMarketSourceSnapshot
    points: Mapping[date, float]


class FinalMarketHttpClient(Protocol):
    def get(
        self,
        url: str,
        *,
        timeout_seconds: int,
        maximum_bytes: int,
        user_agent: str,
    ) -> bytes: ...


class YahooChartHttpClient:
    """Strict no-redirect client for the single frozen Yahoo host."""

    def get(
        self,
        url: str,
        *,
        timeout_seconds: int,
        maximum_bytes: int,
        user_agent: str,
    ) -> bytes:
        parsed = urllib.parse.urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname != "query1.finance.yahoo.com"
            or parsed.port is not None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
        ):
            raise FinalMarketBuildError(
                "market_source_url_rejected",
                "Final market acquisition accepts only the frozen Yahoo HTTPS host.",
            )
        target = parsed.path + (f"?{parsed.query}" if parsed.query else "")
        connection = http.client.HTTPSConnection(parsed.hostname, timeout=timeout_seconds)
        try:
            connection.request(
                "GET",
                target,
                headers={"Accept": "application/json", "User-Agent": user_agent},
            )
            response = connection.getresponse()
            if response.status != 200:
                raise FinalMarketBuildError(
                    "market_source_http_error",
                    f"Yahoo Chart API returned HTTP {response.status}.",
                )
            content_type = (response.getheader("Content-Type") or "").lower()
            if not content_type.startswith("application/json"):
                raise FinalMarketBuildError(
                    "market_source_media_type_invalid",
                    "Yahoo Chart API did not return application/json.",
                )
            payload = response.read(maximum_bytes + 1)
            if len(payload) > maximum_bytes:
                raise FinalMarketBuildError(
                    "market_source_too_large",
                    "Yahoo Chart API response exceeds the configured byte limit.",
                )
            if not payload:
                raise FinalMarketBuildError(
                    "market_source_empty",
                    "Yahoo Chart API returned an empty response.",
                )
            return payload
        except FinalMarketBuildError:
            raise
        except (OSError, http.client.HTTPException) as error:
            raise FinalMarketBuildError(
                "market_source_unavailable",
                "Yahoo Chart API request failed inside the bounded client.",
            ) from error
        finally:
            connection.close()


class FinalMarketSnapshotBuilder:
    """Build or verify 35 resolved market labels from immutable source bytes."""

    def __init__(
        self,
        *,
        repository_root: Path,
        config_path: Path,
        output_path: Path,
        client: FinalMarketHttpClient | None = None,
    ) -> None:
        self._root = repository_root.expanduser().resolve()
        self._config_path = config_path.expanduser().resolve()
        self._output_path = output_path.expanduser().resolve()
        self._raw_root = self._root / "data" / "market" / "raw" / "alphalens-final-v1"
        self._raw_response_root = self._raw_root / "responses"
        self._source_record_root = self._raw_root / "requests"
        self._case_snapshot_root = (
            self._root / "data" / "market" / "snapshots" / "alphalens-final-v1"
        )
        self._client = client or YahooChartHttpClient()
        for path in (
            self._config_path,
            self._output_path,
            self._raw_response_root,
            self._source_record_root,
            self._case_snapshot_root,
        ):
            _require_within_root(path, self._root)

    def build(
        self,
        corpus: FinalCorpusManifest,
        *,
        write: bool,
    ) -> FinalMarketBuildResult:
        validate_final_corpus_manifest(corpus)
        config = load_final_market_config(self._config_path)
        dataset = build_final_gold_dataset(
            corpus,
            created_on=config.created_on,
            require_resolved_market=False,
        )
        requirements = final_market_requirements(dataset)
        return self.build_requirements(
            corpus_fingerprint=corpus.fingerprint,
            requirements=requirements,
            write=write,
            config=config,
        )

    def build_requirements(
        self,
        *,
        corpus_fingerprint: str,
        requirements: Sequence[FinalMarketRequirement],
        write: bool,
        config: FinalMarketConfig | None = None,
    ) -> FinalMarketBuildResult:
        selected_config = config or load_final_market_config(self._config_path)
        ordered_requirements = _validate_requirements(requirements, selected_config)
        if self._output_path.is_file():
            manifest = parse_final_market_calculation_bytes(self._output_path.read_bytes())
            self._verify_manifest(
                manifest,
                config=selected_config,
                corpus_fingerprint=corpus_fingerprint,
                requirements=ordered_requirements,
            )
            return self._result("FINAL_MARKET_VERIFIED", manifest)
        if self._output_path.exists():
            raise FinalMarketBuildError(
                "market_manifest_path_invalid",
                "Final market Manifest path is not a regular file.",
            )
        if not write:
            raise FinalMarketBuildError(
                "market_write_required",
                "Run the explicit M21 market build before offline verification.",
            )
        requests = _source_requests(ordered_requirements, selected_config)
        series = {
            symbol: self._load_or_fetch_series(
                symbol=symbol,
                start_date=start_date,
                end_date_exclusive=end_date_exclusive,
                config=selected_config,
            )
            for symbol, start_date, end_date_exclusive in requests
        }
        records: list[FinalMarketCalculationRecord] = []
        case_snapshot_hashes: set[str] = set()
        for requirement in ordered_requirements:
            snapshot = _build_case_snapshot(
                requirement,
                company_series=series[requirement.calculation.company_symbol],
                benchmark_series=series[requirement.calculation.benchmark_symbol],
                config=selected_config,
            )
            snapshot_payload = canonical_final_market_case_snapshot_bytes(snapshot)
            snapshot_hash = hashlib.sha256(snapshot_payload).hexdigest()
            _write_immutable(
                self._case_snapshot_root / f"{snapshot_hash}.json",
                snapshot_payload,
            )
            values = requirement.calculation.model_dump(mode="python")
            values["expected_value"] = snapshot.excess_return
            values["market_snapshot_sha256"] = snapshot_hash
            records.append(
                FinalMarketCalculationRecord(
                    case_id=requirement.case_id,
                    calculation=FinalExpectedCalculation.model_validate(values),
                )
            )
            case_snapshot_hashes.add(snapshot_hash)
        raw_hashes = tuple(
            sorted({artifact.source.raw_response_sha256 for artifact in series.values()})
        )
        manifest = FinalMarketCalculationManifest(
            schema_version="1.0",
            manifest_id="alphalens_final_market_calculations",
            manifest_version="alphalens_final_market_calculations_v1",
            created_on=selected_config.created_on,
            corpus_id="alphalens_final_corpus",
            corpus_version="alphalens_final_corpus_v1",
            corpus_fingerprint=corpus_fingerprint,
            config_id=selected_config.config_id,
            config_version=selected_config.config_version,
            config_fingerprint=selected_config.fingerprint,
            provider="yahoo_finance_chart_api_offline_snapshot",
            calendar_code=selected_config.calendar_code,
            calculation_method=selected_config.calculation_method,
            company_symbols=tuple(
                sorted({value.calculation.company_symbol for value in ordered_requirements})
            ),
            benchmark_symbols=cast(
                tuple[Literal["XLF", "XLK", "XLP"], ...],
                tuple(
                    sorted(
                        {value.calculation.benchmark_symbol for value in ordered_requirements}
                    )
                ),
            ),
            raw_snapshot_sha256s=raw_hashes,
            records=tuple(records),
            runtime_network_access=False,
            production_approved=False,
            limitations=(
                "Yahoo adjusted-close history is frozen for reproducible offline Eval and may "
                "differ from later provider revisions.",
                "The baseline is the first common company/benchmark session on or after the "
                "Filing date; intraday publication timestamps are unavailable.",
                "This research calculation is not production market data or investment advice.",
            ),
        )
        if len(case_snapshot_hashes) != 35:
            raise FinalMarketBuildError(
                "market_case_snapshot_identity_conflict",
                "Final market Case snapshot identities must be unique.",
            )
        payload = canonical_final_market_calculation_bytes(manifest)
        _write_immutable(self._output_path, payload)
        self._verify_manifest(
            manifest,
            config=selected_config,
            corpus_fingerprint=corpus_fingerprint,
            requirements=ordered_requirements,
        )
        return self._result("FINAL_MARKET_BUILT", manifest)

    def _load_or_fetch_series(
        self,
        *,
        symbol: str,
        start_date: date,
        end_date_exclusive: date,
        config: FinalMarketConfig,
    ) -> _SeriesArtifact:
        source_url = _source_url(
            symbol=symbol,
            start_date=start_date,
            end_date_exclusive=end_date_exclusive,
            config=config,
        )
        request_id = build_final_market_request_id(
            config_fingerprint=config.fingerprint,
            symbol=symbol,
            start_date=start_date,
            end_date_exclusive=end_date_exclusive,
            source_url=source_url,
        )
        record_path = self._source_record_root / f"{request_id}.json"
        if record_path.is_file():
            record = parse_final_market_source_record_bytes(record_path.read_bytes())
            return self._verify_source_record(record, config=config)
        if record_path.exists():
            raise FinalMarketBuildError(
                "market_source_record_path_invalid",
                "Final market source record path is not a regular file.",
            )
        raw = self._client.get(
            source_url,
            timeout_seconds=config.timeout_seconds,
            maximum_bytes=config.max_response_bytes,
            user_agent=config.user_agent,
        )
        raw_sha256 = hashlib.sha256(raw).hexdigest()
        points = parse_yahoo_chart_response(
            raw,
            expected_symbol=symbol,
            start_date=start_date,
            end_date_exclusive=end_date_exclusive,
        )
        raw_path = self._raw_response_root / f"{raw_sha256}.json"
        _write_immutable(raw_path, raw)
        ordered_dates = tuple(sorted(points))
        source = FinalMarketSourceSnapshot(
            request_id=request_id,
            symbol=symbol,
            request_start_date=start_date,
            request_end_date_exclusive=end_date_exclusive,
            source_url=_HTTP_URL_ADAPTER.validate_python(source_url),
            raw_response_sha256=raw_sha256,
            raw_response_size_bytes=len(raw),
            first_session_date=ordered_dates[0],
            last_session_date=ordered_dates[-1],
            session_count=len(ordered_dates),
        )
        record = FinalMarketSourceRecord(
            schema_version="1.0",
            record_id="alphalens_final_market_source",
            config_version=config.config_version,
            config_fingerprint=config.fingerprint,
            source=source,
        )
        _write_immutable(record_path, canonical_final_market_source_record_bytes(record))
        return _SeriesArtifact(source=source, points=points)

    def _verify_source_record(
        self,
        record: FinalMarketSourceRecord,
        *,
        config: FinalMarketConfig,
    ) -> _SeriesArtifact:
        if (
            record.config_version != config.config_version
            or record.config_fingerprint != config.fingerprint
        ):
            raise FinalMarketBuildError(
                "market_source_config_conflict",
                "Final market source record conflicts with the frozen Config.",
            )
        source = record.source
        expected_url = _source_url(
            symbol=source.symbol,
            start_date=source.request_start_date,
            end_date_exclusive=source.request_end_date_exclusive,
            config=config,
        )
        if str(source.source_url) != expected_url:
            raise FinalMarketBuildError(
                "market_source_url_conflict",
                "Final market source URL conflicts with its request identity.",
            )
        raw_path = self._raw_response_root / f"{source.raw_response_sha256}.json"
        raw = _read_identity_file(
            raw_path,
            expected_sha256=source.raw_response_sha256,
            expected_size=source.raw_response_size_bytes,
        )
        points = parse_yahoo_chart_response(
            raw,
            expected_symbol=source.symbol,
            start_date=source.request_start_date,
            end_date_exclusive=source.request_end_date_exclusive,
        )
        ordered_dates = tuple(sorted(points))
        if (
            source.first_session_date != ordered_dates[0]
            or source.last_session_date != ordered_dates[-1]
            or source.session_count != len(ordered_dates)
        ):
            raise FinalMarketBuildError(
                "market_source_session_conflict",
                "Final market source session inventory drifted from raw bytes.",
            )
        return _SeriesArtifact(source=source, points=points)

    def _verify_manifest(
        self,
        manifest: FinalMarketCalculationManifest,
        *,
        config: FinalMarketConfig,
        corpus_fingerprint: str,
        requirements: tuple[FinalMarketRequirement, ...],
    ) -> None:
        if (
            manifest.created_on != config.created_on
            or manifest.corpus_fingerprint != corpus_fingerprint
            or manifest.config_id != config.config_id
            or manifest.config_version != config.config_version
            or manifest.config_fingerprint != config.fingerprint
            or manifest.calendar_code != config.calendar_code
            or manifest.calculation_method != config.calculation_method
        ):
            raise FinalMarketBuildError(
                "market_manifest_identity_conflict",
                "Final market Manifest conflicts with corpus or Config identity.",
            )
        expected_by_case = {value.case_id: value for value in requirements}
        actual_by_case = {value.case_id: value for value in manifest.records}
        if set(expected_by_case) != set(actual_by_case):
            raise FinalMarketBuildError(
                "market_manifest_case_conflict",
                "Final market Manifest does not cover the exact 35 Agent Cases.",
            )
        source_cache: dict[str, _SeriesArtifact] = {}
        raw_hashes: set[str] = set()
        snapshot_hashes: set[str] = set()
        for case_id in sorted(expected_by_case):
            requirement = expected_by_case[case_id]
            record = actual_by_case[case_id]
            _require_calculation_scope(record.calculation, requirement.calculation)
            snapshot_hash = record.calculation.market_snapshot_sha256
            if snapshot_hash is None or record.calculation.expected_value is None:
                raise FinalMarketBuildError(
                    "market_calculation_unresolved",
                    "Final market Manifest contains an unresolved calculation.",
                )
            snapshot_path = self._case_snapshot_root / f"{snapshot_hash}.json"
            snapshot_payload = _read_identity_file(
                snapshot_path,
                expected_sha256=snapshot_hash,
            )
            snapshot = parse_final_market_case_snapshot_bytes(snapshot_payload)
            if (
                snapshot.case_id != case_id
                or snapshot.config_version != config.config_version
                or snapshot.config_fingerprint != config.fingerprint
                or snapshot.excess_return != record.calculation.expected_value
            ):
                raise FinalMarketBuildError(
                    "market_case_snapshot_conflict",
                    f"Final market Case snapshot drifted for {case_id}.",
                )
            artifacts: list[_SeriesArtifact] = []
            for source in snapshot.sources:
                artifact = source_cache.get(source.request_id)
                if artifact is None:
                    record_path = self._source_record_root / f"{source.request_id}.json"
                    source_record = parse_final_market_source_record_bytes(
                        _read_regular_file(record_path)
                    )
                    artifact = self._verify_source_record(source_record, config=config)
                    source_cache[source.request_id] = artifact
                if artifact.source != source:
                    raise FinalMarketBuildError(
                        "market_case_source_conflict",
                        f"Final market Case source drifted for {case_id}.",
                    )
                raw_hashes.add(source.raw_response_sha256)
                artifacts.append(artifact)
            expected_snapshot = _build_case_snapshot(
                requirement,
                company_series=artifacts[0],
                benchmark_series=artifacts[1],
                config=config,
            )
            if snapshot != expected_snapshot:
                raise FinalMarketBuildError(
                    "market_case_recalculation_conflict",
                    f"Final market calculation no longer reproduces for {case_id}.",
                )
            snapshot_hashes.add(snapshot_hash)
        if tuple(sorted(raw_hashes)) != manifest.raw_snapshot_sha256s:
            raise FinalMarketBuildError(
                "market_raw_inventory_conflict",
                "Final market raw snapshot inventory conflicts with Case sources.",
            )
        if len(snapshot_hashes) != 35:
            raise FinalMarketBuildError(
                "market_case_snapshot_identity_conflict",
                "Final market Case snapshot identities are not unique.",
            )

    def _result(
        self,
        status: Literal["FINAL_MARKET_BUILT", "FINAL_MARKET_VERIFIED"],
        manifest: FinalMarketCalculationManifest,
    ) -> FinalMarketBuildResult:
        return FinalMarketBuildResult(
            status=status,
            output_path=self._output_path.relative_to(self._root).as_posix(),
            manifest_fingerprint=manifest.fingerprint,
            record_count=35,
            raw_snapshot_count=13,
            case_snapshot_count=35,
            company_count=10,
            benchmark_count=3,
            runtime_network_access=False,
            production_approved=False,
        )


def final_market_requirements(dataset: FinalGoldDataset) -> tuple[FinalMarketRequirement, ...]:
    requirements: list[FinalMarketRequirement] = []
    for case in dataset.cases:
        if case.category != "agent_market":
            continue
        calculation = case.expected_calculation
        if calculation is None:
            raise FinalMarketBuildError(
                "market_case_contract_missing",
                f"Agent Case {case.case_id} lacks a calculation contract.",
            )
        if calculation.expected_value is not None or calculation.market_snapshot_sha256 is not None:
            raise FinalMarketBuildError(
                "market_case_already_resolved",
                "M21 market acquisition must begin from unresolved deterministic contracts.",
            )
        requirements.append(
            FinalMarketRequirement(case_id=case.case_id, calculation=calculation)
        )
    if len(requirements) != 35:
        raise FinalMarketBuildError(
            "market_case_count_invalid",
            "Final Dataset must expose exactly 35 Agent/market Cases.",
        )
    return tuple(sorted(requirements, key=lambda value: value.case_id))


def market_calculation_mapping(
    manifest: FinalMarketCalculationManifest,
) -> dict[str, FinalExpectedCalculation]:
    return {value.case_id: value.calculation for value in manifest.records}


def load_final_market_config(path: Path) -> FinalMarketConfig:
    return parse_final_market_config_bytes(_read_regular_file(path))


def parse_final_market_config_bytes(payload: bytes) -> FinalMarketConfig:
    return _parse_canonical_model(
        payload,
        FinalMarketConfig,
        canonical_final_market_config_bytes,
        label="Final market Config",
    )


def canonical_final_market_config_bytes(config: FinalMarketConfig) -> bytes:
    return _canonical_json_bytes(config)


def parse_final_market_source_record_bytes(payload: bytes) -> FinalMarketSourceRecord:
    return _parse_canonical_model(
        payload,
        FinalMarketSourceRecord,
        canonical_final_market_source_record_bytes,
        label="Final market source record",
    )


def canonical_final_market_source_record_bytes(record: FinalMarketSourceRecord) -> bytes:
    return _canonical_json_bytes(record)


def parse_final_market_case_snapshot_bytes(payload: bytes) -> FinalMarketCaseSnapshot:
    return _parse_canonical_model(
        payload,
        FinalMarketCaseSnapshot,
        canonical_final_market_case_snapshot_bytes,
        label="Final market Case snapshot",
    )


def canonical_final_market_case_snapshot_bytes(snapshot: FinalMarketCaseSnapshot) -> bytes:
    return _canonical_json_bytes(snapshot)


def build_final_market_request_id(
    *,
    config_fingerprint: str,
    symbol: str,
    start_date: date,
    end_date_exclusive: date,
    source_url: str,
) -> str:
    payload = {
        "config_fingerprint": config_fingerprint,
        "end_date_exclusive": end_date_exclusive.isoformat(),
        "source_url": source_url,
        "start_date": start_date.isoformat(),
        "symbol": symbol,
    }
    return hashlib.sha256(_canonical_plain_json_bytes(payload)).hexdigest()


def parse_yahoo_chart_response(
    payload: bytes,
    *,
    expected_symbol: str,
    start_date: date,
    end_date_exclusive: date,
) -> dict[date, float]:
    try:
        decoded: object = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FinalMarketBuildError(
            "market_source_json_invalid",
            "Yahoo Chart API response is not valid UTF-8 JSON.",
        ) from error
    root = _as_mapping(decoded, "Yahoo response")
    chart = _require_mapping(root, "chart")
    if chart.get("error") is not None:
        raise FinalMarketBuildError(
            "market_source_provider_error",
            "Yahoo Chart API returned a provider error object.",
        )
    results = _require_sequence(chart, "result")
    if len(results) != 1:
        raise FinalMarketBuildError(
            "market_source_result_invalid",
            "Yahoo Chart API must return exactly one result.",
        )
    result = _as_mapping(results[0], "Yahoo result")
    meta = _require_mapping(result, "meta")
    symbol = _require_string(meta, "symbol")
    if symbol.upper() != expected_symbol:
        raise FinalMarketBuildError(
            "market_source_symbol_conflict",
            "Yahoo Chart API returned a different symbol.",
        )
    timestamps = _require_sequence(result, "timestamp")
    indicators = _require_mapping(result, "indicators")
    adjusted_groups = _require_sequence(indicators, "adjclose")
    if len(adjusted_groups) != 1:
        raise FinalMarketBuildError(
            "market_source_adjusted_close_invalid",
            "Yahoo Chart API must return exactly one adjusted-close group.",
        )
    adjusted = _require_sequence(
        _as_mapping(adjusted_groups[0], "Yahoo adjusted-close group"),
        "adjclose",
    )
    if len(timestamps) != len(adjusted):
        raise FinalMarketBuildError(
            "market_source_parallel_array_mismatch",
            "Yahoo timestamps and adjusted-close arrays have different lengths.",
        )
    points: dict[date, float] = {}
    for raw_timestamp, raw_value in zip(timestamps, adjusted, strict=True):
        if raw_value is None:
            continue
        if (
            not isinstance(raw_timestamp, int)
            or isinstance(raw_timestamp, bool)
            or not isinstance(raw_value, (int, float))
            or isinstance(raw_value, bool)
        ):
            raise FinalMarketBuildError(
                "market_source_point_invalid",
                "Yahoo market point has an invalid timestamp or adjusted close.",
            )
        value = round(float(raw_value), 6)
        if not math.isfinite(value) or value <= 0:
            raise FinalMarketBuildError(
                "market_source_price_invalid",
                "Yahoo adjusted close must be finite and positive.",
            )
        session_date = datetime.fromtimestamp(raw_timestamp, UTC).date()
        if not start_date <= session_date < end_date_exclusive:
            raise FinalMarketBuildError(
                "market_source_date_out_of_range",
                "Yahoo market point falls outside the frozen request range.",
            )
        existing = points.get(session_date)
        if existing is not None and existing != value:
            raise FinalMarketBuildError(
                "market_source_duplicate_conflict",
                "Yahoo response contains conflicting values for one session.",
            )
        points[session_date] = value
    if len(points) < 2:
        raise FinalMarketBuildError(
            "market_source_sessions_missing",
            "Yahoo Chart API returned too few valid sessions.",
        )
    return points


def _validate_requirements(
    requirements: Sequence[FinalMarketRequirement],
    config: FinalMarketConfig,
) -> tuple[FinalMarketRequirement, ...]:
    ordered = tuple(sorted(requirements, key=lambda value: value.case_id))
    if len(ordered) != 35 or len({value.case_id for value in ordered}) != 35:
        raise FinalMarketBuildError(
            "market_case_count_invalid",
            "M21 market build requires 35 unique Agent Case contracts.",
        )
    if any(value.case_id != value.case_id.strip() for value in ordered):
        raise FinalMarketBuildError(
            "market_case_id_invalid",
            "M21 market Case IDs must be trimmed.",
        )
    company_symbols = {value.calculation.company_symbol for value in ordered}
    benchmark_symbols = {value.calculation.benchmark_symbol for value in ordered}
    if len(company_symbols) != 10 or benchmark_symbols != {"XLK", "XLF", "XLP"}:
        raise FinalMarketBuildError(
            "market_scope_coverage_invalid",
            "M21 market Cases must cover all 10 SEC companies and three industry benchmarks.",
        )
    for requirement in ordered:
        calculation = requirement.calculation
        if (
            calculation.calculation_kind != "excess_return"
            or calculation.event_window_sessions > config.maximum_event_window_sessions
            or calculation.expected_value is not None
            or calculation.market_snapshot_sha256 is not None
        ):
            raise FinalMarketBuildError(
                "market_case_contract_invalid",
                "M21 market Case contract is resolved or outside the frozen calculation scope.",
            )
    return ordered


def _source_requests(
    requirements: Sequence[FinalMarketRequirement],
    config: FinalMarketConfig,
) -> tuple[tuple[str, date, date], ...]:
    ranges: dict[str, tuple[date, date]] = {}
    for requirement in requirements:
        calculation = requirement.calculation
        end_date = calculation.event_date + timedelta(days=config.request_end_padding_days)
        for symbol in (calculation.company_symbol, calculation.benchmark_symbol):
            existing = ranges.get(symbol)
            if existing is None:
                ranges[symbol] = (calculation.event_date, end_date)
            else:
                ranges[symbol] = (
                    min(existing[0], calculation.event_date),
                    max(existing[1], end_date),
                )
    if len(ranges) != 13:
        raise FinalMarketBuildError(
            "market_source_request_count_invalid",
            "M21 market scope must resolve to 10 equities and three benchmarks.",
        )
    return tuple((symbol, *ranges[symbol]) for symbol in sorted(ranges))


def _source_url(
    *,
    symbol: str,
    start_date: date,
    end_date_exclusive: date,
    config: FinalMarketConfig,
) -> str:
    if not symbol or symbol != symbol.strip().upper():
        raise FinalMarketBuildError(
            "market_symbol_invalid",
            "Final market symbols must be uppercase and trimmed.",
        )
    path = config.endpoint_path_template.format(symbol=symbol)
    query = urllib.parse.urlencode(
        {
            "period1": _epoch(start_date),
            "period2": _epoch(end_date_exclusive),
            "interval": "1d",
            "events": "history",
            "includeAdjustedClose": "true",
        }
    )
    return f"https://{config.provider_host}{path}?{query}"


def _build_case_snapshot(
    requirement: FinalMarketRequirement,
    *,
    company_series: _SeriesArtifact,
    benchmark_series: _SeriesArtifact,
    config: FinalMarketConfig,
) -> FinalMarketCaseSnapshot:
    calculation = requirement.calculation
    if (
        company_series.source.symbol != calculation.company_symbol
        or benchmark_series.source.symbol != calculation.benchmark_symbol
    ):
        raise FinalMarketBuildError(
            "market_case_source_symbol_conflict",
            "Final market source symbols conflict with the Case contract.",
        )
    common_dates = tuple(
        value
        for value in sorted(set(company_series.points) & set(benchmark_series.points))
        if value >= calculation.event_date
    )
    required_points = calculation.event_window_sessions + 1
    if len(common_dates) < required_points:
        raise FinalMarketBuildError(
            "market_sessions_insufficient",
            f"Final market Case {requirement.case_id} lacks {required_points} aligned sessions.",
        )
    selected_dates = common_dates[:required_points]
    points = tuple(
        FinalMarketAlignedPoint(
            session_date=session_date,
            company_adjusted_close=company_series.points[session_date],
            benchmark_adjusted_close=benchmark_series.points[session_date],
        )
        for session_date in selected_dates
    )
    first = points[0]
    last = points[-1]
    company_return = _return_value(last.company_adjusted_close, first.company_adjusted_close)
    benchmark_return = _return_value(
        last.benchmark_adjusted_close,
        first.benchmark_adjusted_close,
    )
    return FinalMarketCaseSnapshot(
        schema_version="1.0",
        snapshot_id="alphalens_final_market_case",
        snapshot_version="alphalens_final_market_case_v1",
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        case_id=requirement.case_id,
        company_symbol=calculation.company_symbol,
        benchmark_symbol=cast(
            Literal["XLK", "XLF", "XLP"],
            calculation.benchmark_symbol,
        ),
        calendar_code=config.calendar_code,
        event_date=calculation.event_date,
        event_window_sessions=calculation.event_window_sessions,
        calculation_kind="excess_return",
        calculation_method=config.calculation_method,
        price_field="adjusted_close",
        sources=(company_series.source, benchmark_series.source),
        aligned_points=points,
        baseline_date=first.session_date,
        ending_date=last.session_date,
        company_start_price=first.company_adjusted_close,
        company_end_price=last.company_adjusted_close,
        benchmark_start_price=first.benchmark_adjusted_close,
        benchmark_end_price=last.benchmark_adjusted_close,
        company_return=company_return,
        benchmark_return=benchmark_return,
        excess_return=_rounded(company_return - benchmark_return, 10),
        formula=_FORMULA,
        runtime_network_access=False,
        production_approved=False,
    )


def _require_calculation_scope(
    resolved: FinalExpectedCalculation,
    expected: FinalExpectedCalculation,
) -> None:
    if (
        resolved.company_symbol != expected.company_symbol
        or resolved.benchmark_symbol != expected.benchmark_symbol
        or resolved.event_date != expected.event_date
        or resolved.event_window_sessions != expected.event_window_sessions
        or resolved.calculation_kind != expected.calculation_kind
        or resolved.value_tolerance != expected.value_tolerance
    ):
        raise FinalMarketBuildError(
            "market_calculation_scope_conflict",
            "Resolved final market calculation conflicts with its Case contract.",
        )


def _return_value(end_price: float, start_price: float) -> float:
    return _rounded(end_price / start_price - 1, 10)


def _rounded(value: float, digits: int) -> float:
    rounded = round(value, digits)
    return 0.0 if rounded == 0 else rounded


def _epoch(value: date) -> int:
    return int(datetime(value.year, value.month, value.day, tzinfo=UTC).timestamp())


def _require_mapping(value: Mapping[str, object], key: str) -> Mapping[str, object]:
    return _as_mapping(value.get(key), key)


def _as_mapping(value: object, label: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise FinalMarketBuildError(
            "market_source_schema_invalid",
            f"{label} must be an object.",
        )
    return cast(Mapping[str, object], value)


def _require_sequence(value: Mapping[str, object], key: str) -> Sequence[object]:
    nested = value.get(key)
    if not isinstance(nested, Sequence) or isinstance(nested, (str, bytes, bytearray)):
        raise FinalMarketBuildError(
            "market_source_schema_invalid",
            f"{key} must be an array.",
        )
    return cast(Sequence[object], nested)


def _require_string(value: Mapping[str, object], key: str) -> str:
    nested = value.get(key)
    if not isinstance(nested, str) or not nested:
        raise FinalMarketBuildError(
            "market_source_schema_invalid",
            f"{key} must be non-empty text.",
        )
    return nested


def _parse_canonical_model[ModelT: BaseModel](
    payload: bytes,
    model_type: type[ModelT],
    serializer: Any,
    *,
    label: str,
) -> ModelT:
    try:
        model = model_type.model_validate_json(payload)
    except ValidationError as error:
        raise FinalMarketBuildError(
            "market_artifact_schema_invalid",
            f"{label} does not satisfy schema 1.0.",
        ) from error
    if serializer(model) != payload:
        raise FinalMarketBuildError(
            "market_artifact_not_canonical",
            f"{label} bytes are not canonical.",
        )
    return model


def _canonical_json_bytes(model: BaseModel) -> bytes:
    return _canonical_plain_json_bytes(model.model_dump(mode="json"))


def _canonical_plain_json_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _write_immutable(path: Path, payload: bytes) -> None:
    if path.is_file():
        if path.read_bytes() != payload:
            raise FinalMarketBuildError(
                "market_immutable_artifact_conflict",
                f"Existing final market artifact conflicts at {path}.",
            )
        return
    if path.exists():
        raise FinalMarketBuildError(
            "market_immutable_artifact_conflict",
            f"Final market artifact path is not a regular file: {path}.",
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("xb") as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)


def _read_identity_file(
    path: Path,
    *,
    expected_sha256: str,
    expected_size: int | None = None,
) -> bytes:
    payload = _read_regular_file(path)
    if expected_size is not None and len(payload) != expected_size:
        raise FinalMarketBuildError(
            "market_artifact_size_conflict",
            f"Final market artifact size conflicts at {path}.",
        )
    if hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise FinalMarketBuildError(
            "market_artifact_hash_conflict",
            f"Final market artifact SHA-256 conflicts at {path}.",
        )
    return payload


def _read_regular_file(path: Path) -> bytes:
    if not path.is_file():
        raise FinalMarketBuildError(
            "market_artifact_missing",
            f"Required final market artifact is missing: {path}.",
        )
    return path.read_bytes()


def _require_within_root(path: Path, root: Path) -> None:
    try:
        path.relative_to(root)
    except ValueError as error:
        raise FinalMarketBuildError(
            "market_path_outside_repository",
            "Final market paths must remain inside the repository root.",
        ) from error
