# ruff: noqa: RUF001
"""Deterministic M14 planner for one bounded filing-event-return workflow."""

import re
from datetime import timedelta
from typing import Literal, cast

from alphalens_core.agent.controls import ResearchControlsConfig
from alphalens_core.agent.models import (
    AgentPlan,
    AgentPlannerRequest,
    PlannedAgentToolCall,
    SingleAgentConfig,
)
from alphalens_core.retrieval import (
    ControlledQueryInput,
    ControlledRetrievalConfig,
    QueryResolution,
    route_controlled_query,
)

_UNSUPPORTED_BENCHMARK_TERMS = (
    "QQQ",
    "NASDAQ",
    "纳斯达克",
    "纳指",
    "行业指数",
    "industry index",
)
_HARD_UNSUPPORTED_BENCHMARK_TERMS = (
    "QQQ",
    "NASDAQ",
    "纳斯达克",
    "纳指",
)
_WINDOW_PATTERNS = (
    re.compile(r"(?P<count>[1-9][0-9]*)\s*个?交易日"),
    re.compile(r"(?:next|following)\s+(?P<count>[1-9][0-9]*)\s+trading days?"),
    re.compile(r"for\s+(?P<count>[1-9][0-9]*)\s+trading days?"),
    re.compile(r"(?P<count>[1-9][0-9]*)\s*[- ]day event window"),
)
_ZH_WINDOWS = {
    "一个交易日": 1,
    "两个交易日": 2,
    "三个交易日": 3,
}
_EN_WINDOWS = {
    "one trading day": 1,
    "two trading days": 2,
    "three trading days": 3,
}
_AGENT_INTENT_TERMS = (
    "event return",
    "excess return",
    "abnormal return",
    "market reaction",
    "calculate return",
    "事件收益",
    "超额收益",
    "异常收益",
    "股价反应",
    "行情表现",
)


def plan_agent_task(
    request: AgentPlannerRequest,
    *,
    agent_config: SingleAgentConfig,
    retrieval_config: ControlledRetrievalConfig,
    research_controls: ResearchControlsConfig | None = None,
) -> AgentPlan:
    """Resolve one query into a fixed four-tool plan or a stopped outcome."""

    resolution = route_controlled_query(
        ControlledQueryInput(
            raw_query=request.raw_query,
            explicit_company_code=request.explicit_company_code,
            document_types=request.document_types,
            as_of=request.as_of,
            reference_date=request.reference_date,
        ),
        config=retrieval_config,
    )
    company_code = _agent_company_code(resolution.company_code)
    document_types = _agent_document_types(resolution.document_types)
    agentic_intent = _looks_agentic(request.raw_query)
    if resolution.status == "REFUSED":
        return _stopped_plan(
            agent_config,
            resolution=resolution,
            status="REFUSED",
        )
    if resolution.status == "CLARIFICATION_REQUIRED":
        return _stopped_plan(
            agent_config,
            resolution=resolution,
            status="CLARIFICATION_REQUIRED",
        )
    if (
        resolution.route in {"text_rag", "temporal_rag"}
        and not agentic_intent
    ):
        return AgentPlan(
            schema_version="1.0",
            config_version=agent_config.config_version,
            config_fingerprint=agent_config.fingerprint,
            status="DIRECT_RETRIEVAL",
            route=resolution.route,
            company_code=company_code,
            document_types=document_types,
            event_as_of=resolution.temporal.as_of,
            benchmark=None,
            window_sessions=None,
            intent=None,
            reason_codes=("SIMPLE_QUERY_BYPASSES_AGENT",),
            user_message=(
                "该问题不需要文档与行情工具联合执行，应直接进入受控检索。"
            ),
            search_query=None,
            tool_calls=(),
        )
    if resolution.route == "multimodal":
        return AgentPlan(
            schema_version="1.0",
            config_version=agent_config.config_version,
            config_fingerprint=agent_config.fingerprint,
            status="ROUTE_DEFERRED",
            route=resolution.route,
            company_code=company_code,
            document_types=document_types,
            event_as_of=resolution.temporal.as_of,
            benchmark=None,
            window_sessions=None,
            intent=None,
            reason_codes=(
                *resolution.reason_codes,
                "MULTIMODAL_AGENT_ROUTE_DEFERRED",
            ),
            user_message=(
                "M14 Agent 不执行图表、扫描页或其他多模态工作流。"
            ),
            search_query=None,
            tool_calls=(),
        )
    if (
        resolution.route != agent_config.planner.supported_route
        and not agentic_intent
    ):
        return AgentPlan(
            schema_version="1.0",
            config_version=agent_config.config_version,
            config_fingerprint=agent_config.fingerprint,
            status="ROUTE_DEFERRED",
            route=resolution.route,
            company_code=company_code,
            document_types=document_types,
            event_as_of=resolution.temporal.as_of,
            benchmark=None,
            window_sessions=None,
            intent=None,
            reason_codes=("UNSUPPORTED_AGENT_ROUTE",),
            user_message="M14 Agent 不执行多模态或其他未注册工作流。",
            search_query=None,
            tool_calls=(),
        )
    if (
        company_code is None
        or resolution.event_type != "share_repurchase"
    ):
        return _clarification(
            agent_config,
            resolution=resolution,
            reason="UNSUPPORTED_AGENT_INTENT",
            message="M14 只支持单公司股票回购 Filing 的事件收益研究。",
        )
    event_as_of = resolution.temporal.as_of
    if event_as_of is None:
        return _clarification(
            agent_config,
            resolution=resolution,
            reason="EVENT_AS_OF_REQUIRED",
            message="请提供 Filing 的明确 As-Of/发布日期，避免猜测事件锚点。",
        )
    if research_controls is not None and (
        research_controls.upstream.agent_config_version
        != agent_config.config_version
        or research_controls.upstream.agent_config_fingerprint
        != agent_config.fingerprint
        or research_controls.upstream.controlled_retrieval_config_version
        != retrieval_config.config_version
        or research_controls.upstream.controlled_retrieval_config_fingerprint
        != retrieval_config.fingerprint
    ):
        raise ValueError(
            "M18 Research Controls do not match frozen upstream Configs"
        )
    folded = request.raw_query.casefold()
    if research_controls is None and any(
        term.casefold() in folded for term in _UNSUPPORTED_BENCHMARK_TERMS
    ):
        return _clarification(
            agent_config,
            resolution=resolution,
            reason="UNSUPPORTED_BENCHMARK",
            message="当前冻结行情快照只支持 SPY 作为基准。",
        )
    query_benchmark = _query_benchmark(request.raw_query)
    if query_benchmark == "UNSUPPORTED":
        return _clarification(
            agent_config,
            resolution=resolution,
            reason="UNSUPPORTED_BENCHMARK",
            message="当前只支持 SPY、XLK 或 SOXX 作为受控基准。",
        )
    if (
        request.benchmark is not None
        and query_benchmark is not None
        and query_benchmark != request.benchmark
    ):
        return _clarification(
            agent_config,
            resolution=resolution,
            reason="BENCHMARK_FILTER_CONFLICT",
            message="问题中的基准与结构化筛选不一致，请确认后重新提交。",
        )
    benchmark = request.benchmark or query_benchmark or agent_config.planner.default_benchmark
    if research_controls is None and benchmark != "SPY":
        return _clarification(
            agent_config,
            resolution=resolution,
            reason="UNSUPPORTED_BENCHMARK",
            message="当前冻结行情快照只支持 SPY 作为基准。",
        )
    if research_controls is not None:
        benchmark_policy = research_controls.filters.benchmark_policy(company_code)
        if benchmark not in benchmark_policy.allowed_benchmarks:
            return _clarification(
                agent_config,
                resolution=resolution,
                reason="UNSUPPORTED_BENCHMARK",
                message=(
                    f"{company_code} 当前只支持 "
                    f"{', '.join(benchmark_policy.allowed_benchmarks)} 作为基准。"
                ),
            )
        default_window = research_controls.filters.default_window_sessions
        maximum_window = research_controls.filters.custom_window_maximum
    else:
        default_window = agent_config.planner.default_window_sessions
        maximum_window = agent_config.planner.maximum_window_sessions
    window_sessions = request.window_sessions or _window_sessions(
        request.raw_query,
        default=default_window,
    )
    if window_sessions > maximum_window:
        return _clarification(
            agent_config,
            resolution=resolution,
            reason="EVENT_WINDOW_TOO_LARGE",
            message=(
                "当前事件窗口最多支持 "
                f"{maximum_window} 个交易日。"
            ),
        )
    search_query = _search_query(
        company_code=company_code,
        event_as_of=event_as_of.isoformat(),
        template_version=(
            agent_config.evidence_selection.search_query_template
        ),
    )
    market_start = event_as_of - timedelta(
        days=7 if research_controls is not None else 3
    )
    market_end = event_as_of + timedelta(
        days=45 if research_controls is not None else 10
    )
    calls = (
        PlannedAgentToolCall(
            sequence=1,
            call_id="call_01_search_documents",
            tool_name="search_documents",
            depends_on=(),
            purpose="检索指定 As-Of Filing 的回购披露并生成可引用 ContextPack。",
            argument_preview={
                "query": search_query,
                "company_codes": [company_code],
                "as_of": event_as_of.isoformat(),
                "document_types": list(document_types),
            },
        ),
        PlannedAgentToolCall(
            sequence=2,
            call_id="call_02_inspect_document_artifact",
            tool_name="inspect_document_artifact",
            depends_on=("call_01_search_documents",),
            purpose="验证检索选中的事件 Evidence 页面、Block 与 BBox。",
            argument_preview={
                "search_call_id": "call_01_search_documents",
                "evidence_id": "$selected_event_evidence",
            },
        ),
        PlannedAgentToolCall(
            sequence=3,
            call_id="call_03_query_market_data",
            tool_name="query_market_data",
            depends_on=("call_01_search_documents",),
            purpose="读取事件日前后公司与 SPY 的冻结 adjusted-close 快照。",
            argument_preview={
                "symbol": company_code,
                "benchmark": benchmark,
                "start_date": market_start.isoformat(),
                "end_date": market_end.isoformat(),
                "fields": ["adjusted_close"],
            },
        ),
        PlannedAgentToolCall(
            sequence=4,
            call_id="call_04_calculate_event_return",
            tool_name="calculate_event_return",
            depends_on=(
                "call_01_search_documents",
                "call_03_query_market_data",
            ),
            purpose="按固定 close-to-close 公式计算公司、基准和超额收益。",
            argument_preview={
                "market_data_call_id": "call_03_query_market_data",
                "publication_date": "$current_document_published_date",
                "window_sessions": window_sessions,
                "method": agent_config.market_data.event_return_method,
            },
        ),
    )
    return AgentPlan(
        schema_version="1.0",
        config_version=agent_config.config_version,
        config_fingerprint=agent_config.fingerprint,
        status="EXECUTE",
        route="agentic_mixed",
        company_code=company_code,
        document_types=document_types,
        event_as_of=event_as_of,
        benchmark=benchmark,
        window_sessions=window_sessions,
        intent=agent_config.planner.supported_intent,
        reason_codes=(
            "ROUTE_AGENTIC_MIXED",
            "FILING_EVENT_RETURN_PLANNED",
            "EXPLICIT_AS_OF_ANCHORED",
            "FOUR_TOOL_BUDGET",
            *(
                ("STRUCTURED_FILTERS_APPLIED", "SQL_MARKET_TEMPLATE_BOUND")
                if research_controls is not None
                else ()
            ),
        ),
        user_message=(
            "已生成结构化筛选、SQL 行情与验证答案绑定的受控计划。"
            if research_controls is not None
            else "已生成受控 Filing 事件收益计划；最终答案生成仍未启用。"
        ),
        search_query=search_query,
        tool_calls=calls,
    )


def _window_sessions(query: str, *, default: int) -> int:
    for label, count in _ZH_WINDOWS.items():
        if label in query:
            return count
    folded = query.casefold()
    for label, count in _EN_WINDOWS.items():
        if label in folded:
            return count
    for pattern in _WINDOW_PATTERNS:
        match = pattern.search(folded)
        if match is not None:
            return int(match.group("count"))
    return default


def _query_benchmark(
    query: str,
) -> Literal["SPY", "XLK", "SOXX", "UNSUPPORTED"] | None:
    folded = query.casefold()
    mentioned = tuple(
        symbol
        for symbol in ("SPY", "XLK", "SOXX")
        if symbol.casefold() in folded
    )
    if len(mentioned) > 1:
        return "UNSUPPORTED"
    if mentioned:
        return cast(Literal["SPY", "XLK", "SOXX"], mentioned[0])
    if any(
        term.casefold() in folded
        for term in _HARD_UNSUPPORTED_BENCHMARK_TERMS
    ):
        return "UNSUPPORTED"
    return None


def _looks_agentic(query: str) -> bool:
    folded = query.casefold()
    return any(term.casefold() in folded for term in _AGENT_INTENT_TERMS)


def _search_query(
    *,
    company_code: Literal["AAPL", "NVDA"],
    event_as_of: str,
    template_version: Literal["filing_share_repurchase_en_v1"],
) -> str:
    if template_version != "filing_share_repurchase_en_v1":
        raise ValueError("unsupported Agent search-query template")
    return (
        f"As of {event_as_of}, what share repurchase activity, "
        f"authorization amount, and availability for repurchase did "
        f"{company_code} disclose?"
    )


def _stopped_plan(
    config: SingleAgentConfig,
    *,
    resolution: QueryResolution,
    status: str,
) -> AgentPlan:
    resolved_status = (
        "REFUSED" if status == "REFUSED" else "CLARIFICATION_REQUIRED"
    )
    return AgentPlan(
        schema_version="1.0",
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        status=resolved_status,
        route=resolution.route,
        company_code=_agent_company_code(resolution.company_code),
        document_types=_agent_document_types(resolution.document_types),
        event_as_of=resolution.temporal.as_of,
        benchmark=None,
        window_sessions=None,
        intent=None,
        reason_codes=resolution.reason_codes,
        user_message=resolution.user_message,
        search_query=None,
        tool_calls=(),
    )


def _clarification(
    config: SingleAgentConfig,
    *,
    resolution: QueryResolution,
    reason: str,
    message: str,
) -> AgentPlan:
    return AgentPlan(
        schema_version="1.0",
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        status="CLARIFICATION_REQUIRED",
        route=resolution.route,
        company_code=_agent_company_code(resolution.company_code),
        document_types=_agent_document_types(resolution.document_types),
        event_as_of=resolution.temporal.as_of,
        benchmark=None,
        window_sessions=None,
        intent=None,
        reason_codes=(*resolution.reason_codes, reason),
        user_message=message,
        search_query=None,
        tool_calls=(),
    )


def _agent_company_code(
    value: str | None,
) -> Literal["AAPL", "NVDA"] | None:
    if value is None:
        return None
    if value not in {"AAPL", "NVDA"}:
        raise ValueError("controlled router returned an unsupported company")
    return cast(Literal["AAPL", "NVDA"], value)


def _agent_document_types(
    values: tuple[str, ...],
) -> tuple[Literal["10-K", "10-Q"], ...]:
    if any(value not in {"10-K", "10-Q"} for value in values):
        raise ValueError(
            "controlled router returned an unsupported document type"
        )
    return cast(tuple[Literal["10-K", "10-Q"], ...], values)
