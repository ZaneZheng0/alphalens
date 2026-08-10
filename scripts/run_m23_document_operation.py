"""Execute one queued M23 document operation through fixed Python services."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from alphalens_api.database import create_database_engine, create_session_factory
from alphalens_api.operations.persistence import DocumentOperationRepository
from alphalens_api.settings import get_settings
from alphalens_worker.document_operations import (
    FinalDocumentOperationError,
    FinalDocumentOperationExecutor,
)

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run one queued, allowlisted M23 document operation."
    )
    parser.add_argument("--operation-id", required=True)
    arguments = parser.parse_args()

    settings = get_settings()
    if settings.environment == "production":
        raise SystemExit("M23 document operations are disabled in production")
    engine = create_database_engine(settings.database_url)
    repository = DocumentOperationRepository(create_session_factory(engine))
    try:
        operation = repository.get(arguments.operation_id)
        if operation is None:
            raise SystemExit("M23 document operation does not exist")
        if operation.status in {"COMPLETED", "FAILED", "BLOCKED"}:
            print(_summary(operation.status, operation.operation_id, operation.document_id))
            return
        if operation.status != "QUEUED":
            raise SystemExit("M23 document operation is already running")
        if operation.action in {"VERIFY_PIPELINE", "DELETE"}:
            raise SystemExit("This operation is not executable through the M23 CLI")

        running = repository.transition(
            operation_id=operation.operation_id,
            expected_row_version=operation.row_version,
            status="RUNNING",
            stage=operation.stage,
            public_detail="固定 M23 Python Executor 正在执行本地确定性操作。",
        )
        try:
            result = FinalDocumentOperationExecutor(repository_root=ROOT).execute(
                document_id=running.document_id,
                action=running.action,
            )
        except FinalDocumentOperationError as error:
            failed = repository.transition(
                operation_id=running.operation_id,
                expected_row_version=running.row_version,
                status="FAILED",
                stage="failed",
                failure_code=error.code,
                public_detail=error.message,
            )
            print(_summary(failed.status, failed.operation_id, failed.document_id))
            raise SystemExit(1) from error
        except Exception as error:
            failed = repository.transition(
                operation_id=running.operation_id,
                expected_row_version=running.row_version,
                status="FAILED",
                stage="failed",
                failure_code="document_operation_unexpected_failure",
                public_detail=(
                    "固定 M23 Executor 未完成操作; 详细信息仅保留在本地脱敏日志。"
                ),
            )
            print(_summary(failed.status, failed.operation_id, failed.document_id))
            raise RuntimeError("M23 document operation failed") from error

        completed = repository.transition(
            operation_id=running.operation_id,
            expected_row_version=running.row_version,
            status="COMPLETED",
            stage=result.stage,
            public_detail=result.detail,
        )
        print(
            json.dumps(
                {
                    "status": completed.status,
                    "operation_id": completed.operation_id,
                    "document_id": completed.document_id,
                    "action": completed.action,
                    "stage": completed.stage,
                    "artifact_status": result.artifact_status,
                    "artifact_fingerprint": result.artifact_fingerprint,
                    "arbitrary_execution_enabled": False,
                    "runtime_network_access": False,
                    "destructive_source_delete_performed": False,
                    "production_approved": False,
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        )
    finally:
        engine.dispose()


def _summary(status: str, operation_id: str, document_id: str) -> str:
    return json.dumps(
        {
            "status": status,
            "operation_id": operation_id,
            "document_id": document_id,
            "production_approved": False,
        },
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    )


if __name__ == "__main__":
    main()
