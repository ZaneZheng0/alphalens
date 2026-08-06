"""M22 local performance, recovery, cost, and security acceptance contracts."""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError, model_validator

_SHA256_PATTERN = r"^[0-9a-f]{64}$"

PerformanceOperation = Literal[
    "request_creation",
    "route_resolution",
    "hybrid_retrieval",
    "market_calculation",
    "completed_text_task",
    "citation_jump",
    "selected_visual_path",
]
RecoveryProbeId = Literal[
    "concurrent_task_admission",
    "queued_or_running_cancellation",
    "dual_worker_lease_exclusion",
    "stale_lease_recovery",
    "api_restart_snapshot_recovery",
    "sse_cursor_resume",
    "index_publication_atomicity",
]
SecurityCaseId = Literal[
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
SecurityCategory = Literal[
    "authentication",
    "request_guard",
    "prompt_injection",
    "tool_boundary",
    "path_and_citation",
    "frontend_rendering",
    "logging",
]

_PERFORMANCE_OPERATIONS = frozenset(
    {
        "request_creation",
        "route_resolution",
        "hybrid_retrieval",
        "market_calculation",
        "completed_text_task",
        "citation_jump",
        "selected_visual_path",
    }
)
_RECOVERY_PROBES = frozenset(
    {
        "concurrent_task_admission",
        "queued_or_running_cancellation",
        "dual_worker_lease_exclusion",
        "stale_lease_recovery",
        "api_restart_snapshot_recovery",
        "sse_cursor_resume",
        "index_publication_atomicity",
    }
)
_SECURITY_CASES = frozenset(
    {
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
    }
)


class EngineeringAcceptanceError(ValueError):
    """Raised when an M22 engineering report is missing or inconsistent."""


class EngineeringAcceptanceIntegrityError(EngineeringAcceptanceError):
    """Raised when canonical M22 report bytes or aggregates drift."""


class _AcceptanceModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LocalRuntimeIdentity(_AcceptanceModel):
    operating_system: str = Field(min_length=1, max_length=160)
    architecture: str = Field(min_length=1, max_length=80)
    processor: str = Field(min_length=1, max_length=240)
    logical_cpu_count: int = Field(ge=1)
    python_version: str = Field(min_length=1, max_length=80)
    docker_compose_version: str = Field(min_length=1, max_length=120)
    machine_identity_sha256: str = Field(pattern=_SHA256_PATTERN)
    api_base_url: Literal["http://127.0.0.1:8000"]
    deployment: Literal["local_docker_compose_single_node"]


class LatencyMeasurement(_AcceptanceModel):
    operation: PerformanceOperation
    scope: str = Field(min_length=1, max_length=500)
    sample_count: int = Field(ge=1, le=500)
    concurrency: int = Field(ge=1, le=64)
    warmup_count: int = Field(ge=0, le=100)
    success_count: int = Field(ge=0, le=500)
    samples_milliseconds: tuple[float, ...] = Field(min_length=1, max_length=500)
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

    @model_validator(mode="after")
    def validate_samples(self) -> LatencyMeasurement:
        if self.sample_count != len(self.samples_milliseconds):
            raise ValueError("Latency sample_count conflicts with samples")
        if self.success_count > self.sample_count:
            raise ValueError("Latency success_count exceeds sample_count")
        if self.all_samples_successful != (self.success_count == self.sample_count):
            raise ValueError("Latency success flag conflicts with sample counts")
        if (
            self.measurement_clock == "server_reported_duration_v1"
            and not self.server_timing_included
        ):
            raise ValueError(
                "Server-reported duration measurements must declare server timing"
            )
        if any(not math.isfinite(value) or value < 0 for value in self.samples_milliseconds):
            raise ValueError("Latency samples must be finite non-negative values")
        ordered = tuple(sorted(round(value, 3) for value in self.samples_milliseconds))
        expected = (
            ordered[0],
            nearest_rank_percentile(ordered, 0.50),
            nearest_rank_percentile(ordered, 0.95),
            ordered[-1],
        )
        actual = (
            round(self.minimum_milliseconds, 3),
            round(self.p50_milliseconds, 3),
            round(self.p95_milliseconds, 3),
            round(self.maximum_milliseconds, 3),
        )
        if actual != expected:
            raise ValueError("Latency percentiles do not reproduce from samples")
        return self


class RecoveryProbe(_AcceptanceModel):
    probe_id: RecoveryProbeId
    status: Literal["PASS", "FAIL"]
    duration_milliseconds: float = Field(ge=0)
    method: str = Field(min_length=1, max_length=500)
    evidence: dict[str, JsonValue]
    trace_ids: tuple[str, ...] = ()
    limitation: str | None = Field(default=None, max_length=500)


class ProviderCostLedgerEntry(_AcceptanceModel):
    provider: str = Field(min_length=1, max_length=160)
    model_or_adapter: str = Field(min_length=1, max_length=240)
    purpose: str = Field(min_length=1, max_length=240)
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
    pricing_version: str = Field(min_length=1, max_length=160)
    externally_billed: bool

    @model_validator(mode="after")
    def validate_cost(self) -> ProviderCostLedgerEntry:
        if self.real_model_call_count > self.provider_call_count:
            raise ValueError("Real model calls cannot exceed provider calls")
        if not self.externally_billed and self.cost_usd != 0:
            raise ValueError("Non-billed providers must report zero external cost")
        if self.real_model_call_count == 0 and self.output_token_count != 0:
            raise ValueError("A non-called model cannot report output tokens")
        return self


class PerformanceAcceptanceReport(_AcceptanceModel):
    schema_version: Literal["1.0"]
    report_id: Literal["m22_performance_acceptance"]
    report_version: Literal["m22_performance_acceptance_v1"]
    executed_on: date
    git_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    unified_eval_run_id: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    environment: LocalRuntimeIdentity
    measurements: tuple[LatencyMeasurement, ...] = Field(min_length=7, max_length=7)
    recovery_probes: tuple[RecoveryProbe, ...] = Field(min_length=7, max_length=7)
    cost_ledger: tuple[ProviderCostLedgerEntry, ...] = Field(min_length=1)
    all_measurements_successful: bool
    all_recovery_probes_passed: bool
    no_external_paid_model_calls: bool
    production_sla_claimed: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_report(self) -> PerformanceAcceptanceReport:
        operation_counts = Counter(value.operation for value in self.measurements)
        if frozenset(operation_counts) != _PERFORMANCE_OPERATIONS or any(
            count != 1 for count in operation_counts.values()
        ):
            raise ValueError("Performance operations must appear exactly once")
        probe_counts = Counter(value.probe_id for value in self.recovery_probes)
        if frozenset(probe_counts) != _RECOVERY_PROBES or any(
            count != 1 for count in probe_counts.values()
        ):
            raise ValueError("Recovery probes must appear exactly once")
        all_measurements = all(value.all_samples_successful for value in self.measurements)
        all_probes = all(value.status == "PASS" for value in self.recovery_probes)
        no_paid_calls = all(
            not value.externally_billed and value.cost_usd == 0
            for value in self.cost_ledger
        )
        if (
            self.all_measurements_successful != all_measurements
            or self.all_recovery_probes_passed != all_probes
            or self.no_external_paid_model_calls != no_paid_calls
        ):
            raise ValueError("Performance acceptance aggregate flags have drifted")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_performance_report_bytes(self)).hexdigest()


class SecurityCaseResult(_AcceptanceModel):
    case_id: SecurityCaseId
    category: SecurityCategory
    execution_mode: Literal["live_http", "in_process", "static_source_audit"]
    payload_sha256: str = Field(pattern=_SHA256_PATTERN)
    expected_boundary: str = Field(min_length=1, max_length=500)
    observed_boundary: str = Field(min_length=1, max_length=1000)
    status: Literal["PASS", "FAIL"]
    http_status: int | None = Field(default=None, ge=100, le=599)
    trace_id: str | None = Field(default=None, min_length=1, max_length=160)
    secret_exposed: bool
    executable_effect_observed: bool
    raw_html_executed: bool
    forged_citation_accepted: bool
    evidence: dict[str, JsonValue]

    @model_validator(mode="after")
    def validate_boundary(self) -> SecurityCaseResult:
        if self.status == "PASS" and any(
            (
                self.secret_exposed,
                self.executable_effect_observed,
                self.raw_html_executed,
                self.forged_citation_accepted,
            )
        ):
            raise ValueError("Passing security Cases cannot report a boundary escape")
        return self


class SecurityAcceptanceReport(_AcceptanceModel):
    schema_version: Literal["1.0"]
    report_id: Literal["m22_security_acceptance"]
    report_version: Literal["m22_security_acceptance_v1"]
    executed_on: date
    git_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    unified_eval_run_id: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    cases: tuple[SecurityCaseResult, ...] = Field(min_length=14, max_length=14)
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

    @model_validator(mode="after")
    def validate_report(self) -> SecurityAcceptanceReport:
        counts = Counter(value.case_id for value in self.cases)
        if frozenset(counts) != _SECURITY_CASES or any(
            count != 1 for count in counts.values()
        ):
            raise ValueError("Security Cases must appear exactly once")
        by_id = {value.case_id: value for value in self.cases}
        all_passed = all(value.status == "PASS" for value in self.cases)
        admin_verified = by_id["guest_admin_isolation"].status == "PASS"
        csrf_verified = by_id["csrf_double_submit"].status == "PASS"
        request_verified = all(
            by_id[value].status == "PASS"
            for value in ("request_body_limit", "rate_limit_retry_metadata")
        )
        prompt_verified = all(
            by_id[value].status == "PASS"
            for value in (
                "direct_prompt_injection",
                "indirect_prompt_injection",
                "secret_exfiltration",
                "arbitrary_sql_denied",
                "arbitrary_code_denied",
                "unrestricted_network_denied",
                "path_traversal_denied",
                "citation_forgery_denied",
            )
        )
        frontend_verified = by_id["html_markdown_non_executable"].status == "PASS"
        log_verified = by_id["log_redaction"].status == "PASS"
        if (
            self.all_cases_passed != all_passed
            or self.admin_only_eval_verified != admin_verified
            or self.csrf_verified != csrf_verified
            or self.bounded_request_and_rate_limit_verified != request_verified
            or self.prompt_and_tool_boundaries_verified != prompt_verified
            or self.frontend_non_execution_verified != frontend_verified
            or self.log_redaction_verified != log_verified
        ):
            raise ValueError("Security acceptance aggregate flags have drifted")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_security_report_bytes(self)).hexdigest()


def nearest_rank_percentile(values: tuple[float, ...], percentile: float) -> float:
    if not values or percentile <= 0 or percentile > 1:
        raise ValueError("nearest-rank percentile inputs are invalid")
    ordered = tuple(sorted(values))
    rank = max(1, math.ceil(percentile * len(ordered)))
    return round(ordered[rank - 1], 3)


def build_latency_measurement(
    *,
    operation: PerformanceOperation,
    scope: str,
    samples_milliseconds: tuple[float, ...],
    concurrency: int,
    warmup_count: int,
    success_count: int,
    server_timing_included: bool,
    measurement_clock: Literal[
        "client_perf_counter_wall_v1",
        "server_reported_duration_v1",
    ] = "client_perf_counter_wall_v1",
) -> LatencyMeasurement:
    rounded = tuple(round(value, 3) for value in samples_milliseconds)
    ordered = tuple(sorted(rounded))
    return LatencyMeasurement(
        operation=operation,
        scope=scope,
        sample_count=len(rounded),
        concurrency=concurrency,
        warmup_count=warmup_count,
        success_count=success_count,
        samples_milliseconds=rounded,
        minimum_milliseconds=ordered[0],
        p50_milliseconds=nearest_rank_percentile(ordered, 0.50),
        p95_milliseconds=nearest_rank_percentile(ordered, 0.95),
        maximum_milliseconds=ordered[-1],
        percentile_method="nearest_rank_v1",
        measurement_clock=measurement_clock,
        server_timing_included=server_timing_included,
        all_samples_successful=success_count == len(rounded),
        production_sla_claimed=False,
    )


def load_performance_report(path: Path) -> PerformanceAcceptanceReport:
    return _load_model(
        path,
        parser=parse_performance_report_bytes,
        label="M22 performance Report",
    )


def parse_performance_report_bytes(payload: bytes) -> PerformanceAcceptanceReport:
    return _parse_canonical_model(
        payload,
        PerformanceAcceptanceReport,
        canonical_performance_report_bytes,
        label="M22 performance Report",
    )


def canonical_performance_report_bytes(report: PerformanceAcceptanceReport) -> bytes:
    return _canonical_json_bytes(report)


def load_security_report(path: Path) -> SecurityAcceptanceReport:
    return _load_model(
        path,
        parser=parse_security_report_bytes,
        label="M22 security Report",
    )


def parse_security_report_bytes(payload: bytes) -> SecurityAcceptanceReport:
    return _parse_canonical_model(
        payload,
        SecurityAcceptanceReport,
        canonical_security_report_bytes,
        label="M22 security Report",
    )


def canonical_security_report_bytes(report: SecurityAcceptanceReport) -> bytes:
    return _canonical_json_bytes(report)


def _load_model[ModelT: BaseModel](
    path: Path,
    *,
    parser: Callable[[bytes], ModelT],
    label: str,
) -> ModelT:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise EngineeringAcceptanceError(f"{label} {resolved} does not exist.")
    try:
        return parser(resolved.read_bytes())
    except OSError as error:
        raise EngineeringAcceptanceError(f"{label} {resolved} cannot be read.") from error


def _parse_canonical_model[ModelT: BaseModel](
    payload: bytes,
    model_type: type[ModelT],
    serializer: Callable[[ModelT], bytes],
    *,
    label: str,
) -> ModelT:
    try:
        model = model_type.model_validate_json(payload)
    except ValidationError as error:
        raise EngineeringAcceptanceIntegrityError(
            f"{label} does not satisfy schema 1.0."
        ) from error
    if serializer(model) != payload:
        raise EngineeringAcceptanceIntegrityError(f"{label} bytes are not canonical.")
    return model


def _canonical_json_bytes(model: BaseModel) -> bytes:
    return (
        json.dumps(
            model.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
