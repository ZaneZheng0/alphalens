"""Strict immutable contracts for the M18 PostgreSQL market seed."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from alphalens_core.agent.controls import BenchmarkSymbol, CompanyCode
from alphalens_core.documents.models import DOCUMENT_ID_PATTERN, SHA256_PATTERN


class MarketSeedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class MarketSeedProvider(MarketSeedModel):
    name: Literal["Yahoo Finance Chart API"]
    normalization: Literal[
        "utc_session_date_and_adjusted_close_rounded_6dp_v1"
    ]
    raw_responses_committed: Literal[False]


class MarketSeedInstrument(MarketSeedModel):
    symbol: Literal["AAPL", "NVDA", "SPY", "XLK", "SOXX"]
    display_name: str = Field(min_length=3, max_length=160)
    instrument_type: Literal[
        "EQUITY",
        "MARKET_BENCHMARK",
        "INDUSTRY_BENCHMARK",
    ]
    company_code: CompanyCode | None
    currency: Literal["USD"]
    calendar_code: Literal["XNYS"]

    @model_validator(mode="after")
    def validate_company(self) -> MarketSeedInstrument:
        if self.instrument_type == "EQUITY":
            if self.company_code != self.symbol:
                raise ValueError("equity instrument must bind its company code")
        elif self.company_code is not None:
            raise ValueError("benchmark instrument cannot bind a company code")
        return self


class MarketSeedSource(MarketSeedModel):
    source_id: str = Field(pattern=r"^yahoo_[a-z0-9_]+_[0-9a-f]{12}$")
    symbol: Literal["AAPL", "NVDA", "SPY", "XLK", "SOXX"]
    start_date: date
    end_date: date
    source_url: str = Field(pattern=r"^https://query1\.finance\.yahoo\.com/")
    source_response_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_range(self) -> MarketSeedSource:
        if self.end_date < self.start_date:
            raise ValueError("market source range is reversed")
        return self


class MarketSeedSession(MarketSeedModel):
    calendar_code: Literal["XNYS"]
    session_date: date
    is_trading_day: Literal[True]


class MarketSeedPrice(MarketSeedModel):
    symbol: Literal["AAPL", "NVDA", "SPY", "XLK", "SOXX"]
    session_date: date
    adjusted_close: float = Field(gt=0)
    source_id: str

    @model_validator(mode="after")
    def validate_price(self) -> MarketSeedPrice:
        if not math.isfinite(self.adjusted_close):
            raise ValueError("market seed price must be finite")
        if round(self.adjusted_close, 6) != self.adjusted_close:
            raise ValueError("market seed price must be rounded to six decimals")
        return self


class MarketSeedEventDocument(MarketSeedModel):
    event_id: str = Field(pattern=r"^[a-z0-9_]+$")
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: CompanyCode
    published_date: date
    default_benchmark: Literal["SPY"]
    industry_benchmark: Literal["XLK", "SOXX"]

    @model_validator(mode="after")
    def validate_benchmark(self) -> MarketSeedEventDocument:
        expected = "XLK" if self.company_code == "AAPL" else "SOXX"
        if self.industry_benchmark != expected:
            raise ValueError("industry benchmark does not match company policy")
        return self


class MarketSeedBoundaries(MarketSeedModel):
    runtime_network_access: Literal[False]
    price_field: Literal["adjusted_close"]
    event_return_method: Literal["close_to_close_after_publication_v1"]
    intraday_publication_timestamp_available: Literal[False]
    production_market_data: Literal[False]
    investment_advice: Literal[False]


class MarketSqlSeed(MarketSeedModel):
    schema_version: Literal["1.0"]
    dataset_id: Literal["market_daily_sql_foundation"]
    dataset_version: Literal["market_daily_sql_foundation_v1"]
    frozen_on: date
    provider: MarketSeedProvider
    instruments: tuple[MarketSeedInstrument, ...] = Field(
        min_length=5,
        max_length=5,
    )
    sources: tuple[MarketSeedSource, ...] = Field(min_length=6)
    sessions: tuple[MarketSeedSession, ...] = Field(min_length=40)
    prices: tuple[MarketSeedPrice, ...] = Field(min_length=150)
    supported_event_documents: tuple[MarketSeedEventDocument, ...] = Field(
        min_length=2,
        max_length=2,
    )
    boundaries: MarketSeedBoundaries
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_seed(self) -> MarketSqlSeed:
        symbols = tuple(item.symbol for item in self.instruments)
        if symbols != ("AAPL", "NVDA", "SPY", "SOXX", "XLK"):
            raise ValueError("M18 instrument order drifted")
        source_ids = tuple(item.source_id for item in self.sources)
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("market seed source IDs must be unique")
        session_dates = tuple(item.session_date for item in self.sessions)
        if session_dates != tuple(sorted(session_dates)):
            raise ValueError("market sessions must be ordered")
        if len(session_dates) != len(set(session_dates)):
            raise ValueError("market sessions must be unique")
        prices_by_key: dict[tuple[str, date], MarketSeedPrice] = {}
        sources = {item.source_id: item for item in self.sources}
        for price in self.prices:
            key = (price.symbol, price.session_date)
            if key in prices_by_key:
                raise ValueError("market seed price identity is duplicated")
            source = sources.get(price.source_id)
            if (
                source is None
                or source.symbol != price.symbol
                or price.session_date < source.start_date
                or price.session_date > source.end_date
            ):
                raise ValueError("market seed price source identity is invalid")
            if price.session_date not in set(session_dates):
                raise ValueError("market seed price lacks a calendar session")
            prices_by_key[key] = price
        documents = tuple(
            item.document_id for item in self.supported_event_documents
        )
        if len(documents) != len(set(documents)):
            raise ValueError("market event document IDs must be unique")
        for event in self.supported_event_documents:
            for symbol in (
                event.company_code,
                event.default_benchmark,
                event.industry_benchmark,
            ):
                post_dates = tuple(
                    session_date
                    for candidate_symbol, session_date in prices_by_key
                    if candidate_symbol == symbol
                    and session_date > event.published_date
                )
                if len(post_dates) < 20:
                    raise ValueError(
                        "market event seed has fewer than 20 post sessions"
                    )
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_market_sql_seed_bytes(self)).hexdigest()

    def event_document(
        self,
        *,
        document_id: str,
        company_code: CompanyCode,
    ) -> MarketSeedEventDocument:
        for item in self.supported_event_documents:
            if item.document_id == document_id and item.company_code == company_code:
                return item
        raise ValueError("document is outside the M18 SQL market seed")

    def allowed_benchmarks(self, company_code: CompanyCode) -> tuple[BenchmarkSymbol, ...]:
        event = next(
            item
            for item in self.supported_event_documents
            if item.company_code == company_code
        )
        return (event.default_benchmark, event.industry_benchmark)


def canonical_market_sql_seed_bytes(value: MarketSqlSeed) -> bytes:
    payload: dict[str, JsonValue] = value.model_dump(mode="json")
    return (
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def load_market_sql_seed(path: Path) -> MarketSqlSeed:
    return MarketSqlSeed.model_validate_json(path.read_text(encoding="utf-8"))


__all__ = [
    "MarketSeedBoundaries",
    "MarketSeedEventDocument",
    "MarketSeedInstrument",
    "MarketSeedPrice",
    "MarketSeedProvider",
    "MarketSeedSession",
    "MarketSeedSource",
    "MarketSqlSeed",
    "canonical_market_sql_seed_bytes",
    "load_market_sql_seed",
]
