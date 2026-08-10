"""Local-only runtime identities for the M11 reranker experiment."""

import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from alphalens_eval import (
    RerankerCandidateConfig,
    RerankerSelectionConfig,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_worker.model_eval.models import (
    RuntimeFileIdentity,
    runtime_files_identity,
)

SHA256_PATTERN = r"^[0-9a-f]{64}$"
_SAFE_COMPONENT_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{1,180}$")


class RerankerRuntimeError(RuntimeError):
    """Raised when a local reranker runtime cannot be trusted."""


class RerankerRuntimeIntegrityError(RerankerRuntimeError):
    """Raised when runtime files conflict with their canonical identity."""


class RuntimeModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RerankerRuntimeManifest(RuntimeModel):
    schema_version: Literal["1.0"]
    runtime_version: Literal["reranker-selection-runtime-v1"]
    config_version: Literal["reranker-selection-onnx-int8-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    candidate_id: str
    candidate_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    model_id: str
    model_revision: str
    tokenizer_revision: str
    architecture: Literal[
        "sequence_classification",
        "causal_lm_yes_no",
    ]
    score_method: Literal[
        "single_logit_sigmoid",
        "yes_no_logit_softmax",
    ]
    backend: Literal["onnxruntime"]
    execution_provider: Literal["CPUExecutionProvider"]
    quantization: Literal["dynamic_qint8"]
    target_isa_profile: Literal["avx2"]
    dependency_versions_verified: Literal[True]
    model_snapshot_verified: Literal[True]
    tokenizer_snapshot_verified: Literal[True]
    avx2_verified: Literal[True]
    quantized_runtime_verified: Literal[True]
    selected_logit_graph_verified: bool
    dynamic_quantize_linear_node_count: int = Field(ge=1)
    matmul_integer_node_count: int = Field(ge=1)
    input_names: tuple[str, ...]
    output_name: str
    output_width: Literal[1, 2]
    files: tuple[RuntimeFileIdentity, ...] = Field(min_length=5)

    @model_validator(mode="after")
    def validate_manifest(self) -> "RerankerRuntimeManifest":
        paths = [item.relative_path for item in self.files]
        if paths != sorted(paths):
            raise ValueError("reranker runtime files must be sorted")
        if len(paths) != len(set(paths)):
            raise ValueError("reranker runtime file paths must be unique")
        required = {
            "config.json",
            "onnx/model.onnx",
            "onnx/model.onnx.data",
            "tokenizer.json",
            "tokenizer_config.json",
        }
        if not required.issubset(paths):
            raise ValueError("reranker runtime lacks required files")
        if self.architecture == "sequence_classification":
            if (
                self.input_names != ("attention_mask", "input_ids")
                or self.output_name != "logits"
                or self.output_width != 1
                or self.selected_logit_graph_verified
            ):
                raise ValueError("BGE runtime contract is inconsistent")
        elif (
            self.input_names
            != ("attention_mask", "input_ids", "position_ids")
            or self.output_name != "relevance_logits"
            or self.output_width != 2
            or not self.selected_logit_graph_verified
        ):
            raise ValueError("Qwen runtime contract is inconsistent")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_reranker_runtime_manifest_bytes(self)
        ).hexdigest()

    @property
    def files_fingerprint(self) -> str:
        payload = json.dumps(
            [
                item.model_dump(mode="json")
                for item in self.files
            ],
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        return hashlib.sha256(payload.encode()).hexdigest()


def build_reranker_runtime_directory(
    root: Path,
    *,
    config: RerankerSelectionConfig,
    candidate: RerankerCandidateConfig,
) -> Path:
    resolved_root = root.expanduser().resolve()
    candidate_path = (
        resolved_root
        / config.config_version
        / config.fingerprint
        / candidate.candidate_id
    )
    return _safe_descendant(resolved_root, candidate_path)


def canonical_reranker_runtime_manifest_bytes(
    manifest: RerankerRuntimeManifest,
) -> bytes:
    payload = json.dumps(
        manifest.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def parse_reranker_runtime_manifest_bytes(
    payload: bytes,
) -> RerankerRuntimeManifest:
    return _parse_canonical(
        payload,
        RerankerRuntimeManifest,
        canonical_reranker_runtime_manifest_bytes,
        "reranker runtime manifest",
    )


def load_reranker_runtime_manifest(
    runtime_directory: Path,
) -> RerankerRuntimeManifest:
    path = runtime_directory.expanduser().resolve() / "runtime-manifest.json"
    if not path.is_file():
        raise RerankerRuntimeIntegrityError(
            f"Reranker Runtime Manifest {path} does not exist."
        )
    return parse_reranker_runtime_manifest_bytes(path.read_bytes())


def verify_reranker_runtime_files(
    runtime_directory: Path,
    manifest: RerankerRuntimeManifest,
) -> None:
    actual = runtime_files_identity(runtime_directory)
    expected = tuple(
        item
        for item in manifest.files
        if item.relative_path != "runtime-manifest.json"
    )
    if actual != expected:
        raise RerankerRuntimeIntegrityError(
            "Reranker runtime files conflict with the Runtime Manifest."
        )


def validate_reranker_runtime_manifest_identity(
    manifest: RerankerRuntimeManifest,
    *,
    config: RerankerSelectionConfig,
    candidate: RerankerCandidateConfig,
) -> None:
    if (
        manifest.config_version != config.config_version
        or manifest.config_fingerprint != config.fingerprint
        or manifest.candidate_id != candidate.candidate_id
        or manifest.candidate_config_fingerprint
        != candidate.fingerprint
        or manifest.model_id != candidate.model_id
        or manifest.model_revision != candidate.model_revision
        or manifest.tokenizer_revision != candidate.tokenizer_revision
        or manifest.architecture != candidate.architecture
        or manifest.score_method != candidate.score_method
        or manifest.backend != config.runtime.backend
        or manifest.execution_provider
        != config.runtime.execution_provider
        or manifest.quantization != config.runtime.quantization
        or manifest.target_isa_profile
        != config.runtime.target_isa_profile
    ):
        raise RerankerRuntimeIntegrityError(
            "Reranker Runtime Manifest conflicts with the frozen M11 Config."
        )


def _parse_canonical[ModelT: BaseModel](
    payload: bytes,
    model_type: type[ModelT],
    serializer: Callable[[ModelT], bytes],
    label: str,
) -> ModelT:
    try:
        model = model_type.model_validate_json(payload)
    except ValidationError as error:
        raise RerankerRuntimeIntegrityError(
            f"{label.title()} does not satisfy schema 1.0."
        ) from error
    if serializer(model) != payload:
        raise RerankerRuntimeIntegrityError(
            f"{label.title()} bytes are valid JSON but are not canonical."
        )
    return model


def _safe_descendant(root: Path, candidate: Path) -> Path:
    resolved = candidate.resolve()
    try:
        parts = resolved.relative_to(root).parts
    except ValueError as error:
        raise RerankerRuntimeIntegrityError(
            "Reranker runtime path escapes its configured root."
        ) from error
    if any(_SAFE_COMPONENT_PATTERN.fullmatch(part) is None for part in parts):
        raise RerankerRuntimeIntegrityError(
            "Reranker runtime path contains an unsafe component."
        )
    return resolved
