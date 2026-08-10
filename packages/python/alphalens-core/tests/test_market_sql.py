from datetime import date
from pathlib import Path

import pytest
from alphalens_core.agent import (
    AgentContractError,
    AgentPlannerRequest,
    CalculateEventReturnToolInput,
    MarketDataObservation,
    QueryMarketDataToolOutput,
    calculate_event_return,
    load_research_controls_config,
    load_single_agent_config,
    plan_agent_task,
)
from alphalens_core.market import MarketSqlSeed, load_market_sql_seed
from alphalens_core.retrieval import load_controlled_retrieval_config
from pydantic import ValidationError

EXPECTED_CONTROLS_FINGERPRINT = (
    "e7c39bafbf328a1e78460f050f04584d85747b68cee305f6f1399c783b807b15"
)
EXPECTED_MARKET_SEED_FINGERPRINT = (
    "a424ba5ade85954b2576172186414a2740c07917a579f192189310f929ae8d0c"
)


def test_m18_config_and_market_seed_have_frozen_identities() -> None:
    controls = _controls()
    seed = _seed()

    assert controls.fingerprint == EXPECTED_CONTROLS_FINGERPRINT
    assert controls.market_sql.dataset_fingerprint == seed.fingerprint
    assert seed.fingerprint == EXPECTED_MARKET_SEED_FINGERPRINT
    assert len(seed.instruments) == 5
    assert len(seed.sources) == 6
    assert len(seed.sessions) == 77
    assert len(seed.prices) == 231
    assert len(seed.supported_event_documents) == 2
    assert seed.allowed_benchmarks("AAPL") == ("SPY", "XLK")
    assert seed.allowed_benchmarks("NVDA") == ("SPY", "SOXX")
    assert seed.boundaries.runtime_network_access is False
    assert controls.chart.server_computed_series is True
    assert controls.chart.browser_calculation_allowed is False


@pytest.mark.parametrize(
    ("symbol", "publication_date", "window_sessions", "expected_excess"),
    [
        ("NVDA", date(2024, 8, 28), 5, -0.1309199526),
        ("NVDA", date(2024, 8, 28), 10, -0.0528425859),
        ("NVDA", date(2024, 8, 28), 20, -0.0406349307),
        ("AAPL", date(2025, 5, 2), 5, -0.0289418507),
        ("AAPL", date(2025, 5, 2), 10, -0.0182865028),
        ("AAPL", date(2025, 5, 2), 20, -0.0622732523),
    ],
)
def test_sql_seed_event_windows_are_deterministic(
    symbol: str,
    publication_date: date,
    window_sessions: int,
    expected_excess: float,
) -> None:
    output = _aligned_output(_seed(), symbol=symbol, benchmark="SPY")

    result = calculate_event_return(
        output,
        CalculateEventReturnToolInput(
            market_data_call_id="call_03_query_market_data",
            publication_date=publication_date,
            window_sessions=window_sessions,
            method="close_to_close_after_publication_v1",
        ),
    )

    assert result.window_sessions == window_sessions
    assert result.excess_return == expected_excess
    assert result.symbol_start_price > 0
    assert result.symbol_end_price > 0
    assert result.event_session_date > publication_date


def test_m18_planner_supports_bounded_custom_window_and_industry_benchmark() -> None:
    request = AgentPlannerRequest(
        raw_query=(
            "As of 2025-05-02 calculate Apple share repurchase event return "
            "versus XLK for 17 trading days."
        ),
        reference_date=date(2026, 8, 5),
    )

    m18 = plan_agent_task(
        request,
        agent_config=_agent_config(),
        retrieval_config=_retrieval_config(),
        research_controls=_controls(),
    )
    legacy = plan_agent_task(
        request,
        agent_config=_agent_config(),
        retrieval_config=_retrieval_config(),
    )

    assert m18.status == "EXECUTE"
    assert m18.benchmark == "XLK"
    assert m18.window_sessions == 17
    assert "STRUCTURED_FILTERS_APPLIED" in m18.reason_codes
    assert legacy.status == "CLARIFICATION_REQUIRED"
    assert "UNSUPPORTED_BENCHMARK" in legacy.reason_codes


def test_event_return_requires_baseline_and_complete_post_window() -> None:
    publication_date = date(2025, 5, 2)
    output = _aligned_output(_seed(), symbol="AAPL", benchmark="SPY")
    post_only = tuple(
        item for item in output.observations if item.date > publication_date
    )
    without_baseline = output.model_copy(
        update={
            "requested_start_date": post_only[0].date,
            "observations": post_only,
        }
    )

    with pytest.raises(AgentContractError, match="no baseline session"):
        calculate_event_return(
            without_baseline,
            CalculateEventReturnToolInput(
                market_data_call_id="call_03_query_market_data",
                publication_date=publication_date,
                window_sessions=5,
                method="close_to_close_after_publication_v1",
            ),
        )

    baseline = next(
        item for item in output.observations if item.date == publication_date
    )
    incomplete = output.model_copy(
        update={
            "requested_start_date": baseline.date,
            "requested_end_date": post_only[3].date,
            "observations": (baseline, *post_only[:4]),
        }
    )
    with pytest.raises(AgentContractError, match="too few post-publication"):
        calculate_event_return(
            incomplete,
            CalculateEventReturnToolInput(
                market_data_call_id="call_03_query_market_data",
                publication_date=publication_date,
                window_sessions=5,
                method="close_to_close_after_publication_v1",
            ),
        )


def test_market_seed_rejects_duplicate_price_identity() -> None:
    payload = _seed().model_dump(mode="json")
    payload["prices"].append(payload["prices"][0])

    with pytest.raises(ValidationError, match="price identity is duplicated"):
        MarketSqlSeed.model_validate(payload)


def _aligned_output(
    seed: MarketSqlSeed,
    *,
    symbol: str,
    benchmark: str,
) -> QueryMarketDataToolOutput:
    prices = {
        (item.symbol, item.session_date): item.adjusted_close
        for item in seed.prices
    }
    common_dates = tuple(
        sorted(
            session_date
            for candidate_symbol, session_date in prices
            if candidate_symbol == symbol
            and (benchmark, session_date) in prices
        )
    )
    return QueryMarketDataToolOutput.model_validate(
        {
            "dataset_id": seed.dataset_id,
            "dataset_version": seed.dataset_version,
            "dataset_fingerprint": seed.fingerprint,
            "source_name": "PostgreSQL aligned_adjusted_close_window_v1",
            "symbol": symbol,
            "benchmark": benchmark,
            "requested_start_date": common_dates[0],
            "requested_end_date": common_dates[-1],
            "observations": tuple(
                MarketDataObservation(
                    date=session_date,
                    symbol_adjusted_close=prices[(symbol, session_date)],
                    benchmark_adjusted_close=prices[(benchmark, session_date)],
                )
                for session_date in common_dates
            ),
            "runtime_network_access": False,
        }
    )


def _agent_config():
    return load_single_agent_config(
        _root() / "configs" / "agent" / "single-agent-tools-v1.json"
    )


def _controls():
    return load_research_controls_config(
        _root()
        / "configs"
        / "agent"
        / "research-controls-sql-market-v1.json"
    )


def _retrieval_config():
    return load_controlled_retrieval_config(
        _root()
        / "configs"
        / "retrieval"
        / "controlled-online-retrieval-v1.json"
    )


def _seed():
    return load_market_sql_seed(
        _root()
        / "data"
        / "market"
        / "market-daily-sql-foundation-v1.json"
    )


def _root() -> Path:
    return Path(__file__).resolve().parents[4]
