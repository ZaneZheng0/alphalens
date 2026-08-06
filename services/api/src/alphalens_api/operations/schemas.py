"""API contracts for the M23 document inventory and operations ledger."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from alphalens_api.operations.persistence import (
    DocumentOperationAction,
    DocumentOperationExecutionMode,
    DocumentOperationStage,
    DocumentOperationStatus,
)

IngestionStatus = Literal[
    "uploaded",
    "parsing",
    "cleaning",
    "chunking",
    "embedding",
    "indexed",
    "failed",
]


class OperationsApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        extra="forbid",
        frozen=True,
        populate_by_name=True,
    )


class DocumentArtifactLedger(OperationsApiModel):
    source_available: bool
    source_verified: bool
    viewer_pdf_available: bool
    viewer_pdf_verified: bool
    document_ir_available: bool
    document_ir_verified: bool
    chunk_set_available: bool
    chunk_set_verified: bool
    embedding_available: bool
    embedding_verified: bool
    index_report_available: bool
    index_report_verified: bool
    complete_pipeline_verified: bool


class DocumentInventoryItem(OperationsApiModel):
    ordinal: int = Field(ge=0)
    document_id: str
    title: str
    company_code: str
    company_name: str
    industry: Literal["technology", "financials", "consumer"]
    document_type: Literal["10-K", "10-Q", "10-Q/A"]
    filing_date: date
    report_date: date
    report_period: str
    split: Literal["development", "held_out", "final_test", "adversarial"]
    source_kind: Literal[
        "sec_inline_xbrl_html",
        "legacy_official_pdf",
        "legacy_correction_pdf",
    ]
    viewer_kind: Literal["pymupdf_html_projection", "source_pdf"]
    parse_status: Literal["PARSED", "PARTIALLY_PARSED"]
    parse_quality: float = Field(ge=0, le=1)
    parent_count: int = Field(ge=1)
    child_count: int = Field(ge=1)
    evidence_anchor_count: int = Field(ge=0)
    event_chain_ids: tuple[str, ...]
    ingestion_status: IngestionStatus
    embedding_available: bool
    indexed: bool
    latest_operation: DocumentOperationDetail | None = None


class DocumentInventoryList(OperationsApiModel):
    status: Literal["DOCUMENT_INVENTORY_READY"]
    corpus_fingerprint: str
    total_document_count: int = Field(ge=0)
    filtered_document_count: int = Field(ge=0)
    offset: int = Field(ge=0)
    limit: int = Field(ge=1, le=200)
    documents: tuple[DocumentInventoryItem, ...]
    production_approved: Literal[False] = False


class DocumentInventoryDetail(DocumentInventoryItem):
    source_url: str
    source_sha256: str
    source_size_bytes: int = Field(ge=1)
    viewer_pdf_sha256: str
    viewer_pdf_size_bytes: int = Field(ge=1)
    viewer_page_count: int = Field(ge=1)
    document_ir_sha256: str
    chunk_set_sha256: str
    parser_config_version: str
    parser_fingerprint: str
    chunk_config_version: str
    chunk_config_fingerprint: str
    artifact_ledger: DocumentArtifactLedger
    operation_history: tuple[DocumentOperationDetail, ...]
    immutable_source_delete_allowed: Literal[False] = False
    runtime_network_access: Literal[False] = False
    production_approved: Literal[False] = False


class DocumentOperationRequest(OperationsApiModel):
    action: DocumentOperationAction


class DocumentOperationDetail(OperationsApiModel):
    operation_id: str
    document_id: str
    action: DocumentOperationAction
    status: DocumentOperationStatus
    stage: DocumentOperationStage
    execution_mode: DocumentOperationExecutionMode
    trace_id: str
    requested_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    failure_code: str | None
    public_detail: str
    row_version: int = Field(ge=1)
    cli_required: bool
    destructive_source_delete_performed: Literal[False] = False
    runtime_network_access: Literal[False] = False


class DocumentOperationList(OperationsApiModel):
    status: Literal["DOCUMENT_OPERATION_HISTORY_READY"]
    operations: tuple[DocumentOperationDetail, ...]
    operation_count: int = Field(ge=0)
    failure_count: int = Field(ge=0)
    blocked_count: int = Field(ge=0)
    production_approved: Literal[False] = False


class DocumentOperationsBoundary(OperationsApiModel):
    status: Literal["DOCUMENT_OPERATIONS_BOUNDARY_READY"]
    environment: Literal["development", "test", "production"]
    actions: tuple[DocumentOperationAction, ...]
    automatic_actions: tuple[Literal["VERIFY_PIPELINE"], ...]
    explicit_cli_actions: tuple[
        Literal["REPARSE", "RECHUNK", "REEMBED", "REINDEX"], ...
    ]
    blocked_actions: tuple[Literal["DELETE"], ...]
    arbitrary_execution_enabled: Literal[False] = False
    runtime_network_access: Literal[False] = False
    immutable_source_delete_allowed: Literal[False] = False
    production_approved: Literal[False] = False
