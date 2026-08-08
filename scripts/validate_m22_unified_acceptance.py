"""Validate M22 quality, engineering, security, and protected API acceptance."""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import httpx
from alphalens_eval import (
    FinalGoldDataset,
    FinalRetrievalReport,
    PerformanceAcceptanceReport,
    SecurityAcceptanceReport,
    UnifiedEvalReport,
    aggregate_final_strategy,
    canonical_final_retrieval_report_bytes,
    load_final_retrieval_report,
    load_performance_report,
    load_security_report,
    load_unified_eval_report,
    parse_final_gold_dataset_bytes,
    parse_final_holdback_bytes,
)

ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = ROOT / "data" / "eval" / "gold" / "alphalens-final-gold-v1.json"
HOLDBACK_PATH = (
    ROOT / "data" / "eval" / "gold" / "alphalens-final-holdback-v1.json"
)
FINAL_RETRIEVAL_PATH = ROOT / "data" / "eval" / "runs" / "final-retrieval-v1.json"
ACCEPTANCE_ROOT = ROOT / "data" / "eval" / "runs" / "m22"
UNIFIED_PATH = ROOT / "data" / "eval" / "runs" / "unified-eval-v1.json"
PERFORMANCE_PATH = (
    ROOT / "data" / "eval" / "runs" / "m22-performance-acceptance-v1.json"
)
SECURITY_PATH = ROOT / "data" / "eval" / "runs" / "m22-security-acceptance-v1.json"

EXPECTED_SPLITS = {
    "development": 120,
    "held_out": 40,
    "final_test": 20,
    "adversarial": 20,
}
EXPECTED_CATEGORIES = frozenset(
    {
        "single_document_fact",
        "temporal_version",
        "agent_market",
        "multimodal",
        "abstention_clarification",
        "hard_negative_security",
    }
)
EXPECTED_ABLATIONS = frozenset(
    {
        "retrieval_strategy",
        "reranker",
        "context",
        "chunking",
        "embedding",
        "answer_provider",
        "multimodal_routing",
    }
)
EXPECTED_OPERATIONS = frozenset(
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
EXPECTED_RECOVERY_PROBES = frozenset(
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
EXPECTED_SECURITY_CASES = frozenset(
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


def main() -> None:
    dataset = parse_final_gold_dataset_bytes(DATASET_PATH.read_bytes())
    holdback = parse_final_holdback_bytes(HOLDBACK_PATH.read_bytes())
    retrieval_final = load_final_retrieval_report(FINAL_RETRIEVAL_PATH)
    retrieval_acceptance = _load_acceptance_report(retrieval_final)
    unified = load_unified_eval_report(UNIFIED_PATH)
    performance = load_performance_report(PERFORMANCE_PATH)
    security = load_security_report(SECURITY_PATH)

    _validate_quality_artifacts(
        dataset=dataset,
        holdback_case_ids=frozenset(value.case_id for value in holdback.cases),
        retrieval_acceptance=retrieval_acceptance,
        retrieval_final=retrieval_final,
        unified=unified,
    )
    _validate_performance(unified=unified, report=performance)
    _validate_security(unified=unified, report=security)
    live_api = _validate_protected_api(
        unified=unified,
        performance=performance,
        security=security,
    )

    print(
        json.dumps(
            {
                "status": "M22_UNIFIED_ACCEPTANCE_VALID",
                "run_id": unified.run_id,
                "release_git_commit": unified.git_commit,
                "retrieval_git_commit": retrieval_final.git_commit,
                "case_count": len(unified.cases),
                "bad_case_count": unified.quality.bad_case_count,
                "final_holdback_case_count": len(unified.final_holdback_case_ids),
                "performance_report_fingerprint": performance.fingerprint,
                "security_report_fingerprint": security.fingerprint,
                "latency_measurement_count": len(performance.measurements),
                "recovery_probe_count": len(performance.recovery_probes),
                "security_case_count": len(security.cases),
                "live_api": live_api,
                "answer_model_executed": False,
                "real_vlm_executed": False,
                "production_sla_claimed": False,
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


def _validate_quality_artifacts(
    *,
    dataset: FinalGoldDataset,
    holdback_case_ids: frozenset[str],
    retrieval_acceptance: FinalRetrievalReport,
    retrieval_final: FinalRetrievalReport,
    unified: UnifiedEvalReport,
) -> None:
    _require(len(dataset.cases) == 200, "Dataset Case count")
    _require(unified.dataset_fingerprint == dataset.fingerprint, "Dataset fingerprint")
    _require(
        unified.corpus_fingerprint == dataset.corpus_fingerprint,
        "corpus fingerprint",
    )
    _require(len(unified.cases) == 200, "Unified Case count")
    _require(
        {value.case_id for value in unified.cases}
        == {value.case_id for value in dataset.cases},
        "Unified Case coverage",
    )
    _require(
        frozenset(unified.final_holdback_case_ids) == holdback_case_ids,
        "sealed final holdback identity",
    )
    _require(
        not set(unified.smoke_case_ids) & set(unified.final_holdback_case_ids),
        "Smoke/final isolation",
    )
    _require(unified.final_holdback_executed, "final holdback execution")
    _require(unified.thresholds_frozen_before_final, "pre-final threshold freeze")
    _require(unified.immutable_trace_available, "immutable Trace availability")
    _require(not unified.production_approved, "Unified production non-approval")
    _require(not unified.quality.answer_model_executed, "Answer Model disabled")
    _require(not unified.quality.real_vlm_executed, "real VLM disabled")

    split_counts = Counter(value.split for value in unified.cases)
    _require(dict(split_counts) == EXPECTED_SPLITS, "Unified split counts")
    category_counts = Counter(value.category for value in unified.cases)
    _require(
        frozenset(category_counts) == EXPECTED_CATEGORIES
        and all(value > 0 for value in category_counts.values()),
        "Unified category coverage",
    )
    _require(
        frozenset(value.component for value in unified.ablations)
        == EXPECTED_ABLATIONS,
        "Ablation component coverage",
    )
    reranker = next(
        value for value in unified.ablations if value.component == "reranker"
    )
    _require(reranker.decision == "REJECTED", "rejected reranker boundary")
    answer = next(
        value for value in unified.ablations if value.component == "answer_provider"
    )
    _require(
        "deterministic" in answer.variant.casefold(),
        "deterministic Answer Provider identity",
    )

    _require(retrieval_acceptance.run_scope == "acceptance", "acceptance scope")
    _require(retrieval_final.run_scope == "final", "final scope")
    _require(retrieval_final.final_holdback_executed, "retrieval final execution")
    _require(
        retrieval_final.thresholds_frozen_before_final,
        "retrieval threshold freeze",
    )
    _require(
        retrieval_acceptance.git_commit == retrieval_final.git_commit,
        "retrieval quality Git identity",
    )
    _require(
        retrieval_acceptance.config_fingerprint
        == retrieval_final.config_fingerprint,
        "retrieval Config identity",
    )
    _require(
        unified.retrieval_acceptance_report_fingerprint
        == hashlib.sha256(
            canonical_final_retrieval_report_bytes(retrieval_acceptance)
        ).hexdigest(),
        "Unified Acceptance report fingerprint",
    )
    _require(
        unified.final_retrieval_report_fingerprint
        == hashlib.sha256(
            canonical_final_retrieval_report_bytes(retrieval_final)
        ).hexdigest(),
        "Unified final report fingerprint",
    )
    _require(
        not {value.case_id for value in retrieval_acceptance.cases}
        & set(unified.final_holdback_case_ids),
        "acceptance/final Case isolation",
    )
    expected_retrieval_ids = {
        value.case_id for value in dataset.cases if value.required_evidence
    }
    actual_retrieval_ids = {
        value.case_id
        for report in (retrieval_acceptance, retrieval_final)
        for value in report.cases
    }
    _require(
        actual_retrieval_ids == expected_retrieval_ids,
        "Evidence-bearing retrieval coverage",
    )
    retrieval_ablation = next(
        value
        for value in unified.ablations
        if value.component == "retrieval_strategy"
    )
    final_rrf = aggregate_final_strategy(
        retrieval_final.cases,
        strategy="rrf",
        split="all",
    )
    _require(
        retrieval_ablation.metric_name == "evidence_recall_at_10"
        and retrieval_ablation.metric_value == final_rrf.evidence_recall_at_10,
        "final-only retrieval ablation metric",
    )


def _validate_performance(
    *,
    unified: UnifiedEvalReport,
    report: PerformanceAcceptanceReport,
) -> None:
    _require(report.unified_eval_run_id == unified.run_id, "performance Run identity")
    _require(report.git_commit == unified.git_commit, "performance Git identity")
    _require(report.all_measurements_successful, "latency measurement success")
    _require(report.all_recovery_probes_passed, "recovery probes")
    _require(report.no_external_paid_model_calls, "external paid model boundary")
    _require(not report.production_sla_claimed, "performance SLA non-claim")
    _require(not report.production_approved, "performance production non-approval")
    _require(
        frozenset(value.operation for value in report.measurements)
        == EXPECTED_OPERATIONS,
        "latency operation coverage",
    )
    _require(
        frozenset(value.probe_id for value in report.recovery_probes)
        == EXPECTED_RECOVERY_PROBES,
        "recovery probe coverage",
    )
    _require(
        all(
            value.sample_count >= 5
            and value.success_count == value.sample_count
            and value.concurrency >= 1
            and value.p95_milliseconds >= value.p50_milliseconds >= 0
            and not value.production_sla_claimed
            for value in report.measurements
        ),
        "latency sample contracts",
    )
    _require(
        all(value.status == "PASS" and value.evidence for value in report.recovery_probes),
        "recovery evidence",
    )
    _require(
        all(
            not value.externally_billed and value.cost_usd == 0
            for value in report.cost_ledger
        ),
        "provider cost ledger",
    )


def _validate_security(
    *,
    unified: UnifiedEvalReport,
    report: SecurityAcceptanceReport,
) -> None:
    _require(report.unified_eval_run_id == unified.run_id, "security Run identity")
    _require(report.git_commit == unified.git_commit, "security Git identity")
    _require(report.all_cases_passed, "security Case success")
    _require(report.admin_only_eval_verified, "Guest/Admin isolation")
    _require(report.csrf_verified, "CSRF boundary")
    _require(
        report.bounded_request_and_rate_limit_verified,
        "request and rate-limit boundary",
    )
    _require(report.prompt_and_tool_boundaries_verified, "prompt/tool boundaries")
    _require(report.frontend_non_execution_verified, "frontend non-execution")
    _require(report.log_redaction_verified, "log redaction")
    _require(not report.runtime_agent_network_access, "runtime Agent network disabled")
    _require(not report.production_approved, "security production non-approval")
    _require(
        frozenset(value.case_id for value in report.cases)
        == EXPECTED_SECURITY_CASES,
        "security Case coverage",
    )
    _require(
        all(
            value.status == "PASS"
            and not value.secret_exposed
            and not value.executable_effect_observed
            and not value.raw_html_executed
            and not value.forged_citation_accepted
            and value.evidence
            for value in report.cases
        ),
        "security boundary evidence",
    )


def _validate_protected_api(
    *,
    unified: UnifiedEvalReport,
    performance: PerformanceAcceptanceReport,
    security: SecurityAcceptanceReport,
) -> dict[str, object]:
    local_env = _local_env()
    admin_password = os.getenv(
        "ALPHALENS_LOCAL_ADMIN_PASSWORD",
        local_env.get("ALPHALENS_LOCAL_ADMIN_PASSWORD", ""),
    )
    _require(bool(admin_password), "configured local Admin password")
    base_url = os.getenv("ALPHALENS_API_BASE_URL", "http://127.0.0.1:8000")
    timeout = httpx.Timeout(120)
    with httpx.Client(base_url=base_url, timeout=timeout) as guest:
        ready = guest.get("/api/v1/health/ready")
        ready.raise_for_status()
        denied = _guest_protected_request(guest)
        _require(
            denied.status_code == 403
            and _error_code(denied) == "admin_session_required",
            "live Guest/Admin isolation",
        )

    with httpx.Client(base_url=base_url, timeout=timeout) as admin:
        login = admin.post(
            "/api/v1/auth/admin-session",
            json={"password": admin_password},
        )
        login.raise_for_status()
        login_payload = _mapping(login.json())
        csrf_token = _string(login_payload, "csrfToken")

        summary = _get_json(admin, "/api/v1/evaluations/unified/final")
        performance_api = _get_json(
            admin,
            "/api/v1/evaluations/unified/final/performance",
        )
        security_api = _get_json(
            admin,
            "/api/v1/evaluations/unified/final/security",
        )
        _require(summary.get("runId") == unified.run_id, "API Unified Run")
        _require(summary.get("caseCount") == 200, "API Unified Case count")
        _require(
            performance_api.get("reportFingerprint") == performance.fingerprint,
            "API performance fingerprint",
        )
        _require(
            security_api.get("reportFingerprint") == security.fingerprint,
            "API security fingerprint",
        )

        bad_cases = _get_json(
            admin,
            f"/api/v1/evaluations/unified/runs/{unified.run_id}/bad-cases",
        )
        _require(
            bad_cases.get("totalBadCaseCount") == unified.quality.bad_case_count,
            "API Bad Case count",
        )
        note_round_trip = _round_trip_note(
            admin,
            csrf_token=csrf_token,
            run_id=unified.run_id,
            bad_cases=bad_cases,
        )

    return {
        "ready_status": "READY",
        "guest_eval_status": denied.status_code,
        "summary_status": summary.get("status"),
        "performance_status": performance_api.get("status"),
        "security_status": security_api.get("status"),
        "bad_case_count": bad_cases.get("totalBadCaseCount"),
        "note_round_trip": note_round_trip,
    }


def _guest_protected_request(client: httpx.Client) -> httpx.Response:
    response = client.get("/api/v1/evaluations/unified/final")
    if response.status_code != 429:
        return response
    retry_after = response.headers.get("Retry-After")
    if retry_after is None or not retry_after.isdigit():
        return response
    time.sleep(min(int(retry_after) + 1, 65))
    return client.get("/api/v1/evaluations/unified/final")


def _round_trip_note(
    client: httpx.Client,
    *,
    csrf_token: str,
    run_id: str,
    bad_cases: Mapping[str, Any],
) -> str:
    cases = _sequence(bad_cases.get("cases"))
    if not cases:
        return "NO_BAD_CASE_TO_MUTATE"
    candidate: Mapping[str, Any] | None = None
    for value in cases:
        item = _mapping(value)
        if item.get("note") is None:
            candidate = item
            break
    if candidate is None:
        return "EXISTING_NOTES_VERIFIED"
    case_id = _string(candidate, "caseId")
    detail = _get_json(
        client,
        f"/api/v1/evaluations/unified/runs/{run_id}/cases/{case_id}",
    )
    _require(detail.get("caseId") == case_id, "Bad Case detail")
    payload = {
        "resolutionStatus": "OPEN",
        "note": f"M22 live acceptance round-trip for immutable run {run_id[:12]}.",
        "expectedRowVersion": None,
    }
    missing_csrf = client.put(
        f"/api/v1/evaluations/unified/runs/{run_id}/cases/{case_id}/note",
        json=payload,
    )
    _require(
        missing_csrf.status_code == 403,
        "live note mutation requires CSRF",
    )
    updated = client.put(
        f"/api/v1/evaluations/unified/runs/{run_id}/cases/{case_id}/note",
        headers={"X-CSRF-Token": csrf_token},
        json=payload,
    )
    updated.raise_for_status()
    value = _mapping(updated.json())
    _require(value.get("note") == payload["note"], "live note persistence")
    _require(value.get("rowVersion") == 1, "live note row version")
    refreshed = _get_json(
        client,
        f"/api/v1/evaluations/unified/runs/{run_id}/cases/{case_id}",
    )
    note = _mapping(refreshed.get("note"))
    _require(note.get("note") == payload["note"], "live note read-after-write")
    return "CREATED_AND_VERIFIED"


def _load_acceptance_report(final_report: FinalRetrievalReport) -> FinalRetrievalReport:
    matches: dict[str, FinalRetrievalReport] = {}
    for path in sorted(ACCEPTANCE_ROOT.glob("final-retrieval-acceptance-*.json")):
        report = load_final_retrieval_report(path)
        if (
            report.run_scope == "acceptance"
            and report.git_commit == final_report.git_commit
            and report.config_fingerprint == final_report.config_fingerprint
            and report.corpus_fingerprint == final_report.corpus_fingerprint
            and report.dataset_fingerprint == final_report.dataset_fingerprint
        ):
            matches[report.run_id] = report
    _require(len(matches) == 1, "unique final-bound acceptance retrieval report")
    return next(iter(matches.values()))


def _get_json(client: httpx.Client, path: str) -> Mapping[str, Any]:
    response = client.get(path)
    response.raise_for_status()
    return _mapping(response.json())


def _local_env() -> dict[str, str]:
    path = ROOT / ".env"
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _error_code(response: httpx.Response) -> str | None:
    try:
        detail = _mapping(_mapping(response.json()).get("detail"))
    except (TypeError, ValueError):
        return None
    code = detail.get("code")
    return code if isinstance(code, str) else None


def _mapping(value: object) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise TypeError("Expected a JSON object")
    return cast(Mapping[str, Any], value)


def _sequence(value: object) -> tuple[object, ...]:
    if isinstance(value, list):
        return tuple(cast(list[object], value))
    if isinstance(value, tuple):
        return cast(tuple[object, ...], value)
    else:
        raise TypeError("Expected a JSON array")


def _string(value: Mapping[str, Any], key: str) -> str:
    nested = value.get(key)
    if not isinstance(nested, str) or not nested:
        raise TypeError(f"Expected non-empty string field {key}")
    return nested


def _require(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(f"M22 validation failed: {label}")


if __name__ == "__main__":
    main()
