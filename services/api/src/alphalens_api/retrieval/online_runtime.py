"""Lazy, fail-closed selected-Qwen query embedding for the M12 API path."""

import hashlib
import json
import math
from collections.abc import Callable, Mapping, Sequence
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path, PurePosixPath
from threading import Lock
from typing import Literal, Protocol, cast

import numpy as np
from alphalens_eval import (
    EmbeddingModelSelectionConfig,
    EmbeddingSelectionCandidateConfig,
    QwenFoundationEmbeddingConfig,
    load_embedding_selection_config,
    load_embedding_selection_report,
    load_foundation_embedding_config,
    validate_embedding_selection_report_config,
    validate_foundation_embedding_config,
)
from alphalens_eval.embedding_selection import SelectionDependencyVersions
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

SHA256_PATTERN = r"^[0-9a-f]{64}$"


class OnlineEmbeddingError(RuntimeError):
    """Base class for selected query-embedding failures."""


class OnlineEmbeddingUnavailableError(OnlineEmbeddingError):
    """Raised when the approved local Runtime cannot be loaded."""


class OnlineEmbeddingIntegrityError(OnlineEmbeddingError):
    """Raised when local Runtime identity or output violates the frozen contract."""


class RuntimeModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RuntimeFileIdentity(RuntimeModel):
    relative_path: str = Field(min_length=3, max_length=300)
    sha256: str = Field(pattern=SHA256_PATTERN)
    size_bytes: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_path(self) -> "RuntimeFileIdentity":
        path = PurePosixPath(self.relative_path)
        if (
            path.is_absolute()
            or not path.parts
            or any(part in {"", ".", ".."} for part in path.parts)
            or "\\" in self.relative_path
        ):
            raise ValueError("Runtime file path must be safe and relative")
        return self


class QueryRuntimeManifest(RuntimeModel):
    schema_version: Literal["1.0"]
    runtime_version: Literal["embedding-selection-runtime-v1"]
    config_version: str
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    candidate_id: Literal["qwen3-embedding-0.6b"]
    candidate_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    model_id: str
    model_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    tokenizer_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    source_format: Literal["sentence_transformers_export"]
    pooling: Literal["last_token"]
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
    def validate_manifest(self) -> "QueryRuntimeManifest":
        paths = tuple(item.relative_path for item in self.files)
        if paths != tuple(sorted(paths)) or len(paths) != len(set(paths)):
            raise ValueError("Runtime files must use unique canonical path order")
        if not {
            "onnx/model.onnx",
            "onnx/model.onnx.data",
        }.issubset(paths):
            raise ValueError("Runtime is missing the quantized ONNX graph")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_query_runtime_manifest_bytes(self)
        ).hexdigest()


class QueryEmbedding(RuntimeModel):
    vector: tuple[float, ...] = Field(min_length=1024, max_length=1024)
    token_count: int = Field(ge=1, le=1024)
    candidate_id: Literal["qwen3-embedding-0.6b"]
    runtime_fingerprint: str = Field(pattern=SHA256_PATTERN)
    model_loaded: Literal[True]

    @model_validator(mode="after")
    def validate_vector(self) -> "QueryEmbedding":
        if not all(math.isfinite(value) for value in self.vector):
            raise ValueError("Query embedding must contain finite values")
        norm = math.sqrt(math.fsum(value * value for value in self.vector))
        if not math.isclose(norm, 1, rel_tol=0, abs_tol=2e-5):
            raise ValueError("Query embedding must be L2 normalized")
        return self


class QueryEmbedder(Protocol):
    @property
    def model_loaded(self) -> bool: ...

    def embed(self, query: str) -> QueryEmbedding: ...


class _RuntimeNodeArgument(Protocol):
    name: str


class _InferenceSession(Protocol):
    def get_providers(self) -> list[str]: ...

    def get_inputs(self) -> Sequence[_RuntimeNodeArgument]: ...

    def get_outputs(self) -> Sequence[_RuntimeNodeArgument]: ...

    def run(
        self,
        output_names: Sequence[str],
        input_feed: Mapping[str, np.ndarray],
    ) -> Sequence[object]: ...


class _SessionOptions(Protocol):
    intra_op_num_threads: int
    inter_op_num_threads: int
    graph_optimization_level: object


class _GraphOptimizationLevel(Protocol):
    ORT_ENABLE_ALL: object


class _OnnxRuntimeModule(Protocol):
    SessionOptions: Callable[[], _SessionOptions]
    GraphOptimizationLevel: _GraphOptimizationLevel
    InferenceSession: Callable[..., _InferenceSession]


class _Tokenizer(Protocol):
    padding_side: str

    def __call__(
        self,
        texts: list[str],
        **kwargs: object,
    ) -> Mapping[str, object]: ...


class _AutoTokenizerFactory(Protocol):
    def from_pretrained(
        self,
        pretrained_model_name_or_path: str | Path,
        **kwargs: object,
    ) -> _Tokenizer: ...


class _LoadedQwenRuntime:
    def __init__(
        self,
        *,
        selection_config: EmbeddingModelSelectionConfig,
        candidate: EmbeddingSelectionCandidateConfig,
        foundation_config: QwenFoundationEmbeddingConfig,
        runtime_directory: Path,
        manifest: QueryRuntimeManifest,
    ) -> None:
        self._selection_config = selection_config
        self._candidate = candidate
        self._foundation_config = foundation_config
        self._runtime_directory = runtime_directory
        self._manifest = manifest
        self._ort = cast(_OnnxRuntimeModule, import_module("onnxruntime"))
        self._tokenizer = self._load_tokenizer()
        self._session = self._load_session()
        self._validate_session_contract()

    def embed(self, query: str) -> QueryEmbedding:
        formatted = self._foundation_config.format_query(query)
        token_count = self._token_count(formatted)
        if token_count > self._foundation_config.maximum_sequence_length:
            raise OnlineEmbeddingIntegrityError(
                f"Query has {token_count} tokens; the approved maximum is 1024."
            )
        encoded = self._tokenizer(
            [formatted],
            padding=True,
            truncation=False,
            return_tensors="np",
        )
        input_ids = np.asarray(encoded["input_ids"], dtype=np.int64)
        attention_mask = np.asarray(
            encoded["attention_mask"],
            dtype=np.int64,
        )
        position_ids = _build_position_ids(attention_mask)
        try:
            hidden = np.asarray(
                self._session.run(
                    ["last_hidden_state"],
                    {
                        "input_ids": input_ids,
                        "attention_mask": attention_mask,
                        "position_ids": position_ids,
                    },
                )[0],
                dtype=np.float32,
            )
        except Exception as error:
            raise OnlineEmbeddingUnavailableError(
                "The selected Qwen ONNX Runtime could not execute the query."
            ) from error
        vector = _last_token_pool(hidden, attention_mask)[0]
        norm = math.sqrt(
            math.fsum(float(value) * float(value) for value in vector)
        )
        if not math.isfinite(norm) or norm == 0:
            raise OnlineEmbeddingIntegrityError(
                "The selected Qwen Runtime returned an invalid vector."
            )
        normalized = np.asarray(vector / norm, dtype=np.float32)
        try:
            return QueryEmbedding(
                vector=tuple(float(value) for value in normalized),
                token_count=token_count,
                candidate_id="qwen3-embedding-0.6b",
                runtime_fingerprint=self._manifest.fingerprint,
                model_loaded=True,
            )
        except ValidationError as error:
            raise OnlineEmbeddingIntegrityError(
                "The selected Qwen Runtime violated the embedding contract."
            ) from error

    def _token_count(self, text: str) -> int:
        encoded = self._tokenizer(
            [text],
            add_special_tokens=True,
            truncation=False,
        )
        input_ids = cast(Sequence[Sequence[int]], encoded["input_ids"])
        return len(input_ids[0])

    def _load_tokenizer(self) -> _Tokenizer:
        try:
            auto_tokenizer = cast(
                _AutoTokenizerFactory,
                import_module("transformers").AutoTokenizer,
            )
            tokenizer = auto_tokenizer.from_pretrained(
                self._runtime_directory,
                local_files_only=True,
                fix_mistral_regex=(
                    self._candidate.tokenizer_fix_mistral_regex
                ),
            )
        except Exception as error:
            raise OnlineEmbeddingUnavailableError(
                "The selected Qwen tokenizer could not be loaded locally."
            ) from error
        tokenizer.padding_side = "right"
        return tokenizer

    def _load_session(self) -> _InferenceSession:
        options = self._ort.SessionOptions()
        options.intra_op_num_threads = (
            self._selection_config.runtime.intra_op_threads
        )
        options.inter_op_num_threads = (
            self._selection_config.runtime.inter_op_threads
        )
        options.graph_optimization_level = (
            self._ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        )
        try:
            return self._ort.InferenceSession(
                str(self._runtime_directory / "onnx" / "model.onnx"),
                sess_options=options,
                providers=["CPUExecutionProvider"],
            )
        except Exception as error:
            raise OnlineEmbeddingUnavailableError(
                "The selected Qwen ONNX graph could not be loaded."
            ) from error

    def _validate_session_contract(self) -> None:
        if self._session.get_providers() != ["CPUExecutionProvider"]:
            raise OnlineEmbeddingIntegrityError(
                "Qwen Runtime did not bind only the approved CPU provider."
            )
        if {item.name for item in self._session.get_inputs()} != {
            "input_ids",
            "attention_mask",
            "position_ids",
        }:
            raise OnlineEmbeddingIntegrityError(
                "Qwen Runtime input contract drifted."
            )
        if "last_hidden_state" not in {
            item.name for item in self._session.get_outputs()
        }:
            raise OnlineEmbeddingIntegrityError(
                "Qwen Runtime output contract drifted."
            )


class LazyQwenQueryEmbedder:
    """Load only the selected Qwen Runtime after a query passes routing."""

    def __init__(
        self,
        *,
        selection_config_path: Path,
        selection_report_path: Path,
        foundation_config_path: Path,
        runtime_root: Path,
    ) -> None:
        self._selection_config_path = selection_config_path
        self._selection_report_path = selection_report_path
        self._foundation_config_path = foundation_config_path
        self._runtime_root = runtime_root
        self._runtime: _LoadedQwenRuntime | None = None
        self._lock = Lock()

    @property
    def model_loaded(self) -> bool:
        return self._runtime is not None

    def embed(self, query: str) -> QueryEmbedding:
        runtime = self._runtime
        if runtime is None:
            with self._lock:
                runtime = self._runtime
                if runtime is None:
                    runtime = self._load()
                    self._runtime = runtime
        return runtime.embed(query)

    def _load(self) -> _LoadedQwenRuntime:
        try:
            selection_config = load_embedding_selection_config(
                self._selection_config_path
            )
            selection_report = load_embedding_selection_report(
                self._selection_report_path
            )
            validate_embedding_selection_report_config(
                selection_report,
                selection_config,
            )
            foundation_config = load_foundation_embedding_config(
                self._foundation_config_path
            )
            validate_foundation_embedding_config(
                foundation_config,
                selection_config=selection_config,
                selection_report=selection_report,
            )
        except Exception as error:
            raise OnlineEmbeddingIntegrityError(
                "Selected embedding Config or M8 decision could not be verified."
            ) from error
        if (
            selection_report.decision.selected_candidate_id
            != "qwen3-embedding-0.6b"
        ):
            raise OnlineEmbeddingIntegrityError(
                "M8 no longer selects the approved Qwen embedding candidate."
            )
        candidate = next(
            (
                item
                for item in selection_config.candidates
                if item.candidate_id == "qwen3-embedding-0.6b"
            ),
            None,
        )
        if candidate is None:
            raise OnlineEmbeddingIntegrityError(
                "The approved Qwen candidate is missing from M8 Config."
            )
        runtime_directory = (
            self._runtime_root.expanduser().resolve()
            / selection_config.config_version
            / selection_config.fingerprint
            / candidate.candidate_id
        )
        manifest_path = runtime_directory / "runtime-manifest.json"
        if not manifest_path.is_file():
            raise OnlineEmbeddingUnavailableError(
                "The selected Qwen Runtime is not available on this API host."
            )
        try:
            payload = manifest_path.read_bytes()
            manifest = QueryRuntimeManifest.model_validate_json(payload)
        except (OSError, ValidationError) as error:
            raise OnlineEmbeddingIntegrityError(
                "The selected Qwen Runtime Manifest is invalid."
            ) from error
        if canonical_query_runtime_manifest_bytes(manifest) != payload:
            raise OnlineEmbeddingIntegrityError(
                "The selected Qwen Runtime Manifest is not canonical."
            )
        _validate_runtime_identity(
            manifest,
            selection_config=selection_config,
            candidate=candidate,
            foundation_config=foundation_config,
        )
        _verify_runtime_environment(selection_config)
        _verify_runtime_files(runtime_directory, manifest)
        return _LoadedQwenRuntime(
            selection_config=selection_config,
            candidate=candidate,
            foundation_config=foundation_config,
            runtime_directory=runtime_directory,
            manifest=manifest,
        )


def canonical_query_runtime_manifest_bytes(
    manifest: QueryRuntimeManifest,
) -> bytes:
    payload = json.dumps(
        manifest.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def _validate_runtime_identity(
    manifest: QueryRuntimeManifest,
    *,
    selection_config: EmbeddingModelSelectionConfig,
    candidate: EmbeddingSelectionCandidateConfig,
    foundation_config: QwenFoundationEmbeddingConfig,
) -> None:
    file_by_path = {item.relative_path: item for item in manifest.files}
    model = file_by_path.get("onnx/model.onnx")
    data = file_by_path.get("onnx/model.onnx.data")
    if (
        manifest.config_version != selection_config.config_version
        or manifest.config_fingerprint != selection_config.fingerprint
        or manifest.candidate_id != candidate.candidate_id
        or manifest.candidate_config_fingerprint != candidate.fingerprint
        or manifest.model_id != candidate.model_id
        or manifest.model_revision != candidate.model_revision
        or manifest.tokenizer_revision != candidate.tokenizer_revision
        or manifest.dependencies != selection_config.dependencies
        or manifest.fingerprint != foundation_config.runtime_fingerprint
        or model is None
        or model.sha256 != foundation_config.onnx_model_sha256
        or data is None
        or data.sha256 != foundation_config.onnx_data_sha256
        or _runtime_tokenizer_files_sha256(manifest)
        != foundation_config.tokenizer_files_sha256
    ):
        raise OnlineEmbeddingIntegrityError(
            "The selected Qwen Runtime identity drifted from M8/M9."
        )


def _verify_runtime_environment(
    config: EmbeddingModelSelectionConfig,
) -> None:
    expected = config.dependencies.model_dump(mode="python")
    distributions = {
        "huggingface_hub": "huggingface-hub",
        "numpy": "numpy",
        "onnxruntime": "onnxruntime",
        "transformers": "transformers",
    }
    for field_name, distribution_name in distributions.items():
        try:
            installed = version(distribution_name)
        except PackageNotFoundError as error:
            raise OnlineEmbeddingUnavailableError(
                f"Required Runtime distribution {distribution_name} is missing."
            ) from error
        if installed != expected[field_name]:
            raise OnlineEmbeddingIntegrityError(
                f"Runtime distribution {distribution_name} is {installed}; "
                f"expected {expected[field_name]}."
            )
    try:
        cpu_module = import_module("numpy._core._multiarray_umath")
        cpu_features = cast(
            Mapping[str, object],
            getattr(cpu_module, "__cpu_features__", {}),
        )
    except Exception as error:
        raise OnlineEmbeddingUnavailableError(
            "CPU feature inspection failed."
        ) from error
    if cpu_features.get("AVX2") is not True:
        raise OnlineEmbeddingUnavailableError(
            "The selected Qwen Runtime requires an AVX2-capable CPU."
        )


def _verify_runtime_files(
    root: Path,
    manifest: QueryRuntimeManifest,
) -> None:
    actual_paths = sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.name != "runtime-manifest.json"
    )
    actual: list[RuntimeFileIdentity] = []
    for path in actual_paths:
        actual.append(
            RuntimeFileIdentity(
                relative_path=path.relative_to(root).as_posix(),
                sha256=_sha256_file(path),
                size_bytes=path.stat().st_size,
            )
        )
    if tuple(actual) != manifest.files:
        raise OnlineEmbeddingIntegrityError(
            "Selected Qwen Runtime files conflict with the Manifest."
        )


def _runtime_tokenizer_files_sha256(
    manifest: QueryRuntimeManifest,
) -> str:
    payload = [
        {
            "relative_path": item.relative_path,
            "sha256": item.sha256,
            "size_bytes": item.size_bytes,
        }
        for item in manifest.files
        if not item.relative_path.startswith("onnx/")
    ]
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _build_position_ids(attention_mask: np.ndarray) -> np.ndarray:
    if attention_mask.ndim != 2:
        raise OnlineEmbeddingIntegrityError(
            "Qwen attention mask has an invalid rank."
        )
    mask = np.asarray(attention_mask, dtype=np.int64)
    positions = np.cumsum(mask, axis=1, dtype=np.int64) - 1
    return np.where(mask == 0, 0, positions).astype(np.int64)


def _last_token_pool(
    hidden: np.ndarray,
    attention_mask: np.ndarray,
) -> np.ndarray:
    if hidden.ndim != 3 or attention_mask.ndim != 2:
        raise OnlineEmbeddingIntegrityError(
            "Qwen last-token pooling received invalid array ranks."
        )
    if hidden.shape[:2] != attention_mask.shape:
        raise OnlineEmbeddingIntegrityError(
            "Qwen hidden state and attention mask shapes conflict."
        )
    mask = np.asarray(attention_mask, dtype=np.int64)
    positions = np.broadcast_to(
        np.arange(mask.shape[1], dtype=np.int64),
        mask.shape,
    )
    sequence_lengths = np.where(mask == 1, positions, -1).max(axis=1)
    if np.any(sequence_lengths < 0):
        raise OnlineEmbeddingIntegrityError(
            "Qwen pooling cannot process an empty sequence."
        )
    return hidden[np.arange(hidden.shape[0]), sequence_lengths]
