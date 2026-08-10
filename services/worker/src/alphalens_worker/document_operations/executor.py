"""Execute only fixed local M23 reprocess and reindex operations."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, cast

from alphalens_api.operations.persistence import DocumentOperationAction
from alphalens_core.chunks import (
    build_chunk_set_object_key,
    canonical_chunk_set_bytes,
    chunk_set_sha256,
    load_chunk_config,
)
from alphalens_core.documents import (
    build_document_ir_object_key,
    build_source_object_key,
    canonical_document_ir_bytes,
    document_ir_sha256,
    load_pdf_parser_config,
    parse_document_ir_bytes,
)
from alphalens_core.final_corpus import (
    FinalCorpusDocument,
    FinalCorpusManifest,
    parse_final_corpus_manifest_bytes,
    validate_final_corpus_manifest,
)
from alphalens_core.indexing import ElasticsearchSearchIndexBackend, load_index_config
from pydantic import BaseModel, ConfigDict

from alphalens_worker.chunking.builder import (
    ChunkDocumentMetadata,
    ParentChildChunkBuilder,
)
from alphalens_worker.final_index import FinalIndexPaths, FinalIndexService
from alphalens_worker.parsing.parser import PyMuPDFDocumentParser


class FinalDocumentOperationError(RuntimeError):
    """Stable failure emitted by the fixed M23 executor."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class FinalDocumentOperationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    action: Literal["REPARSE", "RECHUNK", "REEMBED", "REINDEX"]
    document_id: str
    status: Literal["COMPLETED"]
    stage: Literal["parsing", "chunking", "embedding", "indexed"]
    artifact_status: Literal["VERIFIED", "RESTORED", "PUBLISHED"]
    artifact_fingerprint: str
    detail: str
    arbitrary_execution_enabled: Literal[False] = False
    runtime_network_access: Literal[False] = False
    destructive_source_delete_performed: Literal[False] = False
    production_approved: Literal[False] = False


@dataclass(frozen=True)
class _ChunkSource:
    expected_sha256: str


@dataclass(frozen=True)
class _ChunkDocument:
    document_id: str
    document_type: str
    company_name: str
    title: str
    published_date: date
    source: _ChunkSource


class FinalDocumentOperationExecutor:
    """Run one allowlisted operation without interpreting stored commands."""

    def __init__(self, *, repository_root: Path) -> None:
        self._root = repository_root.expanduser().resolve()
        self._corpus_path = (
            self._root / "data" / "corpora" / "alphalens-final-corpus-v1.json"
        )

    def execute(
        self,
        *,
        document_id: str,
        action: DocumentOperationAction,
    ) -> FinalDocumentOperationResult:
        corpus = self._load_corpus()
        document = self._find_document(corpus, document_id)
        if action == "REPARSE":
            return self._reparse(document)
        if action == "RECHUNK":
            return self._rechunk(document)
        if action == "REEMBED":
            return self._reembed(corpus, document)
        if action == "REINDEX":
            return self._reindex(corpus, document)
        raise FinalDocumentOperationError(
            "document_operation_action_not_executable",
            "Only fixed reparse, rechunk, re-embed, and reindex actions are executable.",
        )

    def _reparse(
        self,
        document: FinalCorpusDocument,
    ) -> FinalDocumentOperationResult:
        _, viewer_path, ir_path, _ = self._artifact_paths(document)
        if not _file_matches(
            viewer_path,
            sha256=document.viewer_pdf.pdf_sha256,
            size=document.viewer_pdf.pdf_size_bytes,
        ):
            raise FinalDocumentOperationError(
                "document_operation_viewer_identity_conflict",
                "The immutable viewer PDF is missing or conflicts with the corpus.",
            )
        parser_config = load_pdf_parser_config(
            self._root / "configs" / "parser" / "pymupdf-v1.json"
        )
        if parser_config.fingerprint != document.parser_fingerprint:
            raise FinalDocumentOperationError(
                "document_operation_parser_identity_conflict",
                "The configured parser identity differs from the frozen document.",
            )
        parsed = PyMuPDFDocumentParser(parser_config).parse(
            viewer_path,
            document_id=document.document_id,
            source_sha256=document.viewer_pdf.pdf_sha256,
        )
        payload = canonical_document_ir_bytes(parsed)
        fingerprint = document_ir_sha256(payload)
        if fingerprint != document.document_ir_sha256:
            raise FinalDocumentOperationError(
                "document_operation_reparse_drift",
                "Deterministic reparse output differs from the frozen DocumentIR.",
            )
        status = _write_or_verify(ir_path, payload)
        return FinalDocumentOperationResult(
            action="REPARSE",
            document_id=document.document_id,
            status="COMPLETED",
            stage="parsing",
            artifact_status=status,
            artifact_fingerprint=fingerprint,
            detail="Deterministic PyMuPDF output matches the frozen DocumentIR identity.",
        )

    def _rechunk(
        self,
        document: FinalCorpusDocument,
    ) -> FinalDocumentOperationResult:
        _, _, ir_path, chunk_path = self._artifact_paths(document)
        if not _file_matches(ir_path, sha256=document.document_ir_sha256):
            raise FinalDocumentOperationError(
                "document_operation_document_ir_identity_conflict",
                "The frozen DocumentIR is missing or conflicts with the corpus.",
            )
        document_ir = parse_document_ir_bytes(ir_path.read_bytes())
        config = self._chunk_config(document)
        source_hash = document.viewer_pdf.pdf_sha256
        metadata = _ChunkDocument(
            document_id=document.document_id,
            document_type=document.document_type,
            company_name=document.company_name,
            title=document.title,
            published_date=document.filing_date,
            source=_ChunkSource(expected_sha256=source_hash),
        )
        chunk_set = ParentChildChunkBuilder(config).build(
            document_ir,
            document_ir_sha256=document.document_ir_sha256,
            document=cast(ChunkDocumentMetadata, metadata),
        )
        payload = canonical_chunk_set_bytes(chunk_set)
        fingerprint = chunk_set_sha256(payload)
        if (
            fingerprint != document.chunk_set_sha256
            or len(chunk_set.parents) != document.parent_count
            or len(chunk_set.children) != document.child_count
        ):
            raise FinalDocumentOperationError(
                "document_operation_rechunk_drift",
                "Deterministic rechunk output differs from the frozen ChunkSet.",
            )
        status = _write_or_verify(chunk_path, payload)
        return FinalDocumentOperationResult(
            action="RECHUNK",
            document_id=document.document_id,
            status="COMPLETED",
            stage="chunking",
            artifact_status=status,
            artifact_fingerprint=fingerprint,
            detail="Structure-aware Parent/Child output matches the frozen ChunkSet.",
        )

    def _reembed(
        self,
        corpus: FinalCorpusManifest,
        document: FinalCorpusDocument,
    ) -> FinalDocumentOperationResult:
        result = self._final_index_service().ensure_embeddings(
            published_on=corpus.frozen_on,
            write=True,
        )
        return FinalDocumentOperationResult(
            action="REEMBED",
            document_id=document.document_id,
            status="COMPLETED",
            stage="embedding",
            artifact_status="PUBLISHED",
            artifact_fingerprint=result.embedding_manifest_fingerprint,
            detail=(
                "The immutable selected-Qwen final-corpus caches and Manifest are complete; "
                "the requested document is covered by the corpus-wide identity."
            ),
        )

    def _reindex(
        self,
        corpus: FinalCorpusManifest,
        document: FinalCorpusDocument,
    ) -> FinalDocumentOperationResult:
        result = self._final_index_service().publish(
            published_on=corpus.frozen_on,
            write=True,
        )
        return FinalDocumentOperationResult(
            action="REINDEX",
            document_id=document.document_id,
            status="COMPLETED",
            stage="indexed",
            artifact_status="PUBLISHED",
            artifact_fingerprint=result.index_report_fingerprint,
            detail=(
                "The immutable final index and atomic Alias are complete; the requested "
                "document is covered by the complete Child-ID set."
            ),
        )

    def _chunk_config(self, document: FinalCorpusDocument):
        candidates = (
            self._root / "configs" / "chunking" / "parent-child-filings-v2.json",
            self._root / "configs" / "chunking" / "parent-child-corrections-v1.json",
        )
        for path in candidates:
            config = load_chunk_config(path)
            if config.fingerprint == document.chunk_config_fingerprint:
                return config
        raise FinalDocumentOperationError(
            "document_operation_chunk_config_missing",
            "No committed Chunk Config matches the frozen document identity.",
        )

    def _final_index_service(self) -> FinalIndexService:
        config = load_index_config(
            self._root
            / "configs"
            / "indexing"
            / "elasticsearch-final-corpus-v1.json"
        )
        return FinalIndexService(
            paths=FinalIndexPaths(
                selection_config_path=(
                    self._root
                    / "configs"
                    / "eval"
                    / "embedding-model-selection-onnx-int8-v1.json"
                ),
                selection_report_path=(
                    self._root
                    / "data"
                    / "eval"
                    / "runs"
                    / "embedding-model-selection-foundation-v1.json"
                ),
                foundation_embedding_config_path=(
                    self._root
                    / "configs"
                    / "embedding"
                    / "qwen3-embedding-0.6b-foundation-v1.json"
                ),
                final_embedding_config_path=(
                    self._root
                    / "configs"
                    / "embedding"
                    / "qwen3-embedding-0.6b-final-corpus-v1.json"
                ),
                final_corpus_path=self._corpus_path,
                raw_root=self._root / "data" / "raw",
                runtime_root=self._root / "data" / "raw" / "model-runtime",
                foundation_vector_cache_root=(
                    self._root / "data" / "raw" / "model-vectors"
                ),
                vector_cache_root=(
                    self._root
                    / "data"
                    / "raw"
                    / "model-vectors"
                    / "final-corpus-v1"
                ),
                embedding_manifest_path=(
                    self._root
                    / "data"
                    / "corpora"
                    / "reports"
                    / "qwen-embedding-final-corpus-v1.json"
                ),
                index_report_path=(
                    self._root
                    / "data"
                    / "corpora"
                    / "reports"
                    / "qwen-final-corpus-index-v1.json"
                ),
            ),
            index_config=config,
            search_backend=ElasticsearchSearchIndexBackend(
                url="http://127.0.0.1:9200",
                request_timeout_seconds=config.request_timeout_seconds,
            ),
        )

    def _artifact_paths(
        self,
        document: FinalCorpusDocument,
    ) -> tuple[Path, Path, Path, Path]:
        raw_root = self._root / "data" / "raw"
        if document.source.source_kind == "sec_inline_xbrl_html":
            document_root = (
                raw_root / "final-corpus-v1" / "documents" / document.document_id
            )
            return (
                document_root / "source" / f"{document.source.source_sha256}.html",
                document_root / "viewer" / f"{document.viewer_pdf.pdf_sha256}.pdf",
                document_root
                / "document-ir"
                / f"{document.document_ir_sha256}.json",
                document_root / "chunk-set" / f"{document.chunk_set_sha256}.json",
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
            corpus = parse_final_corpus_manifest_bytes(self._corpus_path.read_bytes())
            validate_final_corpus_manifest(corpus)
            return corpus
        except (OSError, RuntimeError, ValueError) as error:
            raise FinalDocumentOperationError(
                "document_operation_corpus_unavailable",
                "The frozen final corpus is unavailable or invalid.",
            ) from error

    @staticmethod
    def _find_document(
        corpus: FinalCorpusManifest,
        document_id: str,
    ) -> FinalCorpusDocument:
        document = next(
            (value for value in corpus.documents if value.document_id == document_id),
            None,
        )
        if document is None:
            raise FinalDocumentOperationError(
                "document_operation_document_not_found",
                "The requested document is outside the frozen final corpus.",
            )
        return document


def _write_or_verify(
    path: Path,
    payload: bytes,
) -> Literal["VERIFIED", "RESTORED"]:
    if path.is_file():
        if path.read_bytes() != payload:
            raise FinalDocumentOperationError(
                "document_operation_immutable_artifact_conflict",
                "Existing immutable artifact bytes conflict with deterministic output.",
            )
        return "VERIFIED"
    if path.exists():
        raise FinalDocumentOperationError(
            "document_operation_artifact_path_conflict",
            "Expected immutable artifact path is not a regular file.",
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("xb") as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)
    return "RESTORED"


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
