"""Idempotently seed M18 market rows and privilege-separate the reader role."""

from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from alphalens_core.agent import load_research_controls_config
from alphalens_core.market import MarketSqlSeed, load_market_sql_seed
from sqlalchemy import func, select
from sqlalchemy.engine import Engine

from alphalens_api.database import create_database_engine, create_session_factory
from alphalens_api.market.repository import (
    MarketDailyPriceRow,
    MarketDatasetRow,
    MarketEventDocumentRow,
    MarketInstrumentRow,
    MarketSessionRow,
    MarketSourceRow,
)
from alphalens_api.settings import Settings

_PASSWORD_PATTERN = re.compile(r"[A-Za-z0-9._:-]{12,128}")
_READER_ROLE = "alphalens_market_reader"
_SELECT_TABLES = (
    "market_datasets",
    "market_instruments",
    "market_sessions",
    "market_daily_prices",
    "market_event_documents",
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database-url")
    parser.add_argument("--seed-path", type=Path)
    parser.add_argument("--config-path", type=Path)
    parser.add_argument("--reader-password")
    arguments = parser.parse_args()
    settings = Settings()
    database_url = arguments.database_url or settings.database_url
    seed_path = arguments.seed_path or settings.market_sql_seed_path
    config_path = arguments.config_path or settings.research_controls_config_path
    reader_password = (
        arguments.reader_password or settings.market_reader_password
    )
    engine = create_database_engine(database_url)
    try:
        seed = load_market_sql_seed(seed_path)
        config = load_research_controls_config(config_path)
        if (
            config.market_sql.dataset_id != seed.dataset_id
            or config.market_sql.dataset_version != seed.dataset_version
            or config.market_sql.dataset_fingerprint != seed.fingerprint
        ):
            raise RuntimeError("M18 market seed does not match Research Controls Config")
        result = bootstrap_market_database(
            engine,
            seed=seed,
            reader_password=reader_password,
            statement_timeout_milliseconds=(
                config.market_sql.statement_timeout_milliseconds
            ),
        )
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    finally:
        engine.dispose()


def bootstrap_market_database(
    engine: Engine,
    *,
    seed: MarketSqlSeed,
    reader_password: str,
    statement_timeout_milliseconds: int,
) -> dict[str, object]:
    if _PASSWORD_PATTERN.fullmatch(reader_password) is None:
        raise ValueError(
            "market reader password must be 12-128 safe ASCII characters"
        )
    session_factory = create_session_factory(engine)
    status = "ALREADY_PRESENT"
    with session_factory.begin() as session:
        existing = session.get(MarketDatasetRow, seed.dataset_id)
        if existing is None:
            status = "STORED"
            session.add(
                MarketDatasetRow(
                    dataset_id=seed.dataset_id,
                    dataset_version=seed.dataset_version,
                    dataset_fingerprint=seed.fingerprint,
                    frozen_on=seed.frozen_on,
                    provider_payload=seed.provider.model_dump(mode="json"),
                    boundaries_payload=seed.boundaries.model_dump(mode="json"),
                    limitations_payload=list(seed.limitations),
                    seeded_at=datetime.now(UTC),
                )
            )
            session.flush()
            session.add_all(
                MarketInstrumentRow(**item.model_dump(mode="python"))
                for item in seed.instruments
            )
            session.flush()
            session.add_all(
                MarketSourceRow(**item.model_dump(mode="python"))
                for item in seed.sources
            )
            session.add_all(
                MarketSessionRow(**item.model_dump(mode="python"))
                for item in seed.sessions
            )
            session.flush()
            session.add_all(
                MarketDailyPriceRow(
                    dataset_id=seed.dataset_id,
                    symbol=item.symbol,
                    calendar_code="XNYS",
                    session_date=item.session_date,
                    adjusted_close=Decimal(f"{item.adjusted_close:.6f}"),
                    source_id=item.source_id,
                )
                for item in seed.prices
            )
            session.add_all(
                MarketEventDocumentRow(**item.model_dump(mode="python"))
                for item in seed.supported_event_documents
            )
        elif (
            existing.dataset_version != seed.dataset_version
            or existing.dataset_fingerprint != seed.fingerprint
        ):
            raise RuntimeError("existing M18 market dataset identity drifted")
    with session_factory() as session:
        counts = {
            "instruments": session.scalar(
                select(func.count()).select_from(MarketInstrumentRow)
            ),
            "sources": session.scalar(
                select(func.count()).select_from(MarketSourceRow)
            ),
            "sessions": session.scalar(
                select(func.count()).select_from(MarketSessionRow)
            ),
            "prices": session.scalar(
                select(func.count()).select_from(MarketDailyPriceRow).where(
                    MarketDailyPriceRow.dataset_id == seed.dataset_id
                )
            ),
            "events": session.scalar(
                select(func.count()).select_from(MarketEventDocumentRow)
            ),
        }
    expected = {
        "instruments": len(seed.instruments),
        "sources": len(seed.sources),
        "sessions": len(seed.sessions),
        "prices": len(seed.prices),
        "events": len(seed.supported_event_documents),
    }
    if counts != expected:
        raise RuntimeError(f"M18 market seed row counts drifted: {counts!r}")
    _configure_reader_role(
        engine,
        password=reader_password,
        statement_timeout_milliseconds=statement_timeout_milliseconds,
    )
    return {
        "status": status,
        "dataset_id": seed.dataset_id,
        "dataset_version": seed.dataset_version,
        "dataset_fingerprint": seed.fingerprint,
        "reader_role": _READER_ROLE,
        "counts": counts,
    }


def _configure_reader_role(
    engine: Engine,
    *,
    password: str,
    statement_timeout_milliseconds: int,
) -> None:
    with engine.begin() as connection:
        exists = connection.exec_driver_sql(
            "SELECT 1 FROM pg_roles WHERE rolname = 'alphalens_market_reader'"
        ).scalar_one_or_none()
        if exists is None:
            connection.exec_driver_sql(
                "CREATE ROLE alphalens_market_reader LOGIN NOINHERIT"
            )
        connection.exec_driver_sql(
            "ALTER ROLE alphalens_market_reader "
            "LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE "
            "NOREPLICATION NOBYPASSRLS"
        )
        connection.exec_driver_sql(
            "ALTER ROLE alphalens_market_reader PASSWORD "
            f"'{password}'"
        )
        connection.exec_driver_sql(
            "ALTER ROLE alphalens_market_reader "
            "SET default_transaction_read_only = on"
        )
        connection.exec_driver_sql(
            "ALTER ROLE alphalens_market_reader SET statement_timeout = "
            f"'{statement_timeout_milliseconds}ms'"
        )
        connection.exec_driver_sql(
            "REVOKE CREATE ON SCHEMA public FROM alphalens_market_reader"
        )
        database_name = connection.exec_driver_sql(
            "SELECT current_database()"
        ).scalar_one()
        quoted_database = connection.dialect.identifier_preparer.quote(
            database_name
        )
        connection.exec_driver_sql(
            "REVOKE CREATE, TEMPORARY ON DATABASE "
            f"{quoted_database} FROM alphalens_market_reader"
        )
        connection.exec_driver_sql(
            "REVOKE TEMPORARY ON DATABASE "
            f"{quoted_database} FROM PUBLIC"
        )
        connection.exec_driver_sql(
            "REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public "
            "FROM alphalens_market_reader"
        )
        connection.exec_driver_sql(
            "REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public "
            "FROM alphalens_market_reader"
        )
        connection.exec_driver_sql(
            "GRANT USAGE ON SCHEMA public TO alphalens_market_reader"
        )
        connection.exec_driver_sql(
            "GRANT SELECT ON TABLE "
            + ", ".join(_SELECT_TABLES)
            + " TO alphalens_market_reader"
        )


if __name__ == "__main__":
    main()
