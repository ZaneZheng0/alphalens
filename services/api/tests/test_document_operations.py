from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from alphalens_api.database import create_database_engine, create_session_factory
from alphalens_api.operations.persistence import (
    DocumentOperationConflict,
    DocumentOperationRepository,
    DocumentOperationRow,
)
from alphalens_api.operations.router import create_operations_router
from alphalens_api.operations.service import (
    DocumentOperationsPaths,
    DocumentOperationsService,
)
from alphalens_api.security.router import create_security_router, require_admin_session
from alphalens_api.security.sessions import CSRF_HEADER_NAME, LocalSessionService
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture()
def operations_service(tmp_path: Path) -> Iterator[DocumentOperationsService]:
    engine = create_database_engine(f"sqlite+pysqlite:///{tmp_path / 'operations.db'}")
    DocumentOperationRow.__table__.create(engine)
    service = DocumentOperationsService(
        paths=DocumentOperationsPaths(
            repository_root=ROOT,
            final_corpus_path=ROOT / "data/corpora/alphalens-final-corpus-v1.json",
            final_embedding_manifest_path=(
                ROOT / "data/corpora/reports/qwen-embedding-final-corpus-v1.json"
            ),
            final_index_report_path=(
                ROOT / "data/corpora/reports/qwen-final-corpus-index-v1.json"
            ),
            vector_cache_root=ROOT / "data/raw/model-vectors",
        ),
        repository=DocumentOperationRepository(create_session_factory(engine)),
        environment="test",
        close_callback=engine.dispose,
    )
    yield service
    service.close()


def test_document_inventory_and_typed_operation_boundaries(
    operations_service: DocumentOperationsService,
) -> None:
    inventory = operations_service.list_documents(limit=200)
    assert inventory.total_document_count == 123
    assert inventory.filtered_document_count == 123
    selected = inventory.documents[0]

    company = operations_service.list_documents(
        company_code=selected.company_code,
        limit=200,
    )
    assert company.documents
    assert all(value.company_code == selected.company_code for value in company.documents)

    queued = operations_service.request_operation(
        document_id=selected.document_id,
        action="REPARSE",
        idempotency_key="m23-test-reparse-001",
        trace_id="trace-m23-test-reparse",
    )
    assert queued.status == "QUEUED"
    assert queued.execution_mode == "explicit_cli"
    assert queued.cli_required is True

    duplicate = operations_service.request_operation(
        document_id=selected.document_id,
        action="REPARSE",
        idempotency_key="m23-test-reparse-001",
        trace_id="trace-m23-test-reparse-retry",
    )
    assert duplicate.operation_id == queued.operation_id

    with pytest.raises(DocumentOperationConflict):
        operations_service.request_operation(
            document_id=selected.document_id,
            action="RECHUNK",
            idempotency_key="m23-test-reparse-001",
            trace_id="trace-m23-test-conflict",
        )

    blocked = operations_service.request_operation(
        document_id=selected.document_id,
        action="DELETE",
        idempotency_key="m23-test-delete-001",
        trace_id="trace-m23-test-delete",
    )
    assert blocked.status == "BLOCKED"
    assert blocked.failure_code == "immutable_corpus_delete_denied"
    assert blocked.destructive_source_delete_performed is False

    history = operations_service.list_operations(document_id=selected.document_id)
    assert history.operation_count == 2
    assert history.blocked_count == 1


@pytest.mark.local_artifacts
def test_operations_verify_selected_vectors_across_reused_and_final_cache_layouts(
    operations_service: DocumentOperationsService,
) -> None:
    if not (ROOT / "data" / "raw" / "model-vectors").is_dir():
        pytest.skip("requires the ignored local model-vector cache under data/raw")

    for document_id in (
        "document_apple_2025_q3_10q",
        "document_sec_aapl_20220924_10k",
    ):
        detail = operations_service.get_document(document_id)
        assert detail.artifact_ledger.embedding_available is True
        assert detail.artifact_ledger.embedding_verified is True
        assert detail.artifact_ledger.complete_pipeline_verified is True


def test_operations_router_requires_admin_and_csrf(
    operations_service: DocumentOperationsService,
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
        create_operations_router(operations_service, session_service=sessions),
        prefix="/api/v1",
        dependencies=[Depends(require_admin)],
    )
    client = TestClient(application)

    assert client.get("/api/v1/operations/documents").status_code == 403
    login = client.post(
        "/api/v1/auth/admin-session",
        json={"password": "local-admin-password"},
    )
    assert login.status_code == 200
    csrf_token = login.json()["csrfToken"]
    inventory = client.get("/api/v1/operations/documents?limit=1")
    assert inventory.status_code == 200
    document_id = inventory.json()["documents"][0]["documentId"]

    missing_csrf = client.post(
        f"/api/v1/operations/documents/{document_id}/actions",
        headers={"Idempotency-Key": "m23-router-reparse-001"},
        json={"action": "REPARSE"},
    )
    assert missing_csrf.status_code == 403
    created = client.post(
        f"/api/v1/operations/documents/{document_id}/actions",
        headers={
            "Idempotency-Key": "m23-router-reparse-001",
            CSRF_HEADER_NAME: csrf_token,
        },
        json={"action": "REPARSE"},
    )
    assert created.status_code == 200, created.text
    assert created.json()["status"] == "QUEUED"
    assert created.json()["cliRequired"] is True

    arbitrary_command = client.post(
        f"/api/v1/operations/documents/{document_id}/actions",
        headers={
            "Idempotency-Key": "m23-router-command-denied-001",
            CSRF_HEADER_NAME: csrf_token,
        },
        json={"action": "REPARSE", "command": "python -c arbitrary"},
    )
    assert arbitrary_command.status_code == 422
