from __future__ import annotations

from datetime import date

import pytest
from alphalens_eval import (
    FinalDeliveryAcceptanceIntegrityError,
    M23OperationOutcome,
    M23OperationsAcceptanceReport,
    canonical_m23_operations_report_bytes,
    parse_m23_operations_report_bytes,
)

DOCUMENT_ID = "document_apple_2025_q3_10q"


def test_m23_operations_report_is_canonical_and_complete() -> None:
    report = _report()
    payload = canonical_m23_operations_report_bytes(report)

    parsed = parse_m23_operations_report_bytes(payload)

    assert parsed == report
    assert len(parsed.operations) == 6
    assert parsed.fingerprint == report.fingerprint
    assert parsed.production_approved is False


def test_m23_operations_report_rejects_noncanonical_bytes() -> None:
    payload = canonical_m23_operations_report_bytes(_report()).replace(b'\n', b'\r\n')

    with pytest.raises(
        FinalDeliveryAcceptanceIntegrityError,
        match="bytes are not canonical",
    ):
        parse_m23_operations_report_bytes(payload)


def test_m23_delete_must_remain_blocked() -> None:
    with pytest.raises(ValueError, match="delete outcome must be blocked"):
        M23OperationOutcome(
            action="DELETE",
            operation_id="op_" + "f" * 32,
            document_id=DOCUMENT_ID,
            status="COMPLETED",
            stage="indexed",
            execution_mode="explicit_cli",
            cli_required=False,
            failure_code=None,
            artifact_status=None,
            artifact_fingerprint=None,
            idempotency_verified=True,
            arbitrary_execution_enabled=False,
            runtime_network_access=False,
            destructive_source_delete_performed=False,
        )


def _report() -> M23OperationsAcceptanceReport:
    return M23OperationsAcceptanceReport(
        schema_version="1.0",
        report_id="m23_document_operations_acceptance",
        report_version="m23_document_operations_acceptance_v1",
        status="M23_DOCUMENT_OPERATIONS_ACCEPTED",
        executed_on=date(2026, 8, 6),
        git_commit="a" * 40,
        corpus_fingerprint="b" * 64,
        selected_document_id=DOCUMENT_ID,
        total_document_count=123,
        boundary_status="DOCUMENT_OPERATIONS_BOUNDARY_READY",
        guest_read_status=403,
        missing_csrf_status=403,
        arbitrary_field_status=422,
        operations=(
            _verify(),
            _cli("REPARSE", "parsing", "c"),
            _cli("RECHUNK", "chunking", "d"),
            _cli("REEMBED", "embedding", "e", artifact_status="PUBLISHED"),
            _cli("REINDEX", "indexed", "f", artifact_status="PUBLISHED"),
            _delete(),
        ),
        all_operations_accepted=True,
        arbitrary_execution_enabled=False,
        runtime_network_access=False,
        immutable_source_delete_allowed=False,
        production_approved=False,
        limitations=(
            "Local development operations are not a distributed workflow scheduler.",
        ),
    )


def _verify() -> M23OperationOutcome:
    return M23OperationOutcome(
        action="VERIFY_PIPELINE",
        operation_id="op_" + "1" * 32,
        document_id=DOCUMENT_ID,
        status="COMPLETED",
        stage="indexed",
        execution_mode="api_verify",
        cli_required=False,
        failure_code=None,
        artifact_status=None,
        artifact_fingerprint=None,
        idempotency_verified=True,
        arbitrary_execution_enabled=False,
        runtime_network_access=False,
        destructive_source_delete_performed=False,
    )


def _cli(
    action: str,
    stage: str,
    fingerprint_character: str,
    *,
    artifact_status: str = "VERIFIED",
) -> M23OperationOutcome:
    return M23OperationOutcome.model_validate(
        {
            "action": action,
            "operation_id": "op_" + fingerprint_character * 32,
            "document_id": DOCUMENT_ID,
            "status": "COMPLETED",
            "stage": stage,
            "execution_mode": "explicit_cli",
            "cli_required": True,
            "failure_code": None,
            "artifact_status": artifact_status,
            "artifact_fingerprint": fingerprint_character * 64,
            "idempotency_verified": True,
            "arbitrary_execution_enabled": False,
            "runtime_network_access": False,
            "destructive_source_delete_performed": False,
        }
    )


def _delete() -> M23OperationOutcome:
    return M23OperationOutcome(
        action="DELETE",
        operation_id="op_" + "9" * 32,
        document_id=DOCUMENT_ID,
        status="BLOCKED",
        stage="failed",
        execution_mode="explicit_cli",
        cli_required=False,
        failure_code="immutable_corpus_delete_denied",
        artifact_status=None,
        artifact_fingerprint=None,
        idempotency_verified=True,
        arbitrary_execution_enabled=False,
        runtime_network_access=False,
        destructive_source_delete_performed=False,
    )
