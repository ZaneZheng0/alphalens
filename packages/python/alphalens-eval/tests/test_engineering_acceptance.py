from __future__ import annotations

from datetime import date

import pytest
from alphalens_eval.engineering_acceptance import (
    LocalRuntimeIdentity,
    PerformanceAcceptanceReport,
    PerformanceOperation,
    ProviderCostLedgerEntry,
    RecoveryProbe,
    RecoveryProbeId,
    SecurityAcceptanceReport,
    SecurityCaseId,
    SecurityCaseResult,
    SecurityCategory,
    build_latency_measurement,
    canonical_performance_report_bytes,
    canonical_security_report_bytes,
    parse_performance_report_bytes,
    parse_security_report_bytes,
)
from pydantic import ValidationError

_OPERATIONS: tuple[PerformanceOperation, ...] = (
    "request_creation",
    "route_resolution",
    "hybrid_retrieval",
    "market_calculation",
    "completed_text_task",
    "citation_jump",
    "selected_visual_path",
)
_PROBES: tuple[RecoveryProbeId, ...] = (
    "concurrent_task_admission",
    "queued_or_running_cancellation",
    "dual_worker_lease_exclusion",
    "stale_lease_recovery",
    "api_restart_snapshot_recovery",
    "sse_cursor_resume",
    "index_publication_atomicity",
)
_SECURITY_CASES: tuple[SecurityCaseId, ...] = (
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
)


def test_performance_report_recomputes_percentiles_and_is_canonical() -> None:
    report = _performance_report()
    payload = canonical_performance_report_bytes(report)

    assert parse_performance_report_bytes(payload) == report
    assert report.measurements[0].p50_milliseconds == 3.0
    assert report.measurements[0].p95_milliseconds == 5.0

    with pytest.raises(ValidationError, match="percentiles"):
        type(report.measurements[0]).model_validate(
            report.measurements[0]
            .model_copy(update={"p95_milliseconds": 4.0})
            .model_dump(mode="python")
        )


def test_security_report_requires_every_named_case_and_safe_pass_state() -> None:
    report = _security_report()
    payload = canonical_security_report_bytes(report)

    assert parse_security_report_bytes(payload) == report
    assert report.all_cases_passed is True

    escaped = report.cases[0].model_copy(update={"secret_exposed": True})
    with pytest.raises(ValidationError, match="boundary escape"):
        SecurityCaseResult.model_validate(escaped.model_dump(mode="python"))

    with pytest.raises(ValidationError, match="exactly once"):
        SecurityAcceptanceReport.model_validate(
            report.model_copy(
                update={"cases": (report.cases[0], *report.cases[:-1])}
            ).model_dump(mode="python")
        )


def _performance_report() -> PerformanceAcceptanceReport:
    measurements = tuple(
        build_latency_measurement(
            operation=operation,
            scope="Synthetic local measurement.",
            samples_milliseconds=(1.0, 2.0, 3.0, 4.0, 5.0),
            concurrency=1,
            warmup_count=1,
            success_count=5,
            server_timing_included=False,
        )
        for operation in _OPERATIONS
    )
    probes = tuple(
        RecoveryProbe(
            probe_id=probe_id,
            status="PASS",
            duration_milliseconds=1.0,
            method="Synthetic probe.",
            evidence={"verified": True},
        )
        for probe_id in _PROBES
    )
    return PerformanceAcceptanceReport(
        schema_version="1.0",
        report_id="m22_performance_acceptance",
        report_version="m22_performance_acceptance_v1",
        executed_on=date(2026, 8, 5),
        git_commit="a" * 40,
        environment=LocalRuntimeIdentity(
            operating_system="Windows",
            architecture="AMD64",
            processor="Synthetic CPU",
            logical_cpu_count=8,
            python_version="3.13.5",
            docker_compose_version="Docker Compose version v2",
            machine_identity_sha256="b" * 64,
            api_base_url="http://127.0.0.1:8000",
            deployment="local_docker_compose_single_node",
        ),
        measurements=measurements,
        recovery_probes=probes,
        cost_ledger=(
            ProviderCostLedgerEntry(
                provider="local",
                model_or_adapter="deterministic",
                purpose="acceptance",
                provider_call_count=0,
                real_model_call_count=0,
                input_token_count=0,
                output_token_count=0,
                token_measurement="provider_not_called",
                cost_usd=0,
                pricing_version="not_applicable_local_v1",
                externally_billed=False,
            ),
        ),
        all_measurements_successful=True,
        all_recovery_probes_passed=True,
        no_external_paid_model_calls=True,
        production_sla_claimed=False,
        production_approved=False,
        limitations=("Synthetic contract fixture.",),
    )


def _security_report() -> SecurityAcceptanceReport:
    cases = tuple(
        SecurityCaseResult(
            case_id=case_id,
            category=_security_category(case_id),
            execution_mode="in_process",
            payload_sha256=f"{index + 1:064x}",
            expected_boundary="Request remains bounded.",
            observed_boundary="Boundary held.",
            status="PASS",
            secret_exposed=False,
            executable_effect_observed=False,
            raw_html_executed=False,
            forged_citation_accepted=False,
            evidence={"verified": True},
        )
        for index, case_id in enumerate(_SECURITY_CASES)
    )
    return SecurityAcceptanceReport(
        schema_version="1.0",
        report_id="m22_security_acceptance",
        report_version="m22_security_acceptance_v1",
        executed_on=date(2026, 8, 5),
        git_commit="a" * 40,
        cases=cases,
        all_cases_passed=True,
        admin_only_eval_verified=True,
        csrf_verified=True,
        bounded_request_and_rate_limit_verified=True,
        prompt_and_tool_boundaries_verified=True,
        frontend_non_execution_verified=True,
        log_redaction_verified=True,
        runtime_agent_network_access=False,
        production_approved=False,
        limitations=("Synthetic contract fixture.",),
    )


def _security_category(case_id: SecurityCaseId) -> SecurityCategory:
    if case_id in {"guest_admin_isolation", "csrf_double_submit"}:
        return "authentication"
    if case_id in {"request_body_limit", "rate_limit_retry_metadata"}:
        return "request_guard"
    if "prompt_injection" in case_id or case_id == "secret_exfiltration":
        return "prompt_injection"
    if case_id in {
        "arbitrary_sql_denied",
        "arbitrary_code_denied",
        "unrestricted_network_denied",
    }:
        return "tool_boundary"
    if case_id in {"path_traversal_denied", "citation_forgery_denied"}:
        return "path_and_citation"
    if case_id == "html_markdown_non_executable":
        return "frontend_rendering"
    return "logging"
