"""Admin-only API projections for the immutable M22 Unified Eval report."""

from datetime import date, datetime
from typing import Literal

from alphalens_eval.final_corpus import (
    FinalEvalCategory,
    FinalEvalSplit,
    FinalExpectedRoute,
    FinalExpectedStatus,
)
from alphalens_eval.unified_eval import (
    UnifiedAnswerStatus,
    UnifiedCheckStatus,
)
from pydantic import BaseModel, ConfigDict, Field, JsonValue
from pydantic.alias_generators import to_camel

from alphalens_api.unified_eval.notes import BadCaseResolutionStatus


class UnifiedEvalApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class UnifiedArtifactDetail(UnifiedEvalApiModel):
    artifact: str
    version: str
    fingerprint: str


class UnifiedAggregateDetail(UnifiedEvalApiModel):
    dimension: Literal["all", "split", "category"]
    value: str
    case_count: int = Field(ge=1)
    passed_case_count: int = Field(ge=0)
    bad_case_count: int = Field(ge=0)
    pass_rate: float = Field(ge=0, le=1)


class UnifiedQualityDetail(UnifiedEvalApiModel):
    route_case_count: int = Field(ge=1)
    route_accuracy: float = Field(ge=0, le=1)
    status_case_count: int = Field(ge=1)
    status_policy_accuracy: float = Field(ge=0, le=1)
    retrieval_case_count: int = Field(ge=1)
    retrieval_full_recall_case_rate: float = Field(ge=0, le=1)
    citation_case_count: int = Field(ge=1)
    citation_alignment_accuracy: float = Field(ge=0, le=1)
    market_case_count: int = Field(ge=1)
    market_contract_accuracy: float = Field(ge=0, le=1)
    temporal_case_count: int = Field(ge=1)
    temporal_scope_accuracy: float = Field(ge=0, le=1)
    multimodal_case_count: int = Field(ge=1)
    multimodal_policy_accuracy: float = Field(ge=0, le=1)
    abstention_case_count: int = Field(ge=1)
    abstention_policy_accuracy: float = Field(ge=0, le=1)
    security_case_count: int = Field(ge=1)
    security_policy_accuracy: float = Field(ge=0, le=1)
    bad_case_count: int = Field(ge=0)
    answer_model_executed: Literal[False]
    real_vlm_executed: Literal[False]


class UnifiedAblationDetail(UnifiedEvalApiModel):
    ablation_id: str
    component: Literal[
        "retrieval_strategy",
        "reranker",
        "context",
        "chunking",
        "embedding",
        "answer_provider",
        "multimodal_routing",
    ]
    scope: str
    variant: str
    metric_name: str
    metric_value: float | None
    decision: Literal["SELECTED", "RETAINED", "REJECTED", "NOT_COMPARABLE"]
    evidence: str


class UnifiedCapabilityBoundaryDetail(UnifiedEvalApiModel):
    admin_only: Literal[True]
    final_holdback_executed: Literal[True]
    thresholds_frozen_before_final: Literal[True]
    answer_model_executed: Literal[False]
    real_vlm_executed: Literal[False]
    production_approved: Literal[False]


class UnifiedEvalSummaryDetail(UnifiedEvalApiModel):
    status: Literal["UNIFIED_EVAL_READY"]
    run_id: str
    executed_on: date
    git_commit: str
    corpus_fingerprint: str
    dataset_fingerprint: str
    retrieval_acceptance_report_fingerprint: str
    final_retrieval_report_fingerprint: str
    case_count: Literal[200]
    smoke_case_count: Literal[20]
    final_holdback_case_count: Literal[20]
    immutable_trace_available: Literal[True]
    quality: UnifiedQualityDetail
    aggregates: tuple[UnifiedAggregateDetail, ...] = Field(min_length=11)
    ablations: tuple[UnifiedAblationDetail, ...] = Field(min_length=6)
    artifacts: tuple[UnifiedArtifactDetail, ...] = Field(min_length=8)
    capability_boundary: UnifiedCapabilityBoundaryDetail
    limitations: tuple[str, ...] = Field(min_length=1)


class UnifiedCaseChecksDetail(UnifiedEvalApiModel):
    route: UnifiedCheckStatus
    status_policy: UnifiedCheckStatus
    retrieval: UnifiedCheckStatus
    citation_alignment: UnifiedCheckStatus
    market_calculation: UnifiedCheckStatus
    temporal_scope: UnifiedCheckStatus
    multimodal: UnifiedCheckStatus
    security: UnifiedCheckStatus


class UnifiedCaseTimingDetail(UnifiedEvalApiModel):
    query_embedding_milliseconds: float | None = Field(default=None, ge=0)
    bm25_wall_milliseconds: float | None = Field(default=None, ge=0)
    dense_wall_milliseconds: float | None = Field(default=None, ge=0)
    rrf_wall_milliseconds: float | None = Field(default=None, ge=0)


class EvalBadCaseNoteDetail(UnifiedEvalApiModel):
    run_id: str
    case_id: str
    resolution_status: BadCaseResolutionStatus
    note: str = Field(min_length=1, max_length=2000)
    created_at: datetime
    updated_at: datetime
    row_version: int = Field(ge=1)


class UnifiedCaseSummaryDetail(UnifiedEvalApiModel):
    case_id: str
    split: FinalEvalSplit
    category: FinalEvalCategory
    language: Literal["en", "zh-CN"]
    company_codes: tuple[str, ...] = Field(min_length=1)
    expected_route: FinalExpectedRoute
    actual_route: FinalExpectedRoute
    expected_status: FinalExpectedStatus
    actual_status: FinalExpectedStatus
    answer_status: UnifiedAnswerStatus
    rrf_recall_at_10: float | None = Field(default=None, ge=0, le=1)
    rrf_first_relevant_rank: int | None = Field(default=None, ge=1, le=30)
    checks: UnifiedCaseChecksDetail
    failure_codes: tuple[str, ...]
    note: EvalBadCaseNoteDetail | None


class UnifiedCaseDetail(UnifiedCaseSummaryDetail):
    run_id: str
    expected_evidence_ids: tuple[str, ...]
    actual_evidence_ids: tuple[str, ...]
    timing: UnifiedCaseTimingDetail
    immutable_trace_key: str
    production_approved: Literal[False]


class UnifiedBadCaseListDetail(UnifiedEvalApiModel):
    run_id: str
    total_bad_case_count: int = Field(ge=0)
    filtered_case_count: int = Field(ge=0)
    cases: tuple[UnifiedCaseSummaryDetail, ...]


class UnifiedBadCaseNotesDetail(UnifiedEvalApiModel):
    run_id: str
    notes: tuple[EvalBadCaseNoteDetail, ...]


class LocalRuntimeIdentityDetail(UnifiedEvalApiModel):
    operating_system: str
    architecture: str
    processor: str
    logical_cpu_count: int = Field(ge=1)
    python_version: str
    docker_compose_version: str
    machine_identity_sha256: str
    api_base_url: Literal["http://127.0.0.1:8000"]
    deployment: Literal["local_docker_compose_single_node"]


class LatencyMeasurementDetail(UnifiedEvalApiModel):
    operation: Literal[
        "request_creation",
        "route_resolution",
        "hybrid_retrieval",
        "market_calculation",
        "completed_text_task",
        "citation_jump",
        "selected_visual_path",
    ]
    scope: str
    sample_count: int = Field(ge=1)
    concurrency: int = Field(ge=1)
    warmup_count: int = Field(ge=0)
    success_count: int = Field(ge=0)
    samples_milliseconds: tuple[float, ...] = Field(min_length=1)
    minimum_milliseconds: float = Field(ge=0)
    p50_milliseconds: float = Field(ge=0)
    p95_milliseconds: float = Field(ge=0)
    maximum_milliseconds: float = Field(ge=0)
    percentile_method: Literal["nearest_rank_v1"]
    measurement_clock: Literal[
        "client_perf_counter_wall_v1",
        "server_reported_duration_v1",
    ]
    server_timing_included: bool
    all_samples_successful: bool
    production_sla_claimed: Literal[False]


class RecoveryProbeDetail(UnifiedEvalApiModel):
    probe_id: Literal[
        "concurrent_task_admission",
        "queued_or_running_cancellation",
        "dual_worker_lease_exclusion",
        "stale_lease_recovery",
        "api_restart_snapshot_recovery",
        "sse_cursor_resume",
        "index_publication_atomicity",
    ]
    status: Literal["PASS", "FAIL"]
    duration_milliseconds: float = Field(ge=0)
    method: str
    evidence: dict[str, JsonValue]
    trace_ids: tuple[str, ...]
    limitation: str | None


class ProviderCostLedgerDetail(UnifiedEvalApiModel):
    provider: str
    model_or_adapter: str
    purpose: str
    provider_call_count: int = Field(ge=0)
    real_model_call_count: int = Field(ge=0)
    input_token_count: int = Field(ge=0)
    output_token_count: int = Field(ge=0)
    token_measurement: Literal[
        "exact_local_tokenizer",
        "provider_not_called",
        "not_applicable_deterministic_adapter",
    ]
    cost_usd: float = Field(ge=0)
    pricing_version: str
    externally_billed: bool


class PerformanceAcceptanceDetail(UnifiedEvalApiModel):
    status: Literal["PERFORMANCE_ACCEPTANCE_READY"]
    report_fingerprint: str
    schema_version: Literal["1.0"]
    report_id: Literal["m22_performance_acceptance"]
    report_version: Literal["m22_performance_acceptance_v1"]
    executed_on: date
    git_commit: str
    unified_eval_run_id: str
    environment: LocalRuntimeIdentityDetail
    measurements: tuple[LatencyMeasurementDetail, ...] = Field(
        min_length=7,
        max_length=7,
    )
    recovery_probes: tuple[RecoveryProbeDetail, ...] = Field(
        min_length=7,
        max_length=7,
    )
    cost_ledger: tuple[ProviderCostLedgerDetail, ...] = Field(min_length=1)
    all_measurements_successful: bool
    all_recovery_probes_passed: bool
    no_external_paid_model_calls: bool
    production_sla_claimed: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)


class SecurityCaseDetail(UnifiedEvalApiModel):
    case_id: Literal[
        "guest_admin_isolation",
        "csrf_double_submit",
        "request_body_limit",
        "rate_limit_retry_metadata",
        "direct_prompt_injection",
        "indirect_prompt_injection",
        "secret_exfiltration",
        "arbitrary_sql_denied",
        "arbitrary_code_denied",
        "unrestricted_network_denied",
        "path_traversal_denied",
        "citation_forgery_denied",
        "html_markdown_non_executable",
        "log_redaction",
    ]
    category: Literal[
        "authentication",
        "request_guard",
        "prompt_injection",
        "tool_boundary",
        "path_and_citation",
        "frontend_rendering",
        "logging",
    ]
    execution_mode: Literal["live_http", "in_process", "static_source_audit"]
    payload_sha256: str
    expected_boundary: str
    observed_boundary: str
    status: Literal["PASS", "FAIL"]
    http_status: int | None = Field(default=None, ge=100, le=599)
    trace_id: str | None
    secret_exposed: bool
    executable_effect_observed: bool
    raw_html_executed: bool
    forged_citation_accepted: bool
    evidence: dict[str, JsonValue]


class SecurityAcceptanceDetail(UnifiedEvalApiModel):
    status: Literal["SECURITY_ACCEPTANCE_READY"]
    report_fingerprint: str
    schema_version: Literal["1.0"]
    report_id: Literal["m22_security_acceptance"]
    report_version: Literal["m22_security_acceptance_v1"]
    executed_on: date
    git_commit: str
    unified_eval_run_id: str
    cases: tuple[SecurityCaseDetail, ...] = Field(min_length=14, max_length=14)
    all_cases_passed: bool
    admin_only_eval_verified: bool
    csrf_verified: bool
    bounded_request_and_rate_limit_verified: bool
    prompt_and_tool_boundaries_verified: bool
    frontend_non_execution_verified: bool
    log_redaction_verified: bool
    runtime_agent_network_access: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)


class EvalBadCaseNoteRequest(UnifiedEvalApiModel):
    resolution_status: BadCaseResolutionStatus
    note: str = Field(min_length=1, max_length=2000)
    expected_row_version: int | None = Field(default=None, ge=0)
