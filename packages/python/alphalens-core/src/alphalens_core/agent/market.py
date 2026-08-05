"""Local frozen market-data query and deterministic event-return calculation."""

from datetime import date

from alphalens_core.agent.models import (
    AgentContractError,
    CalculateEventReturnToolInput,
    CalculateEventReturnToolOutput,
    FilingEventMarketSnapshot,
    MarketDataObservation,
    QueryMarketDataToolInput,
    QueryMarketDataToolOutput,
)


def query_market_snapshot(
    snapshot: FilingEventMarketSnapshot,
    request: QueryMarketDataToolInput,
    *,
    maximum_calendar_span_days: int,
) -> QueryMarketDataToolOutput:
    """Return aligned symbol/benchmark observations from committed bytes only."""

    span = (request.end_date - request.start_date).days
    if span > maximum_calendar_span_days:
        raise AgentContractError(
            "market-data request exceeds the configured calendar span"
        )
    symbol_points = _points(
        snapshot,
        symbol=request.symbol,
        start_date=request.start_date,
        end_date=request.end_date,
    )
    benchmark_points = _points(
        snapshot,
        symbol=request.benchmark,
        start_date=request.start_date,
        end_date=request.end_date,
    )
    common_dates = sorted(set(symbol_points) & set(benchmark_points))
    if len(common_dates) < 3:
        raise AgentContractError(
            "frozen market-data snapshot does not cover the requested window"
        )
    return QueryMarketDataToolOutput(
        dataset_id=snapshot.dataset_id,
        dataset_version=snapshot.dataset_version,
        dataset_fingerprint=snapshot.fingerprint,
        source_name=snapshot.provider.name,
        symbol=request.symbol,
        benchmark=request.benchmark,
        requested_start_date=request.start_date,
        requested_end_date=request.end_date,
        observations=tuple(
            MarketDataObservation(
                date=observation_date,
                symbol_adjusted_close=symbol_points[observation_date],
                benchmark_adjusted_close=benchmark_points[observation_date],
            )
            for observation_date in common_dates
        ),
        runtime_network_access=False,
    )


def calculate_event_return(
    market_data: QueryMarketDataToolOutput,
    request: CalculateEventReturnToolInput,
) -> CalculateEventReturnToolOutput:
    """Calculate a conservative post-publication close-to-close return."""

    observations = market_data.observations
    baseline_candidates = tuple(
        observation
        for observation in observations
        if observation.date <= request.publication_date
    )
    post_publication = tuple(
        observation
        for observation in observations
        if observation.date > request.publication_date
    )
    if not baseline_candidates:
        raise AgentContractError(
            "market-data window has no baseline session on/before publication"
        )
    if len(post_publication) < request.window_sessions:
        raise AgentContractError(
            "market-data window has too few post-publication sessions"
        )
    baseline = baseline_candidates[-1]
    event_session = post_publication[0]
    ending = post_publication[request.window_sessions - 1]
    symbol_return = round(
        ending.symbol_adjusted_close / baseline.symbol_adjusted_close - 1,
        10,
    )
    benchmark_return = round(
        ending.benchmark_adjusted_close
        / baseline.benchmark_adjusted_close
        - 1,
        10,
    )
    excess_return = round(symbol_return - benchmark_return, 10)
    return CalculateEventReturnToolOutput(
        symbol=market_data.symbol,
        benchmark=market_data.benchmark,
        method=request.method,
        publication_date=request.publication_date,
        baseline_date=baseline.date,
        event_session_date=event_session.date,
        end_date=ending.date,
        window_sessions=request.window_sessions,
        symbol_start_price=baseline.symbol_adjusted_close,
        symbol_end_price=ending.symbol_adjusted_close,
        benchmark_start_price=baseline.benchmark_adjusted_close,
        benchmark_end_price=ending.benchmark_adjusted_close,
        symbol_return=symbol_return,
        benchmark_return=benchmark_return,
        excess_return=excess_return,
        formula=(
            "(end_adjusted_close / baseline_adjusted_close) - 1; "
            "excess = symbol_return - benchmark_return"
        ),
        assumptions=(
            "The baseline is the latest aligned close on or before the Filing "
            "publication date.",
            "The event session is the first aligned trading session strictly "
            "after the publication date because intraday publication time is "
            "unavailable.",
            (
                "Adjusted close is used for both the company and "
                f"{market_data.benchmark}."
            ),
            "This deterministic research calculation is not investment advice.",
        ),
    )


def validate_supported_event_document(
    snapshot: FilingEventMarketSnapshot,
    *,
    document_id: str,
    company_code: str,
    published_date: date,
    benchmark: str,
) -> None:
    """Fail closed unless search selected one frozen M14 event document."""

    for document in snapshot.supported_event_documents:
        if (
            document.document_id == document_id
            and document.company_code == company_code
            and document.published_date == published_date
            and document.benchmark == benchmark
        ):
            return
    raise AgentContractError(
        "selected Filing is outside the frozen M14 market-event snapshot"
    )


def _points(
    snapshot: FilingEventMarketSnapshot,
    *,
    symbol: str,
    start_date: date,
    end_date: date,
) -> dict[date, float]:
    points: dict[date, float] = {}
    for segment in snapshot.series_segments:
        if segment.symbol != symbol:
            continue
        for point in segment.points:
            if start_date <= point.date <= end_date:
                previous = points.get(point.date)
                if previous is not None and previous != point.adjusted_close:
                    raise AgentContractError(
                        "market-data segments disagree on an overlapping point"
                    )
                points[point.date] = point.adjusted_close
    return points
