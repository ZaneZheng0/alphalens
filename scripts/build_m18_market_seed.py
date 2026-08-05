"""Build the immutable M18 PostgreSQL market seed from public Yahoo responses."""

from __future__ import annotations

import argparse
import hashlib
import json
import urllib.request
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_OUTPUT = _ROOT / "data" / "market" / "market-daily-sql-foundation-v1.json"
_USER_AGENT = "AlphaLens/0.1 reproducible-public-market-seed"

_EVENT_WINDOWS = (
    {
        "event_id": "nvda_fy2025_q2_filing_event",
        "document_id": "document_nvidia_fy2025_q2_10q",
        "company_code": "NVDA",
        "published_date": "2024-08-28",
        "start_date": "2024-08-19",
        "end_date_exclusive": "2024-10-05",
        "default_benchmark": "SPY",
        "industry_benchmark": "SOXX",
    },
    {
        "event_id": "aapl_fy2025_q2_filing_event",
        "document_id": "document_apple_2025_q2_10q",
        "company_code": "AAPL",
        "published_date": "2025-05-02",
        "start_date": "2025-04-21",
        "end_date_exclusive": "2025-06-21",
        "default_benchmark": "SPY",
        "industry_benchmark": "XLK",
    },
)

_INSTRUMENTS = (
    {
        "symbol": "AAPL",
        "display_name": "Apple Inc.",
        "instrument_type": "EQUITY",
        "company_code": "AAPL",
        "currency": "USD",
        "calendar_code": "XNYS",
    },
    {
        "symbol": "NVDA",
        "display_name": "NVIDIA Corporation",
        "instrument_type": "EQUITY",
        "company_code": "NVDA",
        "currency": "USD",
        "calendar_code": "XNYS",
    },
    {
        "symbol": "SPY",
        "display_name": "SPDR S&P 500 ETF Trust",
        "instrument_type": "MARKET_BENCHMARK",
        "company_code": None,
        "currency": "USD",
        "calendar_code": "XNYS",
    },
    {
        "symbol": "SOXX",
        "display_name": "iShares Semiconductor ETF",
        "instrument_type": "INDUSTRY_BENCHMARK",
        "company_code": None,
        "currency": "USD",
        "calendar_code": "XNYS",
    },
    {
        "symbol": "XLK",
        "display_name": "Technology Select Sector SPDR Fund",
        "instrument_type": "INDUSTRY_BENCHMARK",
        "company_code": None,
        "currency": "USD",
        "calendar_code": "XNYS",
    },
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    arguments = parser.parse_args()
    seed = _build_seed()
    payload = _canonical_bytes(seed)
    fingerprint = hashlib.sha256(payload).hexdigest()
    if arguments.write:
        _OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        _OUTPUT.write_bytes(payload)
    print(
        json.dumps(
            {
                "status": "WRITTEN" if arguments.write else "BUILT",
                "path": str(_OUTPUT.relative_to(_ROOT)),
                "dataset_fingerprint": fingerprint,
                "instrument_count": len(seed["instruments"]),
                "source_count": len(seed["sources"]),
                "price_count": len(seed["prices"]),
                "session_count": len(seed["sessions"]),
            },
            indent=2,
        )
    )


def _build_seed() -> dict[str, Any]:
    sources: list[dict[str, Any]] = []
    prices_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    session_dates: set[str] = set()
    requests: list[tuple[str, str, str]] = []
    for event in _EVENT_WINDOWS:
        symbols = (
            event["company_code"],
            event["default_benchmark"],
            event["industry_benchmark"],
        )
        requests.extend(
            (symbol, event["start_date"], event["end_date_exclusive"])
            for symbol in symbols
        )
    for symbol, start_date, end_date_exclusive in requests:
        source, points = _fetch_series(
            symbol,
            start_date=start_date,
            end_date_exclusive=end_date_exclusive,
        )
        sources.append(source)
        for point in points:
            key = (symbol, point["session_date"])
            existing = prices_by_key.get(key)
            if existing is not None and existing["adjusted_close"] != point["adjusted_close"]:
                raise RuntimeError(f"overlapping Yahoo responses disagree for {key}")
            prices_by_key[key] = {
                "symbol": symbol,
                "session_date": point["session_date"],
                "adjusted_close": point["adjusted_close"],
                "source_id": source["source_id"],
            }
            session_dates.add(point["session_date"])
    return {
        "schema_version": "1.0",
        "dataset_id": "market_daily_sql_foundation",
        "dataset_version": "market_daily_sql_foundation_v1",
        "frozen_on": "2026-08-05",
        "provider": {
            "name": "Yahoo Finance Chart API",
            "normalization": "utc_session_date_and_adjusted_close_rounded_6dp_v1",
            "raw_responses_committed": False,
        },
        "instruments": list(_INSTRUMENTS),
        "sources": sorted(sources, key=lambda item: item["source_id"]),
        "sessions": [
            {
                "calendar_code": "XNYS",
                "session_date": session_date,
                "is_trading_day": True,
            }
            for session_date in sorted(session_dates)
        ],
        "prices": [prices_by_key[key] for key in sorted(prices_by_key)],
        "supported_event_documents": [
            {
                "event_id": event["event_id"],
                "document_id": event["document_id"],
                "company_code": event["company_code"],
                "published_date": event["published_date"],
                "default_benchmark": event["default_benchmark"],
                "industry_benchmark": event["industry_benchmark"],
            }
            for event in _EVENT_WINDOWS
        ],
        "boundaries": {
            "runtime_network_access": False,
            "price_field": "adjusted_close",
            "event_return_method": "close_to_close_after_publication_v1",
            "intraday_publication_timestamp_available": False,
            "production_market_data": False,
            "investment_advice": False,
        },
        "limitations": [
            "This is an immutable offline research seed, not a live market-data service.",
            "The seed covers two accepted Filing events and three bounded benchmark choices only.",
            "Yahoo adjusted-close history may be revised by the provider; "
            "committed normalized bytes remain the accepted M18 identity.",
        ],
    }


def _fetch_series(
    symbol: str,
    *,
    start_date: str,
    end_date_exclusive: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    start = _epoch(start_date)
    end = _epoch(end_date_exclusive)
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{symbol}?period1={start}&period2={end}&interval=1d"
        "&events=history&includeAdjustedClose=true"
    )
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read()
    payload = json.loads(raw)
    result = payload["chart"]["result"][0]
    timestamps = result["timestamp"]
    adjusted = result["indicators"]["adjclose"][0]["adjclose"]
    points = []
    for timestamp, value in zip(timestamps, adjusted, strict=True):
        if value is None:
            continue
        points.append(
            {
                "session_date": datetime.fromtimestamp(timestamp, UTC).date().isoformat(),
                "adjusted_close": round(float(value), 6),
            }
        )
    if len(points) < 25:
        raise RuntimeError(f"Yahoo returned too few sessions for {symbol}: {len(points)}")
    source_hash = hashlib.sha256(raw).hexdigest()
    source_id = (
        f"yahoo_{symbol.lower()}_{start_date.replace('-', '')}_"
        f"{end_date_exclusive.replace('-', '')}_{source_hash[:12]}"
    )
    return (
        {
            "source_id": source_id,
            "symbol": symbol,
            "start_date": points[0]["session_date"],
            "end_date": points[-1]["session_date"],
            "source_url": url,
            "source_response_sha256": source_hash,
        },
        points,
    )


def _epoch(value: str) -> int:
    parsed = date.fromisoformat(value)
    return int(datetime(parsed.year, parsed.month, parsed.day, tzinfo=UTC).timestamp())


def _canonical_bytes(value: dict[str, Any]) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


if __name__ == "__main__":
    main()
