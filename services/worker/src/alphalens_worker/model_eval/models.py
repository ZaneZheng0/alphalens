"""Local-only model runtime and vector-cache identities for M8."""

import hashlib
import json
import math
import re
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Literal

from alphalens_eval.embedding_selection import (
    MODEL_REVISION_PATTERN,
    EmbeddingModelSelectionConfig,
    EmbeddingSelectionCandidateConfig,
    SelectionDependencyVersions,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

SHA256_PATTERN = r"^[0-9a-f]{64}$"
_SAFE_COMPONENT_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{1,180}$")
_DOCUMENT_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{2,127}$")
_SHA256_PATTERN = re.compile(SHA256_PATTERN)


class ModelRuntimeError(RuntimeError):
    """Raised when a local model runtime cannot be created or trusted."""


class ModelRuntimeIntegrityError(ModelRuntimeError):
    """Raised when runtime files conflict with their canonical manifest."""


class RuntimeModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RuntimeFileIdentity(RuntimeModel):
    relative_path: str = Field(min_length=3, max_length=300)
    sha256: str = Field(pattern=SHA256_PATTERN)
    size_bytes: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_relative_path(self) -> "RuntimeFileIdentity":
        path = PurePosixPath(self.relative_path)
        if (
            path.is_absolute()
            or not path.parts
            or any(part in {"", ".", ".."} for part in path.parts)
            or "\\" in self.relative_path
        ):
            raise ValueError("runtime file path must be safe and relative")
        return self


class CandidateRuntimeManifest(RuntimeModel):
    schema_version: Literal["1.0"]
    runtime_version: Literal["embedding-selection-runtime-v1"]
    config_version: str
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    candidate_id: str
    candidate_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    model_id: str
    model_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    tokenizer_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    source_format: Literal[
        "official_onnx",
        "sentence_transformers_export",
    ]
    pooling: Literal["sentence_embedding", "last_token"]
    backend: Literal["onnxruntime"]
    execution_provider: Literal["CPUExecutionProvider"]
    quantization: Literal["dynamic_qint8"]
    target_isa_profile: Literal["avx2"]
    dependencies: SelectionDependencyVersions
    files: tuple[RuntimeFileIdentity, ...] = Field(min_length=4)
    model_snapshot_verified: Literal[True]
    tokenizer_snapshot_verified: Literal[True]
    dependency_versions_verified: Literal[True]
    avx2_verified: Literal[True]
    quantized_runtime_verified: Literal[True]
    dynamic_quantize_linear_node_count: int = Field(ge=1)
    matmul_integer_node_count: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_manifest(self) -> "CandidateRuntimeManifest":
        relative_paths = [item.relative_path for item in self.files]
        if relative_paths != sorted(relative_paths):
            raise ValueError("runtime files must use canonical path order")
        if len(relative_paths) != len(set(relative_paths)):
            raise ValueError("runtime file paths must be unique")
        required = {"onnx/model.onnx", "onnx/model.onnx.data"}
        if not required.issubset(relative_paths):
            raise ValueError("runtime is missing quantized ONNX graph files")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_candidate_runtime_manifest_bytes(self)).hexdigest()


class DocumentVectorCacheManifest(RuntimeModel):
    schema_version: Literal["1.0"]
    cache_version: Literal["embedding-selection-vector-cache-v1"]
    candidate_id: str
    candidate_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    runtime_fingerprint: str = Field(pattern=SHA256_PATTERN)
    document_id: str
    chunk_set_hash: str = Field(pattern=SHA256_PATTERN)
    chunk_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    vector_file_name: Literal["vectors.npy"]
    vector_file_sha256: str = Field(pattern=SHA256_PATTERN)
    vector_file_size_bytes: int = Field(ge=1)
    chunk_ids_sha256: str = Field(pattern=SHA256_PATTERN)
    vector_count: int = Field(ge=1)
    dimensions: Literal[1024]
    maximum_token_count: int = Field(ge=1, le=1024)
    truncated_input_count: Literal[0]
    normalized_vectors: Literal[True]
    embedding_seconds: float = Field(ge=0)

    @model_validator(mode="after")
    def validate_cache_manifest(self) -> "DocumentVectorCacheManifest":
        if not math.isfinite(self.embedding_seconds):
            raise ValueError("embedding_seconds must be finite")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_document_vector_cache_manifest_bytes(self)).hexdigest()


def build_candidate_runtime_directory(
    root: Path,
    *,
    config: EmbeddingModelSelectionConfig,
    candidate: EmbeddingSelectionCandidateConfig,
) -> Path:
    resolved_root = root.expanduser().resolve()
    return _safe_descendant(
        resolved_root,
        resolved_root / config.config_version / config.fingerprint / candidate.candidate_id,
    )


def build_document_vector_cache_directory(
    root: Path,
    *,
    candidate_config_fingerprint: str,
    runtime_fingerprint: str,
    document_id: str,
    chunk_set_hash: str,
) -> Path:
    if _SHA256_PATTERN.fullmatch(candidate_config_fingerprint) is None:
        raise ModelRuntimeIntegrityError("Candidate config fingerprint is not a SHA-256 digest.")
    if _SHA256_PATTERN.fullmatch(runtime_fingerprint) is None:
        raise ModelRuntimeIntegrityError("Runtime fingerprint is not a SHA-256 digest.")
    if _SHA256_PATTERN.fullmatch(chunk_set_hash) is None:
        raise ModelRuntimeIntegrityError("ChunkSet hash is not a SHA-256 digest.")
    if _DOCUMENT_ID_PATTERN.fullmatch(document_id) is None:
        raise ModelRuntimeIntegrityError("Document ID is unsafe.")
    resolved_root = root.expanduser().resolve()
    return _safe_descendant(
        resolved_root,
        resolved_root
        / candidate_config_fingerprint
        / runtime_fingerprint
        / document_id
        / chunk_set_hash,
    )


def canonical_candidate_runtime_manifest_bytes(
    manifest: CandidateRuntimeManifest,
) -> bytes:
    return _canonical_json_bytes(manifest)


def parse_candidate_runtime_manifest_bytes(
    payload: bytes,
) -> CandidateRuntimeManifest:
    return _parse_canonical(
        payload,
        CandidateRuntimeManifest,
        canonical_candidate_runtime_manifest_bytes,
        "candidate runtime manifest",
    )


def canonical_document_vector_cache_manifest_bytes(
    manifest: DocumentVectorCacheManifest,
) -> bytes:
    return _canonical_json_bytes(manifest)


def parse_document_vector_cache_manifest_bytes(
    payload: bytes,
) -> DocumentVectorCacheManifest:
    return _parse_canonical(
        payload,
        DocumentVectorCacheManifest,
        canonical_document_vector_cache_manifest_bytes,
        "document vector cache manifest",
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def runtime_files_identity(root: Path) -> tuple[RuntimeFileIdentity, ...]:
    resolved_root = root.expanduser().resolve()
    files = sorted(
        path
        for path in resolved_root.rglob("*")
        if path.is_file() and path.name != "runtime-manifest.json"
    )
    return tuple(
        RuntimeFileIdentity(
            relative_path=path.relative_to(resolved_root).as_posix(),
            sha256=sha256_file(path),
            size_bytes=path.stat().st_size,
        )
        for path in files
    )


def verify_runtime_files(
    root: Path,
    manifest: CandidateRuntimeManifest,
) -> None:
    actual = runtime_files_identity(root)
    if actual != manifest.files:
        raise ModelRuntimeIntegrityError(
            "Model runtime files conflict with the canonical Runtime Manifest."
        )


def validate_candidate_runtime_manifest_identity(
    manifest: CandidateRuntimeManifest,
    *,
    config: EmbeddingModelSelectionConfig,
    candidate: EmbeddingSelectionCandidateConfig,
) -> None:
    """Reject a runtime manifest that is not owned by the frozen candidate."""

    if (
        manifest.config_version != config.config_version
        or manifest.config_fingerprint != config.fingerprint
        or manifest.candidate_id != candidate.candidate_id
        or manifest.candidate_config_fingerprint != candidate.fingerprint
        or manifest.model_id != candidate.model_id
        or manifest.model_revision != candidate.model_revision
        or manifest.tokenizer_revision != candidate.tokenizer_revision
        or manifest.source_format != candidate.source_format
        or manifest.pooling != candidate.pooling
        or manifest.backend != config.runtime.backend
        or manifest.execution_provider != config.runtime.execution_provider
        or manifest.quantization != config.runtime.quantization
        or manifest.target_isa_profile != config.runtime.target_isa_profile
        or manifest.dependencies != config.dependencies
    ):
        raise ModelRuntimeIntegrityError("Runtime Manifest conflicts with the frozen M8 config.")


def validate_document_vector_cache_manifest_identity(
    manifest: DocumentVectorCacheManifest,
    *,
    candidate: EmbeddingSelectionCandidateConfig,
    runtime_fingerprint: str,
    document_id: str,
    chunk_set_hash: str,
    chunk_config_fingerprint: str,
    chunk_ids: tuple[str, ...],
) -> None:
    """Reject a vector cache that is not owned by the exact input identities."""

    if (
        manifest.candidate_id != candidate.candidate_id
        or manifest.candidate_config_fingerprint != candidate.fingerprint
        or manifest.runtime_fingerprint != runtime_fingerprint
        or manifest.document_id != document_id
        or manifest.chunk_set_hash != chunk_set_hash
        or manifest.chunk_config_fingerprint != chunk_config_fingerprint
        or manifest.chunk_ids_sha256 != chunk_ids_sha256(chunk_ids)
        or manifest.vector_count != len(chunk_ids)
        or manifest.dimensions != candidate.dimensions
    ):
        raise ModelRuntimeIntegrityError("Vector Cache Manifest conflicts with its frozen inputs.")


def runtime_tokenizer_files_sha256(
    manifest: CandidateRuntimeManifest,
) -> str:
    """Hash all non-ONNX files that define local tokenizer/config behavior."""

    payload = [
        {
            "relative_path": item.relative_path,
            "sha256": item.sha256,
            "size_bytes": item.size_bytes,
        }
        for item in manifest.files
        if not item.relative_path.startswith("onnx/")
    ]
    if not payload:
        raise ModelRuntimeIntegrityError(
            "Runtime Manifest does not contain tokenizer/config files."
        )
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def chunk_ids_sha256(chunk_ids: tuple[str, ...]) -> str:
    payload = json.dumps(
        chunk_ids,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _canonical_json_bytes(model: BaseModel) -> bytes:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def _parse_canonical[ModelT: BaseModel](
    payload: bytes,
    model_type: type[ModelT],
    serializer: Callable[[ModelT], bytes],
    label: str,
) -> ModelT:
    try:
        model = model_type.model_validate_json(payload)
    except ValidationError as error:
        raise ModelRuntimeIntegrityError(f"{label.title()} does not satisfy schema 1.0.") from error
    expected = serializer(model)
    if expected != payload:
        raise ModelRuntimeIntegrityError(
            f"{label.title()} bytes are valid JSON but are not canonical."
        )
    return model


def _safe_descendant(root: Path, candidate: Path) -> Path:
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ModelRuntimeIntegrityError(
            "Model runtime path escapes its configured root."
        ) from error
    if any(
        _SAFE_COMPONENT_PATTERN.fullmatch(part) is None for part in resolved.relative_to(root).parts
    ):
        raise ModelRuntimeIntegrityError("Model runtime path contains an unsafe component.")
    return resolved
