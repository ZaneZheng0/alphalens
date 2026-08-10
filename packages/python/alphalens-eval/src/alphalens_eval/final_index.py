"""M21 selected-Qwen vector and Elasticsearch index identities."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Literal

from alphalens_core.final_corpus import (
    FinalCorpusManifest,
    FinalSplit,
    validate_final_corpus_manifest,
)
from alphalens_core.indexing import (
    IndexConfig,
    MappingScalar,
    build_physical_index_name,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_eval.index_foundation import (
    FoundationSelectionIdentity,
    QwenFoundationEmbeddingConfig,
)

_SHA256_PATTERN = r"^[0-9a-f]{64}$"
_DOCUMENT_ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{2,127}$"
_INDEX_NAME_PATTERN = r"^[a-z0-9][a-z0-9_-]{1,254}$"


class FinalIndexError(ValueError):
    """Raised when committed M21 final-index configuration is invalid."""


class FinalIndexIntegrityError(FinalIndexError):
    """Raised when canonical M21 vector or index identities drift."""


class _FinalIndexModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FinalQwenEmbeddingConfig(_FinalIndexModel):
    schema_version: Literal["1.0"]
    config_version: Literal["qwen3-embedding-0.6b-final-corpus-v1"]
    purpose: Literal["FINAL_CORPUS_INDEXING"]
    foundation_config_version: Literal["qwen3-embedding-0.6b-foundation-v1"]
    foundation_config_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    selection: FoundationSelectionIdentity
    candidate_id: Literal["qwen3-embedding-0.6b"]
    candidate_config_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    model_id: Literal["Qwen/Qwen3-Embedding-0.6B"]
    model_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    tokenizer_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    runtime_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    onnx_model_sha256: str = Field(pattern=_SHA256_PATTERN)
    onnx_data_sha256: str = Field(pattern=_SHA256_PATTERN)
    tokenizer_files_sha256: str = Field(pattern=_SHA256_PATTERN)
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
    long_input_policy: Literal["context_prefix_repeated_token_window_mean_pool_v1"]
    maximum_windows_per_input: Literal[4]
    token_window_overlap_tokens: Literal[64]
    silent_truncation_allowed: Literal[False]
    corpus_binding: Literal["runtime_final_corpus_manifest_identity"]
    selected_for_indexing: Literal[True]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]

    @model_validator(mode="after")
    def validate_revisions(self) -> FinalQwenEmbeddingConfig:
        if self.model_revision != self.tokenizer_revision:
            raise ValueError("Final Qwen model and tokenizer revisions must match")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_final_embedding_config_bytes(self)).hexdigest()


class FinalVectorArtifact(_FinalIndexModel):
    ordinal: int = Field(ge=0)
    document_id: str = Field(pattern=_DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    split: FinalSplit
    published_date: date
    chunk_source_hash: str = Field(pattern=_SHA256_PATTERN)
    document_ir_hash: str = Field(pattern=_SHA256_PATTERN)
    chunk_set_hash: str = Field(pattern=_SHA256_PATTERN)
    chunk_config_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    cache_manifest_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    vector_file_sha256: str = Field(pattern=_SHA256_PATTERN)
    vector_file_size_bytes: int = Field(ge=1)
    ordered_chunk_ids_sha256: str = Field(pattern=_SHA256_PATTERN)
    vector_count: int = Field(ge=1)
    dimensions: Literal[1024]
    maximum_token_count: int = Field(ge=1, le=1024)
    source_maximum_token_count: int = Field(ge=1)
    overflow_input_count: int = Field(ge=0)
    encoded_window_count: int = Field(ge=1)
    long_input_policy: Literal["context_prefix_repeated_token_window_mean_pool_v1"]
    truncated_input_count: Literal[0]
    normalized_vectors: Literal[True]

    @model_validator(mode="after")
    def validate_company_code(self) -> FinalVectorArtifact:
        if self.company_code != self.company_code.strip().upper():
            raise ValueError("Final vector company code must be uppercase and trimmed")
        if self.overflow_input_count > self.vector_count:
            raise ValueError("Final vector overflow count exceeds the Child count")
        if self.encoded_window_count < self.vector_count:
            raise ValueError("Final vector encoded windows cannot be fewer than Children")
        if self.source_maximum_token_count <= 1024:
            if self.overflow_input_count or self.encoded_window_count != self.vector_count:
                raise ValueError("Non-overflow vectors cannot report overflow windows")
        elif not self.overflow_input_count or self.encoded_window_count <= self.vector_count:
            raise ValueError("Over-limit vectors must report bounded overflow windows")
        return self


class FinalEmbeddingCorpusManifest(_FinalIndexModel):
    schema_version: Literal["1.0"]
    manifest_id: Literal["qwen_embedding_final_corpus"]
    manifest_version: Literal["qwen_embedding_final_corpus_v1"]
    generated_on: date
    corpus_id: Literal["alphalens_final_corpus"]
    corpus_version: Literal["alphalens_final_corpus_v1"]
    corpus_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    embedding_config_version: Literal["qwen3-embedding-0.6b-final-corpus-v1"]
    embedding_config_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    foundation_config_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    candidate_id: Literal["qwen3-embedding-0.6b"]
    runtime_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    artifacts: tuple[FinalVectorArtifact, ...] = Field(min_length=123, max_length=123)
    company_count: Literal[11]
    document_count: Literal[123]
    child_count: int = Field(ge=123)
    maximum_source_token_count: int = Field(ge=1)
    maximum_window_token_count: int = Field(ge=1, le=1024)
    overflow_input_count: int = Field(ge=0)
    encoded_window_count: int = Field(ge=123)
    long_input_policy: Literal["context_prefix_repeated_token_window_mean_pool_v1"]
    silent_truncation_allowed: Literal[False]
    all_vector_artifacts_verified: Literal[True]
    selected_for_indexing: Literal[True]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_manifest(self) -> FinalEmbeddingCorpusManifest:
        if tuple(value.ordinal for value in self.artifacts) != tuple(range(123)):
            raise ValueError("Final vector artifact ordinals must be contiguous")
        document_ids = tuple(value.document_id for value in self.artifacts)
        if len(document_ids) != len(set(document_ids)):
            raise ValueError("Final vector document IDs must be unique")
        if len({value.company_code for value in self.artifacts}) != self.company_count:
            raise ValueError("Final vector company count conflicts with artifacts")
        if sum(value.vector_count for value in self.artifacts) != self.child_count:
            raise ValueError("Final vector Child count conflicts with artifacts")
        split_counts = Counter(value.split for value in self.artifacts)
        if split_counts != Counter(
            {"development": 60, "held_out": 36, "final_test": 24, "adversarial": 3}
        ):
            raise ValueError("Final vector document split counts have drifted")
        if any(
            value.dimensions != 1024
            or value.truncated_input_count != 0
            or not value.normalized_vectors
            for value in self.artifacts
        ):
            raise ValueError("Final vector shape or truncation boundary drifted")
        if (
            self.maximum_source_token_count
            != max(value.source_maximum_token_count for value in self.artifacts)
            or self.maximum_window_token_count
            != max(value.maximum_token_count for value in self.artifacts)
            or self.overflow_input_count
            != sum(value.overflow_input_count for value in self.artifacts)
            or self.encoded_window_count
            != sum(value.encoded_window_count for value in self.artifacts)
            or any(value.long_input_policy != self.long_input_policy for value in self.artifacts)
        ):
            raise ValueError("Final vector overflow aggregates conflict with artifacts")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_final_embedding_manifest_bytes(self)).hexdigest()


class FinalIndexReport(_FinalIndexModel):
    schema_version: Literal["1.0"]
    report_id: Literal["qwen_final_corpus_index"]
    report_version: Literal["qwen_final_corpus_index_v1"]
    published_on: date
    status: Literal["FINAL_INDEX_PUBLISHED"]
    corpus_id: Literal["alphalens_final_corpus"]
    corpus_version: Literal["alphalens_final_corpus_v1"]
    corpus_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    embedding_config_version: Literal["qwen3-embedding-0.6b-final-corpus-v1"]
    embedding_config_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    embedding_manifest_version: Literal["qwen_embedding_final_corpus_v1"]
    embedding_manifest_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    index_config_version: Literal["elasticsearch-final-corpus-v1"]
    index_config_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    index_identity: str = Field(pattern=_SHA256_PATTERN)
    index_name: str = Field(pattern=_INDEX_NAME_PATTERN)
    alias_name: Literal["alphalens_final_corpus_current"]
    engine: Literal["elasticsearch"]
    engine_version: str = Field(min_length=1, max_length=40)
    required_plugins: tuple[str, ...] = Field(min_length=1)
    company_count: Literal[11]
    source_document_count: Literal[123]
    indexed_child_count: int = Field(ge=123)
    complete_chunk_id_set_hash: str = Field(pattern=_SHA256_PATTERN)
    plugin_verified: Literal[True]
    mapping_meta_verified: Literal[True]
    document_count_verified: Literal[True]
    complete_chunk_id_set_verified: Literal[True]
    exact_id_smoke_verified: Literal[True]
    alias_target_verified: Literal[True]
    selected_model_indexed: Literal[True]
    runtime_agent_network_access: Literal[False]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_final_index_report_bytes(self)).hexdigest()


def load_final_embedding_config(path: Path) -> FinalQwenEmbeddingConfig:
    return _load_model(
        path,
        parser=parse_final_embedding_config_bytes,
        label="Final embedding Config",
    )


def parse_final_embedding_config_bytes(payload: bytes) -> FinalQwenEmbeddingConfig:
    return _parse_canonical_model(
        payload,
        FinalQwenEmbeddingConfig,
        canonical_final_embedding_config_bytes,
        label="Final embedding Config",
    )


def canonical_final_embedding_config_bytes(config: FinalQwenEmbeddingConfig) -> bytes:
    return _canonical_json_bytes(config)


def load_final_embedding_manifest(path: Path) -> FinalEmbeddingCorpusManifest:
    return _load_model(
        path,
        parser=parse_final_embedding_manifest_bytes,
        label="Final embedding Manifest",
    )


def parse_final_embedding_manifest_bytes(payload: bytes) -> FinalEmbeddingCorpusManifest:
    return _parse_canonical_model(
        payload,
        FinalEmbeddingCorpusManifest,
        canonical_final_embedding_manifest_bytes,
        label="Final embedding Manifest",
    )


def canonical_final_embedding_manifest_bytes(manifest: FinalEmbeddingCorpusManifest) -> bytes:
    return _canonical_json_bytes(manifest)


def load_final_index_report(path: Path) -> FinalIndexReport:
    return _load_model(
        path,
        parser=parse_final_index_report_bytes,
        label="Final index Report",
    )


def parse_final_index_report_bytes(payload: bytes) -> FinalIndexReport:
    return _parse_canonical_model(
        payload,
        FinalIndexReport,
        canonical_final_index_report_bytes,
        label="Final index Report",
    )


def canonical_final_index_report_bytes(report: FinalIndexReport) -> bytes:
    return _canonical_json_bytes(report)


def validate_final_embedding_config(
    config: FinalQwenEmbeddingConfig,
    *,
    foundation_config: QwenFoundationEmbeddingConfig,
) -> None:
    expected = {
        "selection": foundation_config.selection,
        "candidate_id": foundation_config.candidate_id,
        "candidate_config_fingerprint": foundation_config.candidate_config_fingerprint,
        "model_id": foundation_config.model_id,
        "model_revision": foundation_config.model_revision,
        "tokenizer_revision": foundation_config.tokenizer_revision,
        "runtime_fingerprint": foundation_config.runtime_fingerprint,
        "onnx_model_sha256": foundation_config.onnx_model_sha256,
        "onnx_data_sha256": foundation_config.onnx_data_sha256,
        "tokenizer_files_sha256": foundation_config.tokenizer_files_sha256,
        "provider": foundation_config.provider,
        "execution_provider": foundation_config.execution_provider,
        "quantization": foundation_config.quantization,
        "target_isa_profile": foundation_config.target_isa_profile,
        "pooling": foundation_config.pooling,
        "dimensions": foundation_config.dimensions,
        "distance_metric": foundation_config.distance_metric,
        "normalized": foundation_config.normalized,
        "maximum_sequence_length": foundation_config.maximum_sequence_length,
        "input_field": foundation_config.input_field,
    }
    actual = {key: getattr(config, key) for key in expected}
    if (
        config.foundation_config_version != foundation_config.config_version
        or config.foundation_config_fingerprint != foundation_config.fingerprint
        or actual != expected
    ):
        raise FinalIndexIntegrityError(
            "Final embedding Config conflicts with the frozen selected-Qwen foundation."
        )


def validate_final_embedding_manifest(
    manifest: FinalEmbeddingCorpusManifest,
    *,
    config: FinalQwenEmbeddingConfig,
    corpus: FinalCorpusManifest,
) -> None:
    validate_final_corpus_manifest(corpus)
    if (
        manifest.corpus_id != corpus.corpus_id
        or manifest.corpus_version != corpus.corpus_version
        or manifest.corpus_fingerprint != corpus.fingerprint
        or manifest.embedding_config_version != config.config_version
        or manifest.embedding_config_fingerprint != config.fingerprint
        or manifest.foundation_config_fingerprint != config.foundation_config_fingerprint
        or manifest.runtime_fingerprint != config.runtime_fingerprint
        or manifest.long_input_policy != config.long_input_policy
        or manifest.silent_truncation_allowed != config.silent_truncation_allowed
    ):
        raise FinalIndexIntegrityError(
            "Final embedding Manifest conflicts with corpus or Config identity."
        )
    for document, artifact in zip(corpus.documents, manifest.artifacts, strict=True):
        expected_source_hash = (
            document.viewer_pdf.pdf_sha256
            if document.source.source_kind == "sec_inline_xbrl_html"
            else document.source.source_sha256
        )
        if (
            artifact.ordinal != document.ordinal
            or artifact.document_id != document.document_id
            or artifact.company_code != document.company_code
            or artifact.split != document.split
            or artifact.published_date != document.filing_date
            or artifact.chunk_source_hash != expected_source_hash
            or artifact.document_ir_hash != document.document_ir_sha256
            or artifact.chunk_set_hash != document.chunk_set_sha256
            or artifact.chunk_config_fingerprint != document.chunk_config_fingerprint
            or artifact.vector_count != document.child_count
        ):
            raise FinalIndexIntegrityError(
                f"Final vector artifact conflicts for {document.document_id}."
            )


def build_final_index_identity(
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
    return hashlib.sha256(_canonical_plain_json_bytes(payload)).hexdigest()


def expected_final_index_mapping_meta(
    *,
    corpus: FinalCorpusManifest,
    embedding_config: FinalQwenEmbeddingConfig,
    embedding_manifest: FinalEmbeddingCorpusManifest,
    index_config: IndexConfig,
    index_identity: str,
    complete_chunk_id_set_hash: str,
) -> dict[str, MappingScalar]:
    return {
        "alphalens_schema_version": "1.0",
        "corpus_id": corpus.corpus_id,
        "corpus_version": corpus.corpus_version,
        "corpus_fingerprint": corpus.fingerprint,
        "embedding_config_version": embedding_config.config_version,
        "embedding_config_fingerprint": embedding_config.fingerprint,
        "embedding_manifest_version": embedding_manifest.manifest_version,
        "embedding_manifest_fingerprint": embedding_manifest.fingerprint,
        "index_config_version": index_config.config_version,
        "index_config_fingerprint": index_config.fingerprint,
        "index_identity": index_identity,
        "complete_chunk_id_set_hash": complete_chunk_id_set_hash,
        "selected_candidate_id": embedding_config.candidate_id,
        "source_document_count": 123,
        "indexed_child_count": embedding_manifest.child_count,
        "production_approved": False,
        "retrieval_quality_claimable": False,
    }


def validate_final_index_report(
    report: FinalIndexReport,
    *,
    corpus: FinalCorpusManifest,
    embedding_config: FinalQwenEmbeddingConfig,
    embedding_manifest: FinalEmbeddingCorpusManifest,
    index_config: IndexConfig,
) -> None:
    validate_final_embedding_manifest(
        embedding_manifest,
        config=embedding_config,
        corpus=corpus,
    )
    expected_identity = build_final_index_identity(
        corpus_fingerprint=corpus.fingerprint,
        embedding_manifest_fingerprint=embedding_manifest.fingerprint,
        embedding_config_fingerprint=embedding_config.fingerprint,
        index_config_fingerprint=index_config.fingerprint,
        complete_chunk_id_set_hash=report.complete_chunk_id_set_hash,
    )
    if (
        index_config.config_version != "elasticsearch-final-corpus-v1"
        or index_config.alias_name != "alphalens_final_corpus_current"
        or report.corpus_fingerprint != corpus.fingerprint
        or report.embedding_config_fingerprint != embedding_config.fingerprint
        or report.embedding_manifest_fingerprint != embedding_manifest.fingerprint
        or report.index_config_fingerprint != index_config.fingerprint
        or report.index_identity != expected_identity
        or report.index_name != build_physical_index_name(index_config, expected_identity)
        or report.alias_name != index_config.alias_name
        or report.indexed_child_count != embedding_manifest.child_count
        or report.required_plugins != index_config.required_plugins
    ):
        raise FinalIndexIntegrityError(
            "Final index Report conflicts with corpus, embedding, or index identity."
        )


def _load_model[ModelT: BaseModel](
    path: Path,
    *,
    parser: Callable[[bytes], ModelT],
    label: str,
) -> ModelT:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise FinalIndexError(f"{label} {resolved} does not exist.")
    try:
        return parser(resolved.read_bytes())
    except OSError as error:
        raise FinalIndexError(f"{label} {resolved} cannot be read.") from error


def _parse_canonical_model[ModelT: BaseModel](
    payload: bytes,
    model_type: type[ModelT],
    serializer: Callable[[ModelT], bytes],
    *,
    label: str,
) -> ModelT:
    try:
        model = model_type.model_validate_json(payload)
    except ValidationError as error:
        raise FinalIndexIntegrityError(f"{label} does not satisfy schema 1.0.") from error
    if serializer(model) != payload:
        raise FinalIndexIntegrityError(f"{label} bytes are not canonical.")
    return model


def _canonical_json_bytes(model: BaseModel) -> bytes:
    return _canonical_plain_json_bytes(model.model_dump(mode="json"))


def _canonical_plain_json_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
