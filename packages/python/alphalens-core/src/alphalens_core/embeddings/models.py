"""Versioned embedding configuration and canonical EmbeddingSet contracts."""

import hashlib
import json
import math
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_core.chunks import CHILD_CHUNK_ID_PATTERN, PARENT_CHUNK_ID_PATTERN
from alphalens_core.documents.models import DOCUMENT_ID_PATTERN, SHA256_PATTERN

EMBEDDING_CONFIG_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{1,79}$"


class EmbeddingConfigError(ValueError):
    """Raised when committed embedding configuration cannot be trusted."""


class EmbeddingSetIntegrityError(ValueError):
    """Raised when serialized EmbeddingSet violates its canonical contract."""


class EmbeddingModel(BaseModel):
    """Base model for immutable embedding-domain values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class EmbeddingCandidate(EmbeddingModel):
    """One production candidate that still requires measured approval."""

    candidate_id: str = Field(pattern=EMBEDDING_CONFIG_ID_PATTERN)
    model_id: str = Field(min_length=3, max_length=200)
    dimensions: int = Field(ge=1, le=65_536)
    distance_metric: Literal["cosine"]
    model_revision_pinned: Literal[False]
    tokenizer_revision_pinned: Literal[False]
    instruction_profile: str = Field(min_length=1, max_length=120)
    production_approved: Literal[False]


class EmbeddingCandidateRegistry(EmbeddingModel):
    """Gated production candidates whose winner requires domain evaluation."""

    schema_version: Literal["1.0"]
    registry_version: str = Field(pattern=EMBEDDING_CONFIG_ID_PATTERN)
    selection_status: Literal["PENDING_HARD_NEGATIVE_EVAL"]
    selected_candidate_id: None = None
    gold_dataset_available: Literal[True]
    gold_dataset_status: Literal["FOUNDATION_DEVELOPMENT_ONLY"]
    gold_dataset_id: str = Field(pattern=EMBEDDING_CONFIG_ID_PATTERN)
    gold_dataset_version: str = Field(pattern=EMBEDDING_CONFIG_ID_PATTERN)
    gold_dataset_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection_eligible: Literal[False]
    production_candidate_evaluation_completed: Literal[False]
    candidates: tuple[EmbeddingCandidate, ...] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_candidates(self) -> "EmbeddingCandidateRegistry":
        candidate_ids = [candidate.candidate_id for candidate in self.candidates]
        model_ids = [candidate.model_id for candidate in self.candidates]
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ValueError("embedding candidate IDs must be unique")
        if len(model_ids) != len(set(model_ids)):
            raise ValueError("embedding candidate model IDs must be unique")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_embedding_candidate_registry_bytes(self)).hexdigest()


class DeterministicFixtureAlgorithm(EmbeddingModel):
    """Exact dependency-free algorithm used only for infrastructure validation."""

    name: Literal["sha256-counter"]
    version: Literal["1.0"]
    seed_domain: str = Field(min_length=1, max_length=120)
    component_bits: Literal[16]
    output_precision_decimals: int = Field(ge=6, le=12)


class EmbeddingConfig(EmbeddingModel):
    """Complete versioned configuration for one embedding adapter."""

    schema_version: Literal["1.0"]
    config_version: str = Field(pattern=EMBEDDING_CONFIG_ID_PATTERN)
    provider: Literal["deterministic_fixture"]
    model_id: Literal["alphalens/deterministic-fixture-embedding"]
    model_revision: Literal["sha256-counter-v1"]
    dimensions: Literal[1024]
    distance_metric: Literal["cosine"]
    normalized: Literal[True]
    input_field: Literal["contextualized_content"]
    algorithm: DeterministicFixtureAlgorithm
    production_model: Literal[False]
    semantic_quality_evaluated: Literal[False]

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_embedding_config_bytes(self)).hexdigest()


class EmbeddingRecord(EmbeddingModel):
    """One stable Child-to-vector projection."""

    ordinal: int = Field(ge=0)
    chunk_id: str = Field(pattern=CHILD_CHUNK_ID_PATTERN)
    parent_chunk_id: str = Field(pattern=PARENT_CHUNK_ID_PATTERN)
    content_hash: str = Field(pattern=SHA256_PATTERN)
    contextualized_content_hash: str = Field(pattern=SHA256_PATTERN)
    vector: tuple[float, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_vector_values(self) -> "EmbeddingRecord":
        if any(not math.isfinite(component) for component in self.vector):
            raise ValueError("embedding vector components must be finite")
        if any(abs(component) > 1 for component in self.vector):
            raise ValueError("normalized embedding vector components must be within [-1, 1]")
        return self


class EmbeddingSetMetrics(EmbeddingModel):
    """Deterministic vector-shape observations, not quality metrics."""

    child_count: int = Field(ge=1)
    vector_count: int = Field(ge=1)
    dimensions: int = Field(ge=1)
    zero_vector_count: int = Field(ge=0)
    duplicate_vector_count: int = Field(ge=0)
    minimum_l2_norm: float = Field(ge=0)
    maximum_l2_norm: float = Field(ge=0)
    normalized_vectors: Literal[True]
    semantic_quality_evaluated: Literal[False]

    @model_validator(mode="after")
    def validate_counts(self) -> "EmbeddingSetMetrics":
        if self.vector_count != self.child_count:
            raise ValueError("embedding vector count must match Child count")
        if self.zero_vector_count > self.vector_count:
            raise ValueError("zero-vector count cannot exceed vector count")
        if self.duplicate_vector_count > self.vector_count:
            raise ValueError("duplicate-vector count cannot exceed vector count")
        return self


class EmbeddingSet(EmbeddingModel):
    """Canonical vectors generated from one exact canonical ChunkSet."""

    schema_version: Literal["1.0"]
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    source_hash: str = Field(pattern=SHA256_PATTERN)
    document_ir_hash: str = Field(pattern=SHA256_PATTERN)
    chunk_set_hash: str = Field(pattern=SHA256_PATTERN)
    chunk_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    embedding_config_version: str = Field(pattern=EMBEDDING_CONFIG_ID_PATTERN)
    embedding_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    provider: Literal["deterministic_fixture"]
    model_id: Literal["alphalens/deterministic-fixture-embedding"]
    model_revision: Literal["sha256-counter-v1"]
    dimensions: Literal[1024]
    distance_metric: Literal["cosine"]
    normalized: Literal[True]
    input_field: Literal["contextualized_content"]
    production_model: Literal[False]
    semantic_quality_evaluated: Literal[False]
    retrieval_performed: Literal[False]
    embeddings: tuple[EmbeddingRecord, ...] = Field(min_length=1)
    metrics: EmbeddingSetMetrics

    @model_validator(mode="after")
    def validate_embedding_set(self) -> "EmbeddingSet":
        if [record.ordinal for record in self.embeddings] != list(range(len(self.embeddings))):
            raise ValueError("embedding ordinals must be contiguous and zero-based")

        chunk_ids = [record.chunk_id for record in self.embeddings]
        if len(chunk_ids) != len(set(chunk_ids)):
            raise ValueError("EmbeddingSet Chunk IDs must be unique")

        norms: list[float] = []
        vector_hashes: list[str] = []
        zero_vectors = 0
        for record in self.embeddings:
            if len(record.vector) != self.dimensions:
                raise ValueError("embedding vector dimensions do not match configuration")
            squared_norm = math.fsum(component * component for component in record.vector)
            norm = math.sqrt(squared_norm)
            norms.append(norm)
            if norm == 0:
                zero_vectors += 1
            if not math.isclose(norm, 1.0, rel_tol=0, abs_tol=2e-6):
                raise ValueError("normalized embedding vector must have L2 norm 1")
            vector_hashes.append(_vector_sha256(record.vector))

        duplicate_count = len(vector_hashes) - len(set(vector_hashes))
        if self.metrics.child_count != len(self.embeddings):
            raise ValueError("metrics.child_count does not match embeddings")
        if self.metrics.vector_count != len(self.embeddings):
            raise ValueError("metrics.vector_count does not match embeddings")
        if self.metrics.dimensions != self.dimensions:
            raise ValueError("metrics.dimensions does not match EmbeddingSet")
        if self.metrics.zero_vector_count != zero_vectors:
            raise ValueError("metrics.zero_vector_count does not match vectors")
        if self.metrics.duplicate_vector_count != duplicate_count:
            raise ValueError("metrics.duplicate_vector_count does not match vectors")
        if not math.isclose(
            self.metrics.minimum_l2_norm,
            min(norms),
            rel_tol=0,
            abs_tol=1e-8,
        ):
            raise ValueError("metrics.minimum_l2_norm does not match vectors")
        if not math.isclose(
            self.metrics.maximum_l2_norm,
            max(norms),
            rel_tol=0,
            abs_tol=1e-8,
        ):
            raise ValueError("metrics.maximum_l2_norm does not match vectors")
        return self


def load_embedding_candidate_registry(path: Path) -> EmbeddingCandidateRegistry:
    """Load the committed production-candidate gate."""

    return _load_json_model(
        path,
        EmbeddingCandidateRegistry,
        "embedding candidate registry",
    )


def load_embedding_config(path: Path) -> EmbeddingConfig:
    """Load one strict committed EmbeddingConfig."""

    return _load_json_model(path, EmbeddingConfig, "embedding config")


def canonical_embedding_candidate_registry_bytes(
    registry: EmbeddingCandidateRegistry,
) -> bytes:
    """Serialize the complete candidate registry for fingerprinting."""

    return _canonical_json_bytes(registry)


def canonical_embedding_config_bytes(config: EmbeddingConfig) -> bytes:
    """Serialize the complete EmbeddingConfig for fingerprinting."""

    return _canonical_json_bytes(config)


def canonical_embedding_set_bytes(embedding_set: EmbeddingSet) -> bytes:
    """Serialize one EmbeddingSet into stable UTF-8 bytes."""

    return _canonical_json_bytes(embedding_set)


def parse_embedding_set_bytes(payload: bytes) -> EmbeddingSet:
    """Validate UTF-8, schema, and canonical serialization."""

    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise EmbeddingSetIntegrityError("EmbeddingSet is not valid UTF-8.") from error
    try:
        embedding_set = EmbeddingSet.model_validate_json(decoded)
    except ValidationError as error:
        raise EmbeddingSetIntegrityError(
            "EmbeddingSet does not satisfy schema 1.0."
        ) from error
    if canonical_embedding_set_bytes(embedding_set) != payload:
        raise EmbeddingSetIntegrityError(
            "EmbeddingSet bytes are valid JSON but are not canonical."
        )
    return embedding_set


def embedding_set_sha256(payload: bytes) -> str:
    """Return the byte-level identity of canonical EmbeddingSet JSON."""

    return hashlib.sha256(payload).hexdigest()


def _load_json_model[ModelT: BaseModel](
    path: Path,
    model_type: type[ModelT],
    label: str,
) -> ModelT:
    resolved_path = path.expanduser().resolve()
    if not resolved_path.is_file():
        raise EmbeddingConfigError(f"{label.title()} {resolved_path} does not exist.")
    try:
        payload = json.loads(resolved_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise EmbeddingConfigError(
            f"{label.title()} {resolved_path} is not valid UTF-8 JSON."
        ) from error
    try:
        return model_type.model_validate(payload)
    except ValidationError as error:
        raise EmbeddingConfigError(
            f"{label.title()} {resolved_path} does not satisfy schema 1.0."
        ) from error


def _canonical_json_bytes(model: BaseModel) -> bytes:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def _vector_sha256(vector: tuple[float, ...]) -> str:
    payload = json.dumps(vector, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()
