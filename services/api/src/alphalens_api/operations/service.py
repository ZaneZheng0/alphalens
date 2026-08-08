"""M23 final-corpus inventory and bounded document-operation service."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from alphalens_core.chunks import build_chunk_set_object_key
from alphalens_core.documents import (
    build_document_ir_object_key,
    build_source_object_key,
)
from alphalens_core.final_corpus import (
    FinalCorpusDocument,
    FinalCorpusManifest,
    parse_final_corpus_manifest_bytes,
    validate_final_corpus_manifest,
)
from alphalens_eval import (
    FinalEmbeddingCorpusManifest,
    FinalIndexReport,
    FinalVectorArtifact,
    load_final_embedding_manifest,
    load_final_index_report,
)

from alphalens_api.operations.persistence import (
    DocumentOperation,
    DocumentOperationAction,
    DocumentOperationRepository,
    DocumentOperationStage,
    DocumentOperationStatus,
)
from alphalens_api.operations.schemas import (
    DocumentArtifactLedger,
    DocumentInventoryDetail,
    DocumentInventoryItem,
    DocumentInventoryList,
    DocumentOperationDetail,
    DocumentOperationList,
    DocumentOperationsBoundary,
    IngestionStatus,
)


class DocumentOperationsArtifactError(RuntimeError):
    """Raised when the final-corpus inventory cannot be trusted."""


class DocumentOperationsDocumentNotFound(LookupError):
    """Raised when an operation targets a document outside the final corpus."""


class DocumentOperationsMutationDenied(RuntimeError):
    """Raised when local development operation planning is disabled."""


@dataclass(frozen=True)
class DocumentOperationsPaths:
    repository_root: Path
    final_corpus_path: Path
    final_embedding_manifest_path: Path
    final_index_report_path: Path
    vector_cache_root: Path


class DocumentOperationsService:
    """Project immutable artifacts into one protected operations workspace."""

    def __init__(
        self,
        *,
        paths: DocumentOperationsPaths,
        repository: DocumentOperationRepository,
        environment: Literal["development", "test", "production"],
        close_callback: Callable[[], None] | None = None,
    ) -> None:
        self._paths = paths
        self._repository = repository
        self._environment: Literal["development", "test", "production"] = environment
        self._close_callback = close_callback

    def close(self) -> None:
        if self._close_callback is not None:
            self._close_callback()

    def boundary(self) -> DocumentOperationsBoundary:
        return DocumentOperationsBoundary(
            status="DOCUMENT_OPERATIONS_BOUNDARY_READY",
            environment=self._environment,
            actions=(
                "VERIFY_PIPELINE",
                "REPARSE",
                "RECHUNK",
                "REEMBED",
                "REINDEX",
                "DELETE",
            ),
            automatic_actions=("VERIFY_PIPELINE",),
            explicit_cli_actions=("REPARSE", "RECHUNK", "REEMBED", "REINDEX"),
            blocked_actions=("DELETE",),
        )

    def list_documents(
        self,
        *,
        search: str | None = None,
        company_code: str | None = None,
        split: str | None = None,
        document_type: str | None = None,
        source_kind: str | None = None,
        parse_status: str | None = None,
        ingestion_status: IngestionStatus | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> DocumentInventoryList:
        if offset < 0 or not 1 <= limit <= 200:
            raise ValueError("Document inventory pagination is invalid.")
        corpus = self._load_corpus()
        embedding = self._load_embedding_optional(corpus)
        index = self._load_index_optional(corpus, embedding)
        latest_operations = self._latest_operations()
        normalized_search = search.casefold().strip() if search else None
        projected = tuple(
            self._project_item(
                corpus,
                document,
                embedding=embedding,
                index=index,
                latest_operation=latest_operations.get(document.document_id),
            )
            for document in corpus.documents
        )
        selected = tuple(
            value
            for value in projected
            if (
                normalized_search is None
                or normalized_search
                in " ".join(
                    (
                        value.document_id,
                        value.title,
                        value.company_code,
                        value.company_name,
                        value.report_period,
                    )
                ).casefold()
            )
            and (company_code is None or value.company_code == company_code)
            and (split is None or value.split == split)
            and (document_type is None or value.document_type == document_type)
            and (source_kind is None or value.source_kind == source_kind)
            and (parse_status is None or value.parse_status == parse_status)
            and (
                ingestion_status is None
                or value.ingestion_status == ingestion_status
            )
        )
        return DocumentInventoryList(
            status="DOCUMENT_INVENTORY_READY",
            corpus_fingerprint=corpus.fingerprint,
            total_document_count=len(projected),
            filtered_document_count=len(selected),
            offset=offset,
            limit=limit,
            documents=selected[offset : offset + limit],
        )

    def get_document(self, document_id: str) -> DocumentInventoryDetail:
        corpus = self._load_corpus()
        document = self._find_document(corpus, document_id)
        embedding = self._load_embedding_optional(corpus)
        index = self._load_index_optional(corpus, embedding)
        history = self._repository.list(document_id=document_id, limit=100)
        latest = history[0] if history else None
        item = self._project_item(
            corpus,
            document,
            embedding=embedding,
            index=index,
            latest_operation=latest,
        )
        ledger = self._verify_artifacts(
            document,
            embedding=embedding,
            index=index,
        )
        return DocumentInventoryDetail(
            **item.model_dump(mode="python"),
            source_url=str(document.source.source_url),
            source_sha256=document.source.source_sha256,
            source_size_bytes=document.source.source_size_bytes,
            viewer_pdf_sha256=document.viewer_pdf.pdf_sha256,
            viewer_pdf_size_bytes=document.viewer_pdf.pdf_size_bytes,
            viewer_page_count=document.viewer_pdf.page_count,
            document_ir_sha256=document.document_ir_sha256,
            chunk_set_sha256=document.chunk_set_sha256,
            parser_config_version=document.parser_config_version,
            parser_fingerprint=document.parser_fingerprint,
            chunk_config_version=document.chunk_config_version,
            chunk_config_fingerprint=document.chunk_config_fingerprint,
            artifact_ledger=ledger,
            operation_history=tuple(_operation_detail(value) for value in history),
        )

    def list_operations(
        self,
        *,
        document_id: str | None = None,
        status: DocumentOperationStatus | None = None,
        limit: int = 100,
    ) -> DocumentOperationList:
        operations = self._repository.list(
            document_id=document_id,
            status=status,
            limit=limit,
        )
        return DocumentOperationList(
            status="DOCUMENT_OPERATION_HISTORY_READY",
            operations=tuple(_operation_detail(value) for value in operations),
            operation_count=len(operations),
            failure_count=sum(value.status == "FAILED" for value in operations),
            blocked_count=sum(value.status == "BLOCKED" for value in operations),
        )

    def request_operation(
        self,
        *,
        document_id: str,
        action: DocumentOperationAction,
        idempotency_key: str,
        trace_id: str,
    ) -> DocumentOperationDetail:
        if self._environment == "production":
            raise DocumentOperationsMutationDenied(
                "Document rebuild planning is disabled in production."
            )
        corpus = self._load_corpus()
        document = self._find_document(corpus, document_id)
        if action == "DELETE":
            operation = self._repository.create(
                idempotency_key=idempotency_key,
                document_id=document_id,
                action=action,
                status="BLOCKED",
                stage="failed",
                execution_mode="explicit_cli",
                trace_id=trace_id,
                failure_code="immutable_corpus_delete_denied",
                public_detail=(
                    "冻结最终语料的 Source、Label 与身份不可通过 Web 或 CLI 删除。"
                ),
            )
            return _operation_detail(operation)

        if action == "VERIFY_PIPELINE":
            embedding = self._load_embedding_optional(corpus)
            index = self._load_index_optional(corpus, embedding)
            ledger = self._verify_artifacts(
                document,
                embedding=embedding,
                index=index,
            )
            passed = ledger.complete_pipeline_verified
            operation = self._repository.create(
                idempotency_key=idempotency_key,
                document_id=document_id,
                action=action,
                status="COMPLETED" if passed else "FAILED",
                stage="indexed" if passed else "failed",
                execution_mode="api_verify",
                trace_id=trace_id,
                failure_code=None if passed else "document_pipeline_identity_incomplete",
                public_detail=(
                    "Source、Viewer、DocumentIR、ChunkSet、Embedding 与 Index Report "
                    "身份均已验证。"
                    if passed
                    else "至少一个不可变 Pipeline Artifact 缺失或身份不匹配。"
                ),
            )
            return _operation_detail(operation)

        if action == "REPARSE":
            stage: DocumentOperationStage = "parsing"
        elif action == "RECHUNK":
            stage = "chunking"
        elif action == "REEMBED":
            stage = "embedding"
        elif action == "REINDEX":
            stage = "indexed"
        else:
            raise ValueError("Unsupported document operation action.")
        operation = self._repository.create(
            idempotency_key=idempotency_key,
            document_id=document_id,
            action=action,
            status="QUEUED",
            stage=stage,
            execution_mode="explicit_cli",
            trace_id=trace_id,
            public_detail=(
                "操作已记录; 必须由开发者显式运行固定 M23 CLI。API 不执行命令字符串, "
                "也不开放任意代码、路径或网络能力。"
            ),
        )
        return _operation_detail(operation)

    def _project_item(
        self,
        corpus: FinalCorpusManifest,
        document: FinalCorpusDocument,
        *,
        embedding: FinalEmbeddingCorpusManifest | None,
        index: FinalIndexReport | None,
        latest_operation: DocumentOperation | None,
    ) -> DocumentInventoryItem:
        source_path, viewer_path, ir_path, chunk_path = self._artifact_paths(document)
        embedding_available = self._embedding_available(document, embedding)
        indexed = index is not None and embedding is not None and embedding_available
        status = _ingestion_status(
            source_available=source_path.is_file(),
            viewer_available=viewer_path.is_file(),
            ir_available=ir_path.is_file(),
            chunk_available=chunk_path.is_file(),
            embedding_available=embedding_available,
            indexed=indexed,
            latest_operation=latest_operation,
        )
        event_chain_ids = tuple(
            value.event_chain_id
            for value in corpus.event_chains
            if document.document_id in value.document_ids
        )
        return DocumentInventoryItem(
            ordinal=document.ordinal,
            document_id=document.document_id,
            title=document.title,
            company_code=document.company_code,
            company_name=document.company_name,
            industry=document.industry,
            document_type=document.document_type,
            filing_date=document.filing_date,
            report_date=document.report_date,
            report_period=document.report_period,
            split=document.split,
            source_kind=document.source.source_kind,
            viewer_kind=document.viewer_pdf.viewer_kind,
            parse_status=document.parse_status,
            parse_quality=document.parse_quality,
            parent_count=document.parent_count,
            child_count=document.child_count,
            evidence_anchor_count=len(document.evidence_anchors),
            event_chain_ids=event_chain_ids,
            ingestion_status=status,
            embedding_available=embedding_available,
            indexed=indexed,
            latest_operation=(
                None if latest_operation is None else _operation_detail(latest_operation)
            ),
        )

    def _verify_artifacts(
        self,
        document: FinalCorpusDocument,
        *,
        embedding: FinalEmbeddingCorpusManifest | None,
        index: FinalIndexReport | None,
    ) -> DocumentArtifactLedger:
        source_path, viewer_path, ir_path, chunk_path = self._artifact_paths(document)
        source_available = source_path.is_file()
        source_verified = _file_matches(
            source_path,
            sha256=document.source.source_sha256,
            size=document.source.source_size_bytes,
        )
        viewer_available = viewer_path.is_file()
        viewer_verified = _file_matches(
            viewer_path,
            sha256=document.viewer_pdf.pdf_sha256,
            size=document.viewer_pdf.pdf_size_bytes,
        )
        ir_available = ir_path.is_file()
        ir_verified = _file_matches(ir_path, sha256=document.document_ir_sha256)
        chunk_available = chunk_path.is_file()
        chunk_verified = _file_matches(chunk_path, sha256=document.chunk_set_sha256)
        embedding_artifact = _embedding_artifact(document.document_id, embedding)
        embedding_available, embedding_verified = self._verify_vector_artifact(
            document,
            embedding=embedding,
            embedding_artifact=embedding_artifact,
        )
        index_available = index is not None
        index_verified = (
            index is not None
            and embedding is not None
            and index.corpus_fingerprint == embedding.corpus_fingerprint
            and index.embedding_manifest_fingerprint == embedding.fingerprint
            and index.indexed_child_count == embedding.child_count
        )
        return DocumentArtifactLedger(
            source_available=source_available,
            source_verified=source_verified,
            viewer_pdf_available=viewer_available,
            viewer_pdf_verified=viewer_verified,
            document_ir_available=ir_available,
            document_ir_verified=ir_verified,
            chunk_set_available=chunk_available,
            chunk_set_verified=chunk_verified,
            embedding_available=embedding_available,
            embedding_verified=embedding_verified,
            index_report_available=index_available,
            index_report_verified=index_verified,
            complete_pipeline_verified=all(
                (
                    source_verified,
                    viewer_verified,
                    ir_verified,
                    chunk_verified,
                    embedding_verified,
                    index_verified,
                )
            ),
        )

    def _verify_vector_artifact(
        self,
        document: FinalCorpusDocument,
        *,
        embedding: FinalEmbeddingCorpusManifest | None,
        embedding_artifact: FinalVectorArtifact | None,
    ) -> tuple[bool, bool]:
        if embedding is None:
            return False, False
        candidates = tuple(
            self._paths.vector_cache_root.glob(
                f"**/{embedding.runtime_fingerprint}/{document.document_id}/"
                f"{document.chunk_set_sha256}/vectors.npy"
            )
        )
        available = bool(candidates)
        if embedding_artifact is None:
            return available, False
        verified = tuple(
            value
            for value in candidates
            if _file_matches(
                value,
                sha256=embedding_artifact.vector_file_sha256,
                size=embedding_artifact.vector_file_size_bytes,
            )
        )
        return available, len(verified) == 1

    def _embedding_available(
        self,
        document: FinalCorpusDocument,
        embedding: FinalEmbeddingCorpusManifest | None,
    ) -> bool:
        if _embedding_artifact(document.document_id, embedding) is not None:
            return True
        return any(
            self._paths.vector_cache_root.glob(
                f"**/{document.document_id}/{document.chunk_set_sha256}/vectors.npy"
            )
        )

    def _artifact_paths(
        self,
        document: FinalCorpusDocument,
    ) -> tuple[Path, Path, Path, Path]:
        raw_root = self._paths.repository_root / "data" / "raw"
        if document.source.source_kind == "sec_inline_xbrl_html":
            document_root = (
                raw_root / "final-corpus-v1" / "documents" / document.document_id
            )
            return (
                document_root
                / "source"
                / f"{document.source.source_sha256}.html",
                document_root
                / "viewer"
                / f"{document.viewer_pdf.pdf_sha256}.pdf",
                document_root
                / "document-ir"
                / f"{document.document_ir_sha256}.json",
                document_root
                / "chunk-set"
                / f"{document.chunk_set_sha256}.json",
            )
        source = raw_root / build_source_object_key(
            document.document_id,
            document.source.source_sha256,
        )
        ir = raw_root / build_document_ir_object_key(
            document.document_id,
            document.source.source_sha256,
            document.parser_fingerprint,
        )
        chunk = raw_root / build_chunk_set_object_key(
            document.document_id,
            document.document_ir_sha256,
            document.chunk_config_fingerprint,
        )
        return source, source, ir, chunk

    def _load_corpus(self) -> FinalCorpusManifest:
        try:
            corpus = parse_final_corpus_manifest_bytes(
                self._paths.final_corpus_path.read_bytes()
            )
            validate_final_corpus_manifest(corpus)
            return corpus
        except (OSError, RuntimeError, ValueError) as error:
            raise DocumentOperationsArtifactError(
                "Final corpus is unavailable or invalid."
            ) from error

    def _load_embedding_optional(
        self,
        corpus: FinalCorpusManifest,
    ) -> FinalEmbeddingCorpusManifest | None:
        if not self._paths.final_embedding_manifest_path.is_file():
            return None
        try:
            value = load_final_embedding_manifest(
                self._paths.final_embedding_manifest_path
            )
        except (OSError, RuntimeError, ValueError) as error:
            raise DocumentOperationsArtifactError(
                "Final embedding Manifest is invalid."
            ) from error
        if value.corpus_fingerprint != corpus.fingerprint:
            raise DocumentOperationsArtifactError(
                "Final embedding Manifest belongs to a different corpus."
            )
        return value

    def _load_index_optional(
        self,
        corpus: FinalCorpusManifest,
        embedding: FinalEmbeddingCorpusManifest | None,
    ) -> FinalIndexReport | None:
        if not self._paths.final_index_report_path.is_file():
            return None
        try:
            value = load_final_index_report(self._paths.final_index_report_path)
        except (OSError, RuntimeError, ValueError) as error:
            raise DocumentOperationsArtifactError(
                "Final index Report is invalid."
            ) from error
        if value.corpus_fingerprint != corpus.fingerprint:
            raise DocumentOperationsArtifactError(
                "Final index Report belongs to a different corpus."
            )
        if (
            embedding is not None
            and value.embedding_manifest_fingerprint != embedding.fingerprint
        ):
            raise DocumentOperationsArtifactError(
                "Final index and embedding identities conflict."
            )
        return value

    def _find_document(
        self,
        corpus: FinalCorpusManifest,
        document_id: str,
    ) -> FinalCorpusDocument:
        value = next(
            (item for item in corpus.documents if item.document_id == document_id),
            None,
        )
        if value is None:
            raise DocumentOperationsDocumentNotFound(document_id)
        return value

    def _latest_operations(self) -> dict[str, DocumentOperation]:
        latest: dict[str, DocumentOperation] = {}
        for operation in self._repository.list(limit=500):
            latest.setdefault(operation.document_id, operation)
        return latest


def _embedding_artifact(
    document_id: str,
    manifest: FinalEmbeddingCorpusManifest | None,
) -> FinalVectorArtifact | None:
    if manifest is None:
        return None
    return next(
        (value for value in manifest.artifacts if value.document_id == document_id),
        None,
    )


def _ingestion_status(
    *,
    source_available: bool,
    viewer_available: bool,
    ir_available: bool,
    chunk_available: bool,
    embedding_available: bool,
    indexed: bool,
    latest_operation: DocumentOperation | None,
) -> IngestionStatus:
    if latest_operation is not None and latest_operation.status == "FAILED":
        return "failed"
    if not source_available:
        return "failed"
    if not viewer_available or not ir_available:
        return "parsing"
    if not chunk_available:
        return "chunking"
    if not embedding_available:
        return "embedding"
    if indexed:
        return "indexed"
    return "embedding"


def _operation_detail(value: DocumentOperation) -> DocumentOperationDetail:
    return DocumentOperationDetail(
        operation_id=value.operation_id,
        document_id=value.document_id,
        action=value.action,
        status=value.status,
        stage=value.stage,
        execution_mode=value.execution_mode,
        trace_id=value.trace_id,
        requested_at=value.requested_at,
        started_at=value.started_at,
        completed_at=value.completed_at,
        failure_code=value.failure_code,
        public_detail=value.public_detail,
        row_version=value.row_version,
        cli_required=value.execution_mode == "explicit_cli" and value.status == "QUEUED",
    )


def _file_matches(path: Path, *, sha256: str, size: int | None = None) -> bool:
    if not path.is_file():
        return False
    if size is not None and path.stat().st_size != size:
        return False
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == sha256
