"""M18 structured research controls and normalized QueryBundle contracts."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from alphalens_core.documents.models import SHA256_PATTERN

CompanyCode = Literal["AAPL", "NVDA"]
DocumentType = Literal["10-K", "10-Q"]
EventType = Literal["share_repurchase"]
BenchmarkSymbol = Literal["SPY", "XLK", "SOXX"]


class ResearchControlsModel(BaseModel):
    """Immutable strict base for M18 research-control artifacts."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class ResearchControlsUpstream(ResearchControlsModel):
    agent_config_version: Literal["single-agent-tools-v1"]
    agent_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    controlled_retrieval_config_version: Literal[
        "controlled-online-retrieval-v1"
    ]
    controlled_retrieval_config_fingerprint: str = Field(
        pattern=SHA256_PATTERN
    )


class CompanyBenchmarkPolicy(ResearchControlsModel):
    company_code: CompanyCode
    allowed_benchmarks: tuple[BenchmarkSymbol, ...] = Field(min_length=2)
    default_benchmark: BenchmarkSymbol
    industry_benchmark: BenchmarkSymbol

    @model_validator(mode="after")
    def validate_benchmarks(self) -> CompanyBenchmarkPolicy:
        if len(self.allowed_benchmarks) != len(set(self.allowed_benchmarks)):
            raise ValueError("company benchmark choices must be unique")
        if self.default_benchmark not in self.allowed_benchmarks:
            raise ValueError("default benchmark must be allowlisted")
        if self.industry_benchmark not in self.allowed_benchmarks:
            raise ValueError("industry benchmark must be allowlisted")
        return self


class StructuredFilterPolicy(ResearchControlsModel):
    allowed_company_codes: tuple[CompanyCode, ...] = Field(
        min_length=2,
        max_length=2,
    )
    allowed_event_types: tuple[EventType, ...] = Field(
        min_length=1,
        max_length=1,
    )
    allowed_document_types: tuple[DocumentType, ...] = Field(
        min_length=2,
        max_length=2,
    )
    minimum_date: date
    maximum_date: date
    maximum_date_span_days: int = Field(ge=1, le=3_000)
    default_window_sessions: int = Field(ge=1, le=20)
    preset_window_sessions: tuple[int, ...] = Field(min_length=3, max_length=3)
    custom_window_minimum: int = Field(ge=1, le=20)
    custom_window_maximum: int = Field(ge=1, le=20)
    company_benchmarks: tuple[CompanyBenchmarkPolicy, ...] = Field(
        min_length=2,
        max_length=2,
    )

    @model_validator(mode="after")
    def validate_filters(self) -> StructuredFilterPolicy:
        if self.minimum_date > self.maximum_date:
            raise ValueError("research-control date boundary is reversed")
        if self.allowed_company_codes != ("AAPL", "NVDA"):
            raise ValueError("M18 company order must remain AAPL/NVDA")
        if self.allowed_event_types != ("share_repurchase",):
            raise ValueError("M18 event type must remain share_repurchase")
        if self.allowed_document_types != ("10-K", "10-Q"):
            raise ValueError("M18 document type order must remain 10-K/10-Q")
        if self.preset_window_sessions != (5, 10, 20):
            raise ValueError("M18 preset windows must be 5/10/20")
        if not (
            self.custom_window_minimum
            <= self.default_window_sessions
            <= self.custom_window_maximum
        ):
            raise ValueError("default window is outside the custom boundary")
        if self.custom_window_maximum != 20:
            raise ValueError("M18 custom event window maximum must be 20")
        companies = tuple(item.company_code for item in self.company_benchmarks)
        if companies != self.allowed_company_codes:
            raise ValueError("benchmark policy must cover companies in order")
        return self

    def benchmark_policy(self, company_code: CompanyCode) -> CompanyBenchmarkPolicy:
        for policy in self.company_benchmarks:
            if policy.company_code == company_code:
                return policy
        raise ValueError(f"no benchmark policy for {company_code}")


class MarketSqlPolicy(ResearchControlsModel):
    dataset_id: Literal["market_daily_sql_foundation"]
    dataset_version: Literal["market_daily_sql_foundation_v1"]
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    query_template_id: Literal["aligned_adjusted_close_window_v1"]
    reader_role: Literal["alphalens_market_reader"]
    allowed_tables: tuple[
        Literal[
            "market_datasets",
            "market_instruments",
            "market_sessions",
            "market_daily_prices",
            "market_event_documents",
        ],
        ...,
    ] = Field(min_length=5, max_length=5)
    allowed_columns: tuple[str, ...] = Field(min_length=8, max_length=32)
    statement_timeout_milliseconds: int = Field(ge=100, le=5_000)
    row_limit: int = Field(ge=25, le=128)
    maximum_calendar_span_days: int = Field(ge=30, le=120)
    price_field: Literal["adjusted_close"]
    missing_session_policy: Literal[
        "inner_join_aligned_sessions_only_v1"
    ]
    transaction_mode: Literal["read_only"]

    @model_validator(mode="after")
    def validate_sql_policy(self) -> MarketSqlPolicy:
        if len(self.allowed_tables) != len(set(self.allowed_tables)):
            raise ValueError("market SQL table allowlist contains duplicates")
        if len(self.allowed_columns) != len(set(self.allowed_columns)):
            raise ValueError("market SQL column allowlist contains duplicates")
        if any(
            not value or value != value.strip().lower()
            for value in self.allowed_columns
        ):
            raise ValueError("market SQL columns must be normalized")
        return self


class MarketChartPolicy(ResearchControlsModel):
    default_metric: Literal["excess_return"]
    metrics: tuple[
        Literal["price", "cumulative_return", "excess_return"], ...
    ] = Field(min_length=3, max_length=3)
    server_computed_series: Literal[True]
    browser_calculation_allowed: Literal[False]
    data_zoom_enabled: Literal[True]


class ResearchControlsConfig(ResearchControlsModel):
    schema_version: Literal["1.0"]
    config_version: Literal["research-controls-sql-market-v1"]
    upstream: ResearchControlsUpstream
    filters: StructuredFilterPolicy
    market_sql: MarketSqlPolicy
    chart: MarketChartPolicy
    limitations: tuple[str, ...] = Field(min_length=1)

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_research_controls_bytes(self)).hexdigest()


class NormalizedQueryBundle(ResearchControlsModel):
    schema_version: Literal["1.0"]
    config_version: Literal["research-controls-sql-market-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    raw_query: str = Field(min_length=1, max_length=2_000)
    company_code: CompanyCode | None
    date_from: date | None
    date_to: date | None
    as_of: date | None
    event_types: tuple[EventType, ...]
    document_types: tuple[DocumentType, ...]
    benchmark: BenchmarkSymbol | None
    window_sessions: int | None = Field(default=None, ge=1, le=20)
    route: Literal[
        "text_rag",
        "temporal_rag",
        "agentic_mixed",
        "multimodal",
    ]
    metadata_filter: dict[str, JsonValue]
    field_sources: dict[str, Literal["query", "filter", "default", "router"]]
    warnings: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_bundle(self) -> NormalizedQueryBundle:
        if (
            self.date_from is not None
            and self.date_to is not None
            and self.date_from > self.date_to
        ):
            raise ValueError("normalized QueryBundle date range is reversed")
        if self.as_of is not None:
            if self.date_from is not None and self.as_of < self.date_from:
                raise ValueError("QueryBundle As-Of precedes dateFrom")
            if self.date_to is not None and self.as_of > self.date_to:
                raise ValueError("QueryBundle As-Of follows dateTo")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_query_bundle_bytes(self)).hexdigest()


def canonical_research_controls_bytes(value: ResearchControlsConfig) -> bytes:
    return _canonical_bytes(value.model_dump(mode="json"))


def canonical_query_bundle_bytes(value: NormalizedQueryBundle) -> bytes:
    return _canonical_bytes(value.model_dump(mode="json"))


def load_research_controls_config(path: Path) -> ResearchControlsConfig:
    return ResearchControlsConfig.model_validate_json(path.read_text(encoding="utf-8"))


def _canonical_bytes(value: dict[str, JsonValue]) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


__all__ = [
    "BenchmarkSymbol",
    "CompanyBenchmarkPolicy",
    "CompanyCode",
    "DocumentType",
    "EventType",
    "MarketChartPolicy",
    "MarketSqlPolicy",
    "NormalizedQueryBundle",
    "ResearchControlsConfig",
    "ResearchControlsUpstream",
    "StructuredFilterPolicy",
    "canonical_query_bundle_bytes",
    "canonical_research_controls_bytes",
    "load_research_controls_config",
]
