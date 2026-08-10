from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Literal

import pytest
from alphalens_api.database import create_database_engine, create_session_factory
from alphalens_api.security.router import create_security_router, require_admin_session
from alphalens_api.security.sessions import CSRF_HEADER_NAME, LocalSessionService
from alphalens_api.unified_eval.notes import (
    EvalBadCaseNoteConflict,
    EvalBadCaseNoteRepository,
    EvalBadCaseNoteRow,
)
from alphalens_api.unified_eval.router import create_unified_eval_router
from alphalens_api.unified_eval.service import UnifiedEvalRunNotFound, UnifiedEvalService
from alphalens_eval import (
    FinalCaseRankingMetrics,
    FinalGoldCase,
    FinalRetrievalCaseResult,
    FinalStrategyCaseResult,
    LocalRuntimeIdentity,
    PerformanceAcceptanceReport,
    ProviderCostLedgerEntry,
    RecoveryProbe,
    SecurityAcceptanceReport,
    SecurityCaseResult,
    UnifiedAblationResult,
    UnifiedEvalReport,
    aggregate_unified_cases,
    artifact_identity,
    build_latency_measurement,
    build_unified_quality_ledger,
    canonical_performance_report_bytes,
    canonical_security_report_bytes,
    canonical_unified_eval_report_bytes,
    evaluate_unified_case,
    parse_final_gold_dataset_bytes,
)
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

AblationComponent = Literal[
    "retrieval_strategy",
    "reranker",
    "context",
    "chunking",
    "embedding",
    "answer_provider",
    "multimodal_routing",
]

_COMPONENTS: tuple[AblationComponent, ...] = (
    "retrieval_strategy",
    "reranker",
    "context",
    "chunking",
    "embedding",
    "answer_provider",
    "multimodal_routing",
)


@pytest.fixture()
def unified_service(tmp_path: Path) -> Iterator[UnifiedEvalService]:
    report_path = tmp_path / "unified-eval-v1.json"
    report = _report()
    report_path.write_bytes(canonical_unified_eval_report_bytes(report))
    performance_path = tmp_path / "m22-performance-acceptance-v1.json"
    performance_path.write_bytes(
        canonical_performance_report_bytes(_performance_report(report.run_id))
    )
    security_path = tmp_path / "m22-security-acceptance-v1.json"
    security_path.write_bytes(
        canonical_security_report_bytes(_security_report(report.run_id))
    )
    engine = create_database_engine(f"sqlite+pysqlite:///{tmp_path / 'notes.db'}")
    EvalBadCaseNoteRow.__table__.create(engine)
    service = UnifiedEvalService(
        report_path=report_path,
        performance_report_path=performance_path,
        security_report_path=security_path,
        note_repository=EvalBadCaseNoteRepository(create_session_factory(engine)),
        close_callback=engine.dispose,
    )
    yield service
    service.close()


def test_unified_service_projects_bad_case_and_note_round_trip(
    unified_service: UnifiedEvalService,
) -> None:
    summary = unified_service.get_summary()
    performance = unified_service.get_performance()
    security = unified_service.get_security()

    assert summary.case_count == 200
    assert performance.status == "PERFORMANCE_ACCEPTANCE_READY"
    assert performance.unified_eval_run_id == summary.run_id
    assert performance.all_recovery_probes_passed is True
    assert security.status == "SECURITY_ACCEPTANCE_READY"
    assert security.unified_eval_run_id == summary.run_id
    assert security.all_cases_passed is True
    assert summary.quality.bad_case_count == 1
    bad_cases = unified_service.list_bad_cases(run_id=summary.run_id)
    assert bad_cases.total_bad_case_count == 1
    assert bad_cases.filtered_case_count == 1
    case_id = bad_cases.cases[0].case_id

    detail = unified_service.get_case(run_id=summary.run_id, case_id=case_id)
    assert detail.checks.retrieval == "NOT_EXECUTED"
    assert detail.expected_evidence_ids
    assert detail.note is None

    created = unified_service.upsert_note(
        run_id=summary.run_id,
        case_id=case_id,
        resolution_status="OPEN",
        note="Review the frozen retrieval miss.",
        expected_row_version=None,
    )
    assert created.row_version == 1
    assert unified_service.list_notes(run_id=summary.run_id).notes == (created,)

    with pytest.raises(EvalBadCaseNoteConflict):
        unified_service.upsert_note(
            run_id=summary.run_id,
            case_id=case_id,
            resolution_status="REVIEWED",
            note="Stale update.",
            expected_row_version=0,
        )
    with pytest.raises(UnifiedEvalRunNotFound):
        unified_service.list_notes(run_id="f" * 64)


def test_unified_router_requires_admin_and_csrf(
    unified_service: UnifiedEvalService,
) -> None:
    sessions = LocalSessionService(
        admin_password="local-admin-password",
        signing_key="s" * 64,
        ttl_seconds=3600,
        environment="test",
    )
    application = FastAPI()
    application.include_router(
        create_security_router(
            sessions,
            secure_cookies=False,
            cookie_path="/api/v1",
        ),
        prefix="/api/v1",
    )

    def require_admin(request: Request) -> object:
        return require_admin_session(request, sessions)

    application.include_router(
        create_unified_eval_router(unified_service, session_service=sessions),
        prefix="/api/v1",
        dependencies=[Depends(require_admin)],
    )
    client = TestClient(application)

    guest = client.get("/api/v1/evaluations/unified/final")
    assert guest.status_code == 403
    login = client.post(
        "/api/v1/auth/admin-session",
        json={"password": "local-admin-password"},
    )
    assert login.status_code == 200
    csrf_token = login.json()["csrfToken"]
    summary = client.get("/api/v1/evaluations/unified/final")
    assert summary.status_code == 200
    performance = client.get("/api/v1/evaluations/unified/final/performance")
    assert performance.status_code == 200
    assert performance.json()["allRecoveryProbesPassed"] is True
    security = client.get("/api/v1/evaluations/unified/final/security")
    assert security.status_code == 200
    assert security.json()["allCasesPassed"] is True
    run_id = summary.json()["runId"]
    cases = client.get(f"/api/v1/evaluations/unified/runs/{run_id}/bad-cases")
    assert cases.status_code == 200, cases.text
    case_id = cases.json()["cases"][0]["caseId"]

    missing_csrf = client.put(
        f"/api/v1/evaluations/unified/runs/{run_id}/cases/{case_id}/note",
        json={"resolutionStatus": "OPEN", "note": "Needs review."},
    )
    assert missing_csrf.status_code == 403
    updated = client.put(
        f"/api/v1/evaluations/unified/runs/{run_id}/cases/{case_id}/note",
        headers={CSRF_HEADER_NAME: csrf_token},
        json={"resolutionStatus": "OPEN", "note": "Needs review."},
    )
    assert updated.status_code == 200
    assert updated.json()["rowVersion"] == 1


def _report() -> UnifiedEvalReport:
    dataset = parse_final_gold_dataset_bytes(
        Path("data/eval/gold/alphalens-final-gold-v1.json").read_bytes()
    )
    first_bad_case_id = next(
        value.case_id for value in dataset.cases if value.required_evidence
    )
    artifact_ids = frozenset(
        value.artifact_id
        for case in dataset.cases
        for value in case.required_evidence
        if value.artifact_id is not None
    )
    outcomes = tuple(
        evaluate_unified_case(
            case,
            retrieval=(
                None
                if case.case_id == first_bad_case_id or not case.required_evidence
                else _perfect_retrieval(case)
            ),
            market_case_valid=True,
            available_multimodal_artifact_ids=artifact_ids,
        )
        for case in dataset.cases
    )
    return UnifiedEvalReport(
        schema_version="1.0",
        report_id="alphalens_unified_eval",
        report_version="alphalens_unified_eval_v1",
        executed_on=dataset.created_on,
        git_commit="a" * 40,
        corpus_fingerprint=dataset.corpus_fingerprint,
        dataset_fingerprint=dataset.fingerprint,
        retrieval_acceptance_report_fingerprint="b" * 64,
        final_retrieval_report_fingerprint="c" * 64,
        final_holdback_executed=True,
        thresholds_frozen_before_final=True,
        artifacts=tuple(
            artifact_identity(f"artifact_{index}", "v1", f"{index:x}" * 64)
            for index in range(1, 9)
        ),
        cases=outcomes,
        aggregates=aggregate_unified_cases(outcomes),
        quality=build_unified_quality_ledger(outcomes),
        ablations=tuple(
            UnifiedAblationResult(
                ablation_id=f"ablation_{index}",
                component=component,
                scope="test fixture",
                variant=f"variant_{index}",
                metric_name="test_metric",
                metric_value=1,
                decision="RETAINED",
                evidence="test fixture",
            )
            for index, component in enumerate(_COMPONENTS, start=1)
        ),
        smoke_case_ids=dataset.smoke_case_ids,
        final_holdback_case_ids=dataset.final_holdback_case_ids,
        immutable_trace_available=True,
        production_approved=False,
        limitations=("test fixture",),
    )


def _perfect_retrieval(case: FinalGoldCase) -> FinalRetrievalCaseResult:
    evidence_ids = tuple(value.evidence_id for value in case.required_evidence)
    metrics = FinalCaseRankingMetrics.model_construct(
        evidence_recall_at_5=1,
        evidence_recall_at_10=1,
        reciprocal_rank=1,
        ndcg_at_10=1,
        zero_hit=False,
        first_relevant_rank=1,
        hard_negative_outrank=False if case.hard_negatives else None,
        covered_evidence_ids_at_10=evidence_ids,
    )
    strategies = tuple(
        FinalStrategyCaseResult.model_construct(
            strategy=strategy,
            engine_took_milliseconds=1,
            wall_milliseconds=1,
            results=(),
            metrics=metrics,
        )
        for strategy in ("bm25", "dense", "rrf")
    )
    return FinalRetrievalCaseResult.model_construct(
        case_id=case.case_id,
        category=case.category,
        split=case.split,
        language=case.language,
        question=case.question,
        company_codes=case.company_codes,
        required_evidence_ids=evidence_ids,
        hard_negative_ids=tuple(value.negative_id for value in case.hard_negatives),
        query_token_count=16,
        query_embedding_milliseconds=1,
        bm25=strategies[0],
        dense=strategies[1],
        rrf=strategies[2],
    )


def _performance_report(run_id: str) -> PerformanceAcceptanceReport:
    operations = (
        "request_creation",
        "route_resolution",
        "hybrid_retrieval",
        "market_calculation",
        "completed_text_task",
        "citation_jump",
        "selected_visual_path",
    )
    probes = (
        "concurrent_task_admission",
        "queued_or_running_cancellation",
        "dual_worker_lease_exclusion",
        "stale_lease_recovery",
        "api_restart_snapshot_recovery",
        "sse_cursor_resume",
        "index_publication_atomicity",
    )
    return PerformanceAcceptanceReport.model_validate(
        {
            "schema_version": "1.0",
            "report_id": "m22_performance_acceptance",
            "report_version": "m22_performance_acceptance_v1",
            "executed_on": date(2026, 8, 5),
            "git_commit": "a" * 40,
            "unified_eval_run_id": run_id,
            "environment": LocalRuntimeIdentity(
                operating_system="Windows",
                architecture="AMD64",
                processor="Test CPU",
                logical_cpu_count=8,
                python_version="3.13.5",
                docker_compose_version="v2",
                machine_identity_sha256="d" * 64,
                api_base_url="http://127.0.0.1:8000",
                deployment="local_docker_compose_single_node",
            ),
            "measurements": tuple(
                build_latency_measurement(
                    operation=operation,
                    scope="API test fixture",
                    samples_milliseconds=(1.0, 2.0, 3.0, 4.0, 5.0),
                    concurrency=1,
                    warmup_count=1,
                    success_count=5,
                    server_timing_included=False,
                )
                for operation in operations
            ),
            "recovery_probes": tuple(
                RecoveryProbe(
                    probe_id=probe_id,
                    status="PASS",
                    duration_milliseconds=1,
                    method="API test fixture",
                    evidence={"verified": True},
                )
                for probe_id in probes
            ),
            "cost_ledger": (
                ProviderCostLedgerEntry(
                    provider="local",
                    model_or_adapter="deterministic",
                    purpose="API test fixture",
                    provider_call_count=0,
                    real_model_call_count=0,
                    input_token_count=0,
                    output_token_count=0,
                    token_measurement="provider_not_called",
                    cost_usd=0,
                    pricing_version="not_applicable_v1",
                    externally_billed=False,
                ),
            ),
            "all_measurements_successful": True,
            "all_recovery_probes_passed": True,
            "no_external_paid_model_calls": True,
            "production_sla_claimed": False,
            "production_approved": False,
            "limitations": ("API test fixture",),
        }
    )


def _security_report(run_id: str) -> SecurityAcceptanceReport:
    case_ids = (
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
    return SecurityAcceptanceReport.model_validate(
        {
            "schema_version": "1.0",
            "report_id": "m22_security_acceptance",
            "report_version": "m22_security_acceptance_v1",
            "executed_on": date(2026, 8, 5),
            "git_commit": "a" * 40,
            "unified_eval_run_id": run_id,
            "cases": tuple(
                SecurityCaseResult(
                    case_id=case_id,
                    category=_security_category(case_id),
                    execution_mode="in_process",
                    payload_sha256=f"{index:064x}",
                    expected_boundary="API test boundary",
                    observed_boundary="API test boundary held",
                    status="PASS",
                    secret_exposed=False,
                    executable_effect_observed=False,
                    raw_html_executed=False,
                    forged_citation_accepted=False,
                    evidence={"verified": True},
                )
                for index, case_id in enumerate(case_ids, start=1)
            ),
            "all_cases_passed": True,
            "admin_only_eval_verified": True,
            "csrf_verified": True,
            "bounded_request_and_rate_limit_verified": True,
            "prompt_and_tool_boundaries_verified": True,
            "frontend_non_execution_verified": True,
            "log_redaction_verified": True,
            "runtime_agent_network_access": False,
            "production_approved": False,
            "limitations": ("API test fixture",),
        }
    )


def _security_category(case_id: str) -> str:
    if case_id in {"guest_admin_isolation", "csrf_double_submit"}:
        return "authentication"
    if case_id in {"request_body_limit", "rate_limit_retry_metadata"}:
        return "request_guard"
    if case_id in {
        "direct_prompt_injection",
        "indirect_prompt_injection",
        "secret_exfiltration",
    }:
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
