"""Selected embedding and corpus-index foundation identities for M9."""

import hashlib
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Literal

from alphalens_core.indexing import IndexConfig, MappingScalar
from alphalens_core.temporal import (
    TemporalCorpusBatchReport,
    TemporalCorpusManifest,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_eval.embedding_selection import (
    EmbeddingModelSelectionConfig,
    EmbeddingModelSelectionReport,
)

FOUNDATION_ID_PATTERN = r"^[a-z][a-z0-9._-]{2,159}$"
SHA256_PATTERN = r"^[0-9a-f]{64}$"
MODEL_REVISION_PATTERN = r"^[0-9a-f]{40}$"
DOCUMENT_ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{2,127}$"
MANIFEST_FILE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{1,180}\.json$"
INDEX_NAME_PATTERN = r"^[a-z0-9][a-z0-9_-]{1,254}$"


class IndexFoundationError(ValueError):
    """Raised when committed M9 configuration cannot be trusted."""


class IndexFoundationIntegrityError(IndexFoundationError):
    """Raised when a canonical M9 report or manifest has drifted."""


class FoundationModel(BaseModel):
    """Strict immutable M9 model."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class FoundationSelectionIdentity(FoundationModel):
    config_version: Literal["embedding-model-selection-onnx-int8-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    report_version: Literal["embedding_model_selection_foundation_v1"]
    report_fingerprint: str = Field(pattern=SHA256_PATTERN)
    run_id: str = Field(pattern=SHA256_PATTERN)


class FoundationCorpusIdentity(FoundationModel):
    corpus_id: Literal["temporal_repurchase_foundation"]
    corpus_version: Literal["temporal_repurchase_foundation_v1"]
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)


class QwenFoundationEmbeddingConfig(FoundationModel):
    """Committed projection of the selected M8 candidate for index construction."""

    schema_version: Literal["1.0"]
    config_version: Literal["qwen3-embedding-0.6b-foundation-v1"]
    purpose: Literal["FOUNDATION_INDEXING"]
    selection: FoundationSelectionIdentity
    corpus: FoundationCorpusIdentity
    candidate_id: Literal["qwen3-embedding-0.6b"]
    candidate_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    model_id: Literal["Qwen/Qwen3-Embedding-0.6B"]
    model_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    tokenizer_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    runtime_fingerprint: str = Field(pattern=SHA256_PATTERN)
    onnx_model_sha256: str = Field(pattern=SHA256_PATTERN)
    onnx_data_sha256: str = Field(pattern=SHA256_PATTERN)
    tokenizer_files_sha256: str = Field(pattern=SHA256_PATTERN)
    provider: Literal["onnxruntime"]
    execution_provider: Literal["CPUExecutionProvider"]
    quantization: Literal["dynamic_qint8"]
    target_isa_profile: Literal["avx2"]
    pooling: Literal["last_token"]
    dimensions: Literal[1024]
    distance_metric: Literal["cosine"]
    normalized: Literal[True]
    maximum_sequence_length: Literal[1024]
    input_field: Literal["contextualized_content"]
    query_instruction: str = Field(min_length=20, max_length=400)
    query_template: Literal["Instruct: {instruction}\nQuery:{query}"]
    selected_for_indexing: Literal[True]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    product_retrieval_available: Literal[False]
    reranker_evaluated: Literal[False]

    @model_validator(mode="after")
    def validate_revisions(self) -> "QwenFoundationEmbeddingConfig":
        if self.model_revision != self.tokenizer_revision:
            raise ValueError("foundation model and tokenizer revisions must match")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_foundation_embedding_config_bytes(self)
        ).hexdigest()

    def format_query(self, question: str) -> str:
        if not question:
            raise ValueError("foundation embedding query cannot be empty")
        return self.query_template.format(
            instruction=self.query_instruction,
            query=question,
        )


class FoundationVectorArtifact(FoundationModel):
    """One verified immutable selected-Qwen vector artifact."""

    ordinal: int = Field(ge=0)
    manifest_file_name: str = Field(pattern=MANIFEST_FILE_PATTERN)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    split: Literal["development", "held_out"]
    published_date: date
    source_hash: str = Field(pattern=SHA256_PATTERN)
    document_ir_hash: str = Field(pattern=SHA256_PATTERN)
    chunk_set_hash: str = Field(pattern=SHA256_PATTERN)
    chunk_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    cache_manifest_fingerprint: str = Field(pattern=SHA256_PATTERN)
    vector_file_sha256: str = Field(pattern=SHA256_PATTERN)
    vector_file_size_bytes: int = Field(ge=1)
    ordered_chunk_ids_sha256: str = Field(pattern=SHA256_PATTERN)
    vector_count: int = Field(ge=1)
    dimensions: Literal[1024]
    maximum_token_count: int = Field(ge=1, le=1024)
    truncated_input_count: Literal[0]
    normalized_vectors: Literal[True]

    @model_validator(mode="after")
    def validate_company_code(self) -> "FoundationVectorArtifact":
        if self.company_code != self.company_code.strip().upper():
            raise ValueError("foundation artifact company_code must be uppercase")
        return self


class FoundationEmbeddingCorpusManifest(FoundationModel):
    """Compact Git-owned identity for all selected Qwen vector artifacts."""

    schema_version: Literal["1.0"]
    manifest_id: Literal["qwen_embedding_corpus_foundation"]
    manifest_version: Literal["qwen_embedding_corpus_foundation_v1"]
    generated_on: date
    selection: FoundationSelectionIdentity
    corpus: FoundationCorpusIdentity
    batch_report_fingerprint: str = Field(pattern=SHA256_PATTERN)
    embedding_config_version: Literal["qwen3-embedding-0.6b-foundation-v1"]
    embedding_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    candidate_id: Literal["qwen3-embedding-0.6b"]
    runtime_fingerprint: str = Field(pattern=SHA256_PATTERN)
    artifacts: tuple[FoundationVectorArtifact, ...] = Field(min_length=2)
    company_count: int = Field(ge=2)
    document_count: int = Field(ge=2)
    child_count: int = Field(ge=1)
    all_vector_artifacts_verified: Literal[True]
    selected_for_indexing: Literal[True]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    product_retrieval_available: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_manifest(self) -> "FoundationEmbeddingCorpusManifest":
        if [artifact.ordinal for artifact in self.artifacts] != list(
            range(len(self.artifacts))
        ):
            raise ValueError("foundation artifact ordinals must be contiguous")
        document_ids = [artifact.document_id for artifact in self.artifacts]
        manifest_names = [
            artifact.manifest_file_name for artifact in self.artifacts
        ]
        if len(document_ids) != len(set(document_ids)):
            raise ValueError("foundation vector document IDs must be unique")
        if len(manifest_names) != len(set(manifest_names)):
            raise ValueError("foundation vector Manifest filenames must be unique")
        expected_order = tuple(
            artifact.document_id
            for artifact in sorted(
                self.artifacts,
                key=lambda artifact: (
                    artifact.company_code,
                    artifact.published_date,
                    artifact.document_id,
                ),
            )
        )
        if tuple(document_ids) != expected_order:
            raise ValueError("foundation vector artifacts are not canonically ordered")
        if self.document_count != len(self.artifacts):
            raise ValueError("foundation document_count does not match artifacts")
        if self.company_count != len(
            {artifact.company_code for artifact in self.artifacts}
        ):
            raise ValueError("foundation company_count does not match artifacts")
        if self.child_count != sum(
            artifact.vector_count for artifact in self.artifacts
        ):
            raise ValueError("foundation child_count does not match artifacts")
        if any(
            artifact.dimensions != 1024
            or artifact.truncated_input_count != 0
            or not artifact.normalized_vectors
            for artifact in self.artifacts
        ):
            raise ValueError("foundation vector shape boundary drifted")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_foundation_embedding_manifest_bytes(self)
        ).hexdigest()


class FoundationIndexReport(FoundationModel):
    """Verified publication state for the selected-Qwen corpus index."""

    schema_version: Literal["1.0"]
    report_id: Literal["qwen_corpus_index_foundation"]
    report_version: Literal["qwen_corpus_index_foundation_v1"]
    published_on: date
    status: Literal["FOUNDATION_INDEX_PUBLISHED"]
    selection: FoundationSelectionIdentity
    corpus: FoundationCorpusIdentity
    embedding_config_version: Literal["qwen3-embedding-0.6b-foundation-v1"]
    embedding_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    embedding_manifest_version: Literal["qwen_embedding_corpus_foundation_v1"]
    embedding_manifest_fingerprint: str = Field(pattern=SHA256_PATTERN)
    index_config_version: Literal["elasticsearch-filings-foundation-v1"]
    index_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    index_identity: str = Field(pattern=SHA256_PATTERN)
    index_name: str = Field(pattern=INDEX_NAME_PATTERN)
    alias_name: Literal["alphalens_filings_foundation_current"]
    engine: Literal["elasticsearch"]
    engine_version: str = Field(min_length=1, max_length=40)
    required_plugins: tuple[str, ...] = Field(min_length=1)
    company_count: int = Field(ge=2)
    source_document_count: int = Field(ge=2)
    indexed_child_count: int = Field(ge=1)
    complete_chunk_id_set_hash: str = Field(pattern=SHA256_PATTERN)
    plugin_verified: Literal[True]
    mapping_meta_verified: Literal[True]
    document_count_verified: Literal[True]
    complete_chunk_id_set_verified: Literal[True]
    exact_id_smoke_verified: Literal[True]
    alias_target_verified: Literal[True]
    selected_model_indexed: Literal[True]
    product_retrieval_available: Literal[False]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    reranker_evaluated: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_foundation_index_report_bytes(self)
        ).hexdigest()


def load_foundation_embedding_config(
    path: Path,
) -> QwenFoundationEmbeddingConfig:
    return _load_json_model(
        path,
        QwenFoundationEmbeddingConfig,
        "foundation embedding config",
    )


def canonical_foundation_embedding_config_bytes(
    config: QwenFoundationEmbeddingConfig,
) -> bytes:
    return _canonical_compact_json_bytes(config)


def load_foundation_embedding_manifest(
    path: Path,
) -> FoundationEmbeddingCorpusManifest:
    return _load_canonical_model(
        path,
        FoundationEmbeddingCorpusManifest,
        canonical_foundation_embedding_manifest_bytes,
        "foundation embedding manifest",
    )


def parse_foundation_embedding_manifest_bytes(
    payload: bytes,
) -> FoundationEmbeddingCorpusManifest:
    return _parse_canonical_model(
        payload,
        FoundationEmbeddingCorpusManifest,
        canonical_foundation_embedding_manifest_bytes,
        "foundation embedding manifest",
    )


def canonical_foundation_embedding_manifest_bytes(
    manifest: FoundationEmbeddingCorpusManifest,
) -> bytes:
    return _canonical_pretty_json_bytes(manifest)


def load_foundation_index_report(path: Path) -> FoundationIndexReport:
    return _load_canonical_model(
        path,
        FoundationIndexReport,
        canonical_foundation_index_report_bytes,
        "foundation index report",
    )


def parse_foundation_index_report_bytes(
    payload: bytes,
) -> FoundationIndexReport:
    return _parse_canonical_model(
        payload,
        FoundationIndexReport,
        canonical_foundation_index_report_bytes,
        "foundation index report",
    )


def canonical_foundation_index_report_bytes(
    report: FoundationIndexReport,
) -> bytes:
    return _canonical_pretty_json_bytes(report)


def validate_foundation_embedding_config(
    config: QwenFoundationEmbeddingConfig,
    *,
    selection_config: EmbeddingModelSelectionConfig,
    selection_report: EmbeddingModelSelectionReport,
) -> None:
    """Cross-check M9 config against the immutable M8 winner and runtime."""

    if (
        selection_report.decision.status
        != "FOUNDATION_SELECTED_FOR_INDEXING"
        or selection_report.decision.selected_candidate_id
        != config.candidate_id
    ):
        raise IndexFoundationIntegrityError(
            "M8 report does not select the configured foundation candidate."
        )
    candidate_config = next(
        (
            candidate
            for candidate in selection_config.candidates
            if candidate.candidate_id == config.candidate_id
        ),
        None,
    )
    candidate_report = next(
        (
            candidate
            for candidate in selection_report.candidates
            if candidate.candidate_id == config.candidate_id
        ),
        None,
    )
    if candidate_config is None or candidate_report is None:
        raise IndexFoundationIntegrityError(
            "Selected candidate is missing from the M8 artifacts."
        )
    runtime = candidate_report.runtime
    if (
        config.selection.config_version != selection_config.config_version
        or config.selection.config_fingerprint != selection_config.fingerprint
        or config.selection.report_version != selection_report.report_version
        or config.selection.report_fingerprint != selection_report.fingerprint
        or config.selection.run_id != selection_report.run_id
        or config.corpus.corpus_id != selection_report.corpus.corpus_id
        or config.corpus.corpus_version
        != selection_report.corpus.corpus_version
        or config.corpus.corpus_fingerprint
        != selection_report.corpus.corpus_fingerprint
        or config.candidate_config_fingerprint != candidate_config.fingerprint
        or config.model_id != candidate_config.model_id
        or config.model_revision != candidate_config.model_revision
        or config.tokenizer_revision != candidate_config.tokenizer_revision
        or config.pooling != candidate_config.pooling
        or config.dimensions != candidate_config.dimensions
        or config.maximum_sequence_length != candidate_config.max_length
        or config.query_instruction != candidate_config.query_instruction
        or config.query_template != candidate_config.query_template
        or config.runtime_fingerprint != runtime.runtime_fingerprint
        or config.onnx_model_sha256 != runtime.onnx_model_sha256
        or config.onnx_data_sha256 != runtime.onnx_data_sha256
        or config.tokenizer_files_sha256 != runtime.tokenizer_files_sha256
        or config.execution_provider != runtime.execution_provider
        or config.quantization != runtime.quantization
        or not candidate_report.gate.passed
    ):
        raise IndexFoundationIntegrityError(
            "M9 foundation config conflicts with the immutable M8 result."
        )


def validate_foundation_embedding_manifest(
    manifest: FoundationEmbeddingCorpusManifest,
    *,
    embedding_config: QwenFoundationEmbeddingConfig,
    corpus: TemporalCorpusManifest,
    batch_report: TemporalCorpusBatchReport,
) -> None:
    """Bind every compact vector identity to the exact M7 corpus and batch."""

    if (
        manifest.selection != embedding_config.selection
        or manifest.corpus != embedding_config.corpus
        or manifest.embedding_config_version
        != embedding_config.config_version
        or manifest.embedding_config_fingerprint
        != embedding_config.fingerprint
        or manifest.runtime_fingerprint
        != embedding_config.runtime_fingerprint
        or manifest.batch_report_fingerprint != batch_report.fingerprint
        or manifest.corpus.corpus_fingerprint != corpus.fingerprint
    ):
        raise IndexFoundationIntegrityError(
            "Foundation embedding Manifest identity drifted."
        )
    batch_by_id = {
        document.document_id: document for document in batch_report.documents
    }
    corpus_by_id = {
        document.document_id: document for document in corpus.documents
    }
    if set(batch_by_id) != set(corpus_by_id):
        raise IndexFoundationIntegrityError(
            "Temporal corpus and batch document sets drifted."
        )
    if set(batch_by_id) != {
        artifact.document_id for artifact in manifest.artifacts
    }:
        raise IndexFoundationIntegrityError(
            "Foundation vector document set drifted."
        )
    for artifact in manifest.artifacts:
        batch = batch_by_id[artifact.document_id]
        corpus_document = corpus_by_id[artifact.document_id]
        if (
            artifact.manifest_file_name
            != corpus_document.manifest_file_name
            or artifact.company_code != corpus_document.company_code
            or artifact.split != corpus_document.split
            or artifact.published_date != batch.published_date
            or artifact.source_hash != batch.source_hash
            or artifact.document_ir_hash != batch.document_ir_hash
            or artifact.chunk_set_hash != batch.chunk_set_hash
            or artifact.chunk_config_fingerprint
            != batch.chunk_config_fingerprint
            or artifact.vector_count != batch.child_count
        ):
            raise IndexFoundationIntegrityError(
                f"Foundation vector identity drifted for "
                f"{artifact.document_id}."
            )


def build_foundation_index_identity(
    *,
    corpus_fingerprint: str,
    embedding_manifest_fingerprint: str,
    embedding_config_fingerprint: str,
    index_config_fingerprint: str,
    complete_chunk_id_set_hash: str,
) -> str:
    payload = {
        "complete_chunk_id_set_hash": complete_chunk_id_set_hash,
        "corpus_fingerprint": corpus_fingerprint,
        "embedding_config_fingerprint": embedding_config_fingerprint,
        "embedding_manifest_fingerprint": embedding_manifest_fingerprint,
        "index_config_fingerprint": index_config_fingerprint,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def expected_foundation_index_mapping_meta(
    *,
    report_selection: FoundationSelectionIdentity,
    corpus: FoundationCorpusIdentity,
    embedding_config: QwenFoundationEmbeddingConfig,
    embedding_manifest: FoundationEmbeddingCorpusManifest,
    index_config: IndexConfig,
    index_identity: str,
    complete_chunk_id_set_hash: str,
) -> dict[str, MappingScalar]:
    return {
        "alphalens_schema_version": "1.0",
        "index_purpose": "foundation_retrieval",
        "index_identity": index_identity,
        "corpus_fingerprint": corpus.corpus_fingerprint,
        "selection_report_fingerprint": report_selection.report_fingerprint,
        "embedding_manifest_fingerprint": embedding_manifest.fingerprint,
        "embedding_config_version": embedding_config.config_version,
        "embedding_config_fingerprint": embedding_config.fingerprint,
        "index_config_version": index_config.config_version,
        "index_config_fingerprint": index_config.fingerprint,
        "chunk_id_set_hash": complete_chunk_id_set_hash,
        "company_count": embedding_manifest.company_count,
        "source_document_count": embedding_manifest.document_count,
        "indexed_child_count": embedding_manifest.child_count,
        "selected_model_indexed": True,
        "product_retrieval_available": False,
        "production_approved": False,
        "retrieval_quality_claimable": False,
        "reranker_evaluated": False,
    }


def validate_foundation_index_report(
    report: FoundationIndexReport,
    *,
    embedding_config: QwenFoundationEmbeddingConfig,
    embedding_manifest: FoundationEmbeddingCorpusManifest,
    index_config: IndexConfig,
) -> None:
    expected_identity = build_foundation_index_identity(
        corpus_fingerprint=embedding_manifest.corpus.corpus_fingerprint,
        embedding_manifest_fingerprint=embedding_manifest.fingerprint,
        embedding_config_fingerprint=embedding_config.fingerprint,
        index_config_fingerprint=index_config.fingerprint,
        complete_chunk_id_set_hash=report.complete_chunk_id_set_hash,
    )
    if (
        report.selection != embedding_config.selection
        or report.corpus != embedding_config.corpus
        or report.embedding_config_version != embedding_config.config_version
        or report.embedding_config_fingerprint != embedding_config.fingerprint
        or report.embedding_manifest_version
        != embedding_manifest.manifest_version
        or report.embedding_manifest_fingerprint
        != embedding_manifest.fingerprint
        or report.index_config_version != index_config.config_version
        or report.index_config_fingerprint != index_config.fingerprint
        or report.index_identity != expected_identity
        or report.alias_name != index_config.alias_name
        or report.company_count != embedding_manifest.company_count
        or report.source_document_count != embedding_manifest.document_count
        or report.indexed_child_count != embedding_manifest.child_count
        or tuple(sorted(report.required_plugins))
        != tuple(sorted(index_config.required_plugins))
    ):
        raise IndexFoundationIntegrityError(
            "Foundation index report conflicts with committed identities."
        )


def _load_json_model[ModelT: BaseModel](
    path: Path,
    model_type: type[ModelT],
    label: str,
) -> ModelT:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise IndexFoundationError(f"{label.title()} {resolved} does not exist.")
    try:
        payload = json.loads(resolved.read_text(encoding="utf-8"))
        return model_type.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValidationError) as error:
        raise IndexFoundationError(
            f"{label.title()} {resolved} is not valid schema 1.0 JSON."
        ) from error


def _load_canonical_model[ModelT: BaseModel](
    path: Path,
    model_type: type[ModelT],
    serializer: Callable[[ModelT], bytes],
    label: str,
) -> ModelT:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise IndexFoundationIntegrityError(
            f"{label.title()} {resolved} does not exist."
        )
    try:
        payload = resolved.read_bytes()
    except OSError as error:
        raise IndexFoundationIntegrityError(
            f"{label.title()} {resolved} cannot be read."
        ) from error
    return _parse_canonical_model(
        payload,
        model_type,
        serializer,
        label,
    )


def _parse_canonical_model[ModelT: BaseModel](
    payload: bytes,
    model_type: type[ModelT],
    serializer: Callable[[ModelT], bytes],
    label: str,
) -> ModelT:
    try:
        model = model_type.model_validate_json(payload)
    except ValidationError as error:
        raise IndexFoundationIntegrityError(
            f"{label.title()} does not satisfy schema 1.0."
        ) from error
    expected = serializer(model)
    if expected != payload:
        raise IndexFoundationIntegrityError(
            f"{label.title()} bytes are not canonical."
        )
    return model


def _canonical_compact_json_bytes(model: BaseModel) -> bytes:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def _canonical_pretty_json_bytes(model: BaseModel) -> bytes:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()
