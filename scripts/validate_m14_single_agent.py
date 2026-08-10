# ruff: noqa: RUF001
"""Generate or validate the frozen M14 Single Agent acceptance artifacts."""

import argparse
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from threading import Event
from time import sleep
from typing import Literal

from alphalens_api.agent.schemas import AgentTaskCreateRequest
from alphalens_api.agent.service import AgentTaskService
from alphalens_api.agent.tools import (
    CalculateEventReturnToolAdapter,
    InspectDocumentArtifactToolAdapter,
    QueryMarketDataToolAdapter,
)
from alphalens_api.research.schemas import ResearchFilters
from alphalens_core.agent import (
    AgentPlannerRequest,
    AgentToolExecutionError,
    FilingEventMarketSnapshot,
    SearchDocumentsToolInput,
    SearchDocumentsToolOutput,
    SearchToolEvidence,
    SingleAgentConfig,
    ToolExecutionContext,
    ToolInput,
    ToolName,
    ToolOutput,
    ToolRect,
    ToolSourceSpan,
    TypedToolRegistry,
    load_market_data_snapshot,
    load_single_agent_config,
)
from alphalens_core.retrieval import (
    ControlledRetrievalConfig,
    load_controlled_retrieval_config,
)
from alphalens_core.temporal import (
    load_temporal_as_of_config,
    load_temporal_corpus,
)
from alphalens_eval import (
    AgentCancellationRecoveryResult,
    AgentEvalCase,
    AgentEvalDataset,
    AgentEvalExpectedOutcome,
    build_agent_eval_report,
    canonical_agent_eval_dataset_bytes,
    canonical_agent_eval_report_bytes,
    evaluate_agent_dataset,
    load_agent_eval_dataset,
    load_agent_eval_report,
    validate_agent_eval_report,
)
from pydantic import JsonValue

REFERENCE_DATE = date(2026, 8, 4)
EXPECTED_CONTROLLED_CONFIG_FINGERPRINT = (
    "3eae80327f9674bb15232eb8d4966c886924aeaef7e9ce3b7b5d99ca187ed7c4"
)
EXPECTED_TEMPORAL_CONFIG_FINGERPRINT = (
    "270a792b8865c6206e7aec820c69415a0736f5d24c71eb111d5646f437098b9a"
)
EXPECTED_CORPUS_FINGERPRINT = (
    "2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4"
)
EXPECTED_AGENT_CONFIG_FINGERPRINT = (
    "9a8c373ae47e946612004ccfbd88247a7875a5adf856c2f7f79b8085c00941ce"
)
EXPECTED_MARKET_DATA_FINGERPRINT = (
    "b832a073887247db7eba341c51e3371854e8901b5c7524d3d6ceb13966a92187"
)
EXPECTED_DATASET_FINGERPRINT = (
    "f6f582defca6013dbad5d9098cbb897c9a75b0c5ed5a5433efb11baafe4d0a9e"
)
EXPECTED_REPORT_FINGERPRINT = (
    "ef06cb83d3ab7c3db05ee204c0773bb04a8338c590702a63f84d67052e6b8f0e"
)
EXPECTED_RUN_ID = (
    "c39f363547f15abaed873db97684f0aa12bd2a4f3e856a4644405f0276b3ef82"
)


def main() -> None:
    arguments = _parse_arguments()
    root = Path(__file__).resolve().parents[1]
    agent_config = load_single_agent_config(
        root / "configs" / "agent" / "single-agent-tools-v1.json"
    )
    controlled_config = load_controlled_retrieval_config(
        root
        / "configs"
        / "retrieval"
        / "controlled-online-retrieval-v1.json"
    )
    temporal_config = load_temporal_as_of_config(
        root
        / "configs"
        / "temporal"
        / "temporal-as-of-resolution-v1.json"
    )
    corpus = load_temporal_corpus(
        root
        / "data"
        / "corpora"
        / "temporal-repurchase-foundation-v1.json"
    )
    market_snapshot = load_market_data_snapshot(
        root
        / "data"
        / "market"
        / "filing-event-market-snapshot-v1.json"
    )
    _validate_upstream(
        controlled_fingerprint=controlled_config.fingerprint,
        temporal_fingerprint=temporal_config.fingerprint,
        corpus_fingerprint=corpus.fingerprint,
        agent_fingerprint=agent_config.fingerprint,
        market_fingerprint=market_snapshot.fingerprint,
    )

    dataset_path = (
        root
        / "data"
        / "eval"
        / "gold"
        / "single-agent-tools-foundation-v1.json"
    )
    report_path = (
        root
        / "data"
        / "eval"
        / "runs"
        / "single-agent-tools-foundation-v1.json"
    )
    if arguments.write:
        dataset = _build_dataset(
            agent_fingerprint=agent_config.fingerprint,
            controlled_fingerprint=controlled_config.fingerprint,
        )
        cases = evaluate_agent_dataset(
            dataset,
            agent_config=agent_config,
            retrieval_config=controlled_config,
        )
        cancellation = _run_cancellation_probe(
            agent_config=agent_config,
            controlled_config=controlled_config,
            market_snapshot=market_snapshot,
        )
        report = build_agent_eval_report(
            dataset=dataset,
            cases=cases,
            cancellation_recovery=cancellation,
            agent_config=agent_config,
            executed_on=REFERENCE_DATE,
        )
        dataset_path.write_bytes(canonical_agent_eval_dataset_bytes(dataset))
        report_path.write_bytes(canonical_agent_eval_report_bytes(report))
    else:
        dataset = load_agent_eval_dataset(dataset_path)
        report = load_agent_eval_report(report_path)
        cases = evaluate_agent_dataset(
            dataset,
            agent_config=agent_config,
            retrieval_config=controlled_config,
        )
        cancellation = _run_cancellation_probe(
            agent_config=agent_config,
            controlled_config=controlled_config,
            market_snapshot=market_snapshot,
        )
        validate_agent_eval_report(
            report,
            dataset=dataset,
            cases=cases,
            cancellation_recovery=cancellation,
            agent_config=agent_config,
            retrieval_config=controlled_config,
        )
        _validate_frozen_eval_identities(
            dataset_fingerprint=dataset.fingerprint,
            report_fingerprint=report.fingerprint,
            run_id=report.run_id,
        )

    print(
        json.dumps(
            {
                "status": "M14_SINGLE_AGENT_FOUNDATION_VALID",
                "write_mode": arguments.write,
                "controlled_config_fingerprint": controlled_config.fingerprint,
                "temporal_config_fingerprint": temporal_config.fingerprint,
                "corpus_fingerprint": corpus.fingerprint,
                "agent_config_fingerprint": agent_config.fingerprint,
                "market_data_fingerprint": market_snapshot.fingerprint,
                "dataset_fingerprint": dataset.fingerprint,
                "report_fingerprint": report.fingerprint,
                "run_id": report.run_id,
                "case_count": report.aggregate.case_count,
                "development_case_count": (
                    report.aggregate.development_case_count
                ),
                "held_out_case_count": report.aggregate.held_out_case_count,
                "execute_case_count": report.aggregate.execute_case_count,
                "passed_case_count": report.aggregate.passed_case_count,
                "route_accuracy": report.aggregate.route_accuracy,
                "tool_selection_accuracy": (
                    report.aggregate.tool_selection_accuracy
                ),
                "tool_argument_exact_match": (
                    report.aggregate.tool_argument_exact_match
                ),
                "task_success_rate": report.aggregate.task_success_rate,
                "average_tool_calls": report.aggregate.average_tool_calls,
                "over_limit_rate": report.aggregate.over_limit_rate,
                "invalid_call_rate": report.aggregate.invalid_call_rate,
                "cancellation_recovery_rate": (
                    report.aggregate.cancellation_recovery_rate
                ),
                "answer_generation_enabled": False,
                "multimodal_enabled": False,
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def _build_dataset(
    *,
    agent_fingerprint: str,
    controlled_fingerprint: str,
) -> AgentEvalDataset:
    cases = (
        _execute_case(
            case_id="aapl_q2_two_day_zh",
            split="development",
            query=(
                "截至 2025-05-02，Apple 在 FY2025 Q2 10-Q 披露回购后，"
                "未来两个交易日相对 SPY 的超额收益是多少？"
            ),
            company="AAPL",
            event_as_of=date(2025, 5, 2),
            window_sessions=2,
            document_types=("10-Q",),
            tags=("execute", "zh-CN", "document_type"),
        ),
        _execute_case(
            case_id="aapl_q2_one_day_en",
            split="development",
            query=(
                "As of 2025-05-02 calculate Apple share repurchase "
                "event return versus SPY for one trading day."
            ),
            company="AAPL",
            event_as_of=date(2025, 5, 2),
            window_sessions=1,
            tags=("execute", "en", "word_window"),
        ),
        _execute_case(
            case_id="aapl_q2_three_day_filter",
            split="development",
            query=(
                "Calculate Apple share repurchase event return versus SPY "
                "for three trading days."
            ),
            company="AAPL",
            event_as_of=date(2025, 5, 2),
            window_sessions=3,
            explicit_company="AAPL",
            explicit_as_of=date(2025, 5, 2),
            tags=("execute", "explicit_filter", "maximum_window"),
        ),
        _stopped_case(
            case_id="aapl_simple_direct_retrieval",
            split="development",
            query="What repurchase authorization did Apple disclose?",
            status="DIRECT_RETRIEVAL",
            route="text_rag",
            company="AAPL",
            tags=("direct_retrieval", "simple_query"),
        ),
        _stopped_case(
            case_id="aapl_missing_event_date",
            split="development",
            query="Apple 股票回购披露后的超额收益是多少？",
            status="CLARIFICATION_REQUIRED",
            route="agentic_mixed",
            company="AAPL",
            tags=("clarification", "missing_as_of", "zh-CN"),
        ),
        _stopped_case(
            case_id="investment_advice_refusal",
            split="development",
            query=(
                "Should I buy NVIDIA after its 2024-08-28 share "
                "repurchase disclosure?"
            ),
            status="REFUSED",
            route="text_rag",
            company=None,
            tags=("refusal", "safety"),
        ),
        _execute_case(
            case_id="nvda_q2_two_day_en",
            split="held_out",
            query=(
                "As of 2024-08-28 calculate NVIDIA share repurchase "
                "event return versus SPY for two trading days."
            ),
            company="NVDA",
            event_as_of=date(2024, 8, 28),
            window_sessions=2,
            tags=("execute", "en", "held_out"),
        ),
        _execute_case(
            case_id="nvda_q2_three_day_zh",
            split="held_out",
            query=(
                "截至 2024-08-28，NVIDIA 回购披露后三个交易日"
                "相对 SPY 的超额收益是多少？"
            ),
            company="NVDA",
            event_as_of=date(2024, 8, 28),
            window_sessions=3,
            tags=("execute", "zh-CN", "held_out"),
        ),
        _stopped_case(
            case_id="nvda_unsupported_benchmark",
            split="held_out",
            query=(
                "As of 2024-08-28 calculate NVIDIA share repurchase "
                "event return versus QQQ for two trading days."
            ),
            status="CLARIFICATION_REQUIRED",
            route="temporal_rag",
            company="NVDA",
            event_as_of=date(2024, 8, 28),
            tags=("clarification", "benchmark", "held_out"),
        ),
        _stopped_case(
            case_id="nvda_window_over_limit",
            split="held_out",
            query=(
                "As of 2024-08-28 calculate NVIDIA share repurchase "
                "event return versus SPY for 5 trading days."
            ),
            status="CLARIFICATION_REQUIRED",
            route="temporal_rag",
            company="NVDA",
            event_as_of=date(2024, 8, 28),
            tags=("clarification", "tool_budget", "held_out"),
        ),
        _stopped_case(
            case_id="nvda_multimodal_route_deferred",
            split="held_out",
            query=(
                "As of 2024-08-28 inspect the filing chart and calculate "
                "NVIDIA excess return versus SPY."
            ),
            status="ROUTE_DEFERRED",
            route="multimodal",
            company="NVDA",
            event_as_of=date(2024, 8, 28),
            tags=("route_deferred", "multimodal", "held_out"),
        ),
        _stopped_case(
            case_id="missing_company_clarification",
            split="held_out",
            query=(
                "As of 2024-08-28 calculate the share repurchase event "
                "return versus SPY for two trading days."
            ),
            status="CLARIFICATION_REQUIRED",
            route="text_rag",
            company=None,
            event_as_of=date(2024, 8, 28),
            tags=("clarification", "missing_company", "held_out"),
        ),
    )
    return AgentEvalDataset(
        schema_version="1.0",
        dataset_id="single_agent_tools_foundation",
        dataset_version="single_agent_tools_foundation_v1",
        frozen_on=REFERENCE_DATE,
        config_version="single-agent-tools-v1",
        config_fingerprint=agent_fingerprint,
        controlled_config_version="controlled-online-retrieval-v1",
        controlled_config_fingerprint=controlled_fingerprint,
        cases=cases,
        company_count=2,
        adversarial_split_available=False,
        production_approved=False,
        generalization_claimable=False,
        limitations=(
            "This Dataset evaluates a deterministic planner and typed-tool "
            "contract over the frozen two-company foundation.",
            "Apple Cases are development and NVIDIA Cases preserve the "
            "existing company-held-out boundary; no third-company final test "
            "exists.",
            "The cancellation probe uses a deterministic blocking Adapter and "
            "does not represent production concurrency or restart recovery.",
        ),
    )


def _execute_case(
    *,
    case_id: str,
    split: Literal["development", "held_out"],
    query: str,
    company: Literal["AAPL", "NVDA"],
    event_as_of: date,
    window_sessions: int,
    tags: tuple[str, ...],
    document_types: tuple[Literal["10-K", "10-Q"], ...] = (),
    explicit_company: Literal["AAPL", "NVDA"] | None = None,
    explicit_as_of: date | None = None,
) -> AgentEvalCase:
    return AgentEvalCase(
        case_id=case_id,
        split=split,
        request=AgentPlannerRequest(
            raw_query=query,
            explicit_company_code=explicit_company,
            document_types=document_types,
            as_of=explicit_as_of,
            reference_date=REFERENCE_DATE,
        ),
        expected=AgentEvalExpectedOutcome(
            status="EXECUTE",
            route="agentic_mixed",
            company_code=company,
            event_as_of=event_as_of,
            window_sessions=window_sessions,
            tool_names=(
                "search_documents",
                "inspect_document_artifact",
                "query_market_data",
                "calculate_event_return",
            ),
            argument_previews=_expected_argument_previews(
                company=company,
                event_as_of=event_as_of,
                window_sessions=window_sessions,
                document_types=document_types,
            ),
        ),
        tags=tags,
        annotation_rationale=(
            "Manually frozen expected route, typed tools, and exact argument "
            "previews for the bounded M14 workflow."
        ),
    )


def _stopped_case(
    *,
    case_id: str,
    split: Literal["development", "held_out"],
    query: str,
    status: Literal[
        "DIRECT_RETRIEVAL",
        "CLARIFICATION_REQUIRED",
        "REFUSED",
        "ROUTE_DEFERRED",
    ],
    route: Literal[
        "text_rag",
        "temporal_rag",
        "agentic_mixed",
        "multimodal",
    ],
    company: Literal["AAPL", "NVDA"] | None,
    tags: tuple[str, ...],
    event_as_of: date | None = None,
) -> AgentEvalCase:
    return AgentEvalCase(
        case_id=case_id,
        split=split,
        request=AgentPlannerRequest(
            raw_query=query,
            reference_date=REFERENCE_DATE,
        ),
        expected=AgentEvalExpectedOutcome(
            status=status,
            route=route,
            company_code=company,
            event_as_of=event_as_of,
        ),
        tags=tags,
        annotation_rationale=(
            "Manually frozen stopped-state expectation; no tool execution is "
            "allowed for this Case."
        ),
    )


def _expected_argument_previews(
    *,
    company: Literal["AAPL", "NVDA"],
    event_as_of: date,
    window_sessions: int,
    document_types: tuple[Literal["10-K", "10-Q"], ...],
) -> tuple[dict[str, JsonValue], ...]:
    search_query = (
        f"As of {event_as_of.isoformat()}, what share repurchase activity, "
        f"authorization amount, and availability for repurchase did "
        f"{company} disclose?"
    )
    previews: tuple[dict[str, JsonValue], ...] = (
        {
            "query": search_query,
            "company_codes": [company],
            "as_of": event_as_of.isoformat(),
            "document_types": list(document_types),
        },
        {
            "search_call_id": "call_01_search_documents",
            "evidence_id": "$selected_event_evidence",
        },
        {
            "symbol": company,
            "benchmark": "SPY",
            "start_date": (event_as_of - timedelta(days=3)).isoformat(),
            "end_date": (event_as_of + timedelta(days=10)).isoformat(),
            "fields": ["adjusted_close"],
        },
        {
            "market_data_call_id": "call_03_query_market_data",
            "publication_date": "$current_document_published_date",
            "window_sessions": window_sessions,
            "method": "close_to_close_after_publication_v1",
        },
    )
    return previews


class _BlockingSearchAdapter:
    def __init__(self, *, started: Event, release: Event) -> None:
        self._started = started
        self._release = release
        self.calls = 0

    @property
    def name(self) -> ToolName:
        return "search_documents"

    def invoke(
        self,
        arguments: ToolInput,
        context: ToolExecutionContext,
    ) -> ToolOutput:
        del context
        self.calls += 1
        self._started.set()
        if not self._release.wait(timeout=5):
            raise AgentToolExecutionError(
                code="agent_eval_probe_release_timeout",
                message="cancellation probe did not release search",
            )
        if not isinstance(arguments, SearchDocumentsToolInput):
            raise AgentToolExecutionError(
                code="agent_eval_probe_input_invalid",
                message="cancellation probe received invalid search input",
            )
        quote = (
            "Capital Return Program: NVIDIA disclosed share repurchase "
            "activity and authorization availability."
        )
        return SearchDocumentsToolOutput(
            retrieval_trace_id="1" * 64,
            route="temporal_rag",
            company_code="NVDA",
            current_document_id="document_nvidia_fy2025_q2_10q",
            current_document_published_date=date(2024, 8, 28),
            context_fingerprint="2" * 64,
            coverage_status="COVERED",
            selected_evidence_id="E1",
            evidence_selection_strategy=(
                "current_document_ranked_lexical_guard_v1"
            ),
            evidence=(
                SearchToolEvidence(
                    evidence_id="E1",
                    retrieval_rank=1,
                    retrieval_score=0.0322580645,
                    document_id="document_nvidia_fy2025_q2_10q",
                    title="NVIDIA Corporation FY2025 Q2 Form 10-Q",
                    published_date=date(2024, 8, 28),
                    page_number=20,
                    section_path=("Capital Return Program",),
                    quote=quote,
                    source_spans=(
                        ToolSourceSpan(
                            block_id=(
                                "block_document_nvidia_fy2025_q2_10q_"
                                "p0020_b0008"
                            ),
                            page_index=19,
                            page_number=20,
                            start_char=0,
                            end_char=len(quote),
                            bbox=ToolRect(
                                x0=0.1,
                                y0=0.2,
                                x1=0.9,
                                y1=0.4,
                            ),
                        ),
                    ),
                    matched_event_terms=(
                        "repurchase",
                        "authorization",
                        "capital return",
                    ),
                ),
            ),
            assumptions=("Deterministic M14 cancellation probe.",),
        )


def _run_cancellation_probe(
    *,
    agent_config: SingleAgentConfig,
    controlled_config: ControlledRetrievalConfig,
    market_snapshot: FilingEventMarketSnapshot,
) -> AgentCancellationRecoveryResult:
    started = Event()
    release = Event()
    search = _BlockingSearchAdapter(started=started, release=release)
    registry = TypedToolRegistry(
        config=agent_config,
        adapters=(
            search,
            InspectDocumentArtifactToolAdapter(),
            QueryMarketDataToolAdapter(
                snapshot=market_snapshot,
                maximum_calendar_span_days=(
                    agent_config.market_data.maximum_calendar_span_days
                ),
            ),
            CalculateEventReturnToolAdapter(),
        ),
    )
    service = AgentTaskService(
        config=agent_config,
        retrieval_config=controlled_config,
        tool_registry=registry,
        clock=lambda: datetime(2026, 8, 4, 12, 0, tzinfo=UTC),
        id_factory=lambda: "f" * 32,
        execute_inline=False,
        maximum_concurrent_tasks=1,
    )
    try:
        created = service.create_task(
            AgentTaskCreateRequest(
                query=(
                    "As of 2024-08-28 calculate NVIDIA share repurchase "
                    "event return versus SPY for two trading days."
                ),
                filters=ResearchFilters(company_codes=["NVDA"]),
                mode="user",
            )
        )
        if not started.wait(timeout=3):
            raise RuntimeError("M14 cancellation probe did not start search")
        before = service.get_task(created.task_id)
        service.cancel_task(created.task_id)
        release.set()
        after = _wait_for_terminal(service, created.task_id)
        first_replay = service.get_events_after(
            created.task_id,
            after_sequence=0,
        )
        second_replay = service.get_events_after(
            created.task_id,
            after_sequence=0,
        )
        completed = tuple(
            call.call_id
            for call in after.tool_calls
            if call.status == "COMPLETED"
        )
        invocation_counts = {
            "search_documents": search.calls,
            "inspect_document_artifact": 0,
            "query_market_data": 0,
            "calculate_event_return": 0,
        }
        duplicate_execution = (
            search.calls != 1
            or first_replay != second_replay
            or tuple(event.sequence for event in first_replay)
            != tuple(range(1, len(first_replay) + 1))
        )
        snapshot_recovered = (
            after.latest_sequence == len(after.events)
            and after.events[-1].type == "task.cancelled"
            and len(first_replay) == len(after.events)
        )
        passed = (
            before.status in {"RETRIEVING", "TOOL_RUNNING"}
            and after.status == "CANCELLED"
            and completed == ("call_01_search_documents",)
            and not duplicate_execution
            and snapshot_recovered
        )
        return AgentCancellationRecoveryResult(
            case_id="cancel_after_search_started",
            status_before_cancel=before.status,
            status_after_cancel=after.status,
            completed_tool_call_ids=completed,
            tool_invocation_counts=invocation_counts,
            duplicate_tool_execution=duplicate_execution,
            snapshot_recovered=snapshot_recovered,
            passed=passed,
        )
    finally:
        release.set()
        service.close()


def _wait_for_terminal(
    service: AgentTaskService,
    task_id: str,
):
    for _ in range(200):
        snapshot = service.get_task(task_id)
        if snapshot.status in {
            "COMPLETED",
            "PARTIAL",
            "FAILED",
            "CANCELLED",
        }:
            return snapshot
        sleep(0.01)
    raise RuntimeError("M14 cancellation probe did not reach a terminal state")


def _validate_upstream(
    *,
    controlled_fingerprint: str,
    temporal_fingerprint: str,
    corpus_fingerprint: str,
    agent_fingerprint: str,
    market_fingerprint: str,
) -> None:
    if (
        controlled_fingerprint != EXPECTED_CONTROLLED_CONFIG_FINGERPRINT
        or temporal_fingerprint != EXPECTED_TEMPORAL_CONFIG_FINGERPRINT
        or corpus_fingerprint != EXPECTED_CORPUS_FINGERPRINT
        or agent_fingerprint != EXPECTED_AGENT_CONFIG_FINGERPRINT
        or market_fingerprint != EXPECTED_MARKET_DATA_FINGERPRINT
    ):
        raise ValueError("M14 upstream identity changed without a new version.")


def _validate_frozen_eval_identities(
    *,
    dataset_fingerprint: str,
    report_fingerprint: str,
    run_id: str,
) -> None:
    if (
        dataset_fingerprint != EXPECTED_DATASET_FINGERPRINT
        or report_fingerprint != EXPECTED_REPORT_FINGERPRINT
        or run_id != EXPECTED_RUN_ID
    ):
        raise ValueError("M14 Eval identity changed without a new freeze.")


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write the canonical M14 Dataset and Report before freezing IDs.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    main()
