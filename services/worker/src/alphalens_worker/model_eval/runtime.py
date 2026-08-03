"""Direct ONNX Runtime adapters for the two pinned M8 candidates."""

import os
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Literal, Protocol, cast

import numpy as np
from alphalens_eval.embedding_selection import (
    EmbeddingModelSelectionConfig,
    EmbeddingSelectionCandidateConfig,
)

from alphalens_worker.model_eval.models import (
    CandidateRuntimeManifest,
    ModelRuntimeError,
    ModelRuntimeIntegrityError,
    build_candidate_runtime_directory,
    canonical_candidate_runtime_manifest_bytes,
    parse_candidate_runtime_manifest_bytes,
    runtime_files_identity,
    validate_candidate_runtime_manifest_identity,
    verify_runtime_files,
)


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


class _SnapshotDownload(Protocol):
    def __call__(
        self,
        repo_id: str,
        *,
        revision: str,
        allow_patterns: Sequence[str],
        local_dir: str | Path,
    ) -> str: ...


class _SentenceTransformerModel(Protocol):
    max_seq_length: int

    def save(
        self,
        path: str,
        *,
        create_model_card: bool,
    ) -> None: ...


class _SentenceTransformerFactory(Protocol):
    def __call__(
        self,
        model_name_or_path: str,
        *,
        revision: str,
        backend: str,
        device: str,
        trust_remote_code: bool,
        model_kwargs: Mapping[str, object],
    ) -> _SentenceTransformerModel: ...


class _QuantType(Protocol):
    QInt8: object


class _QuantizeDynamic(Protocol):
    def __call__(
        self,
        model_input: str | Path,
        model_output: str | Path,
        *,
        per_channel: bool,
        reduce_range: bool,
        weight_type: object,
        use_external_data_format: bool,
        extra_options: Mapping[str, object],
    ) -> None: ...


class _OnnxNode(Protocol):
    op_type: str


class _OnnxGraph(Protocol):
    node: Sequence[_OnnxNode]


class _OnnxModel(Protocol):
    graph: _OnnxGraph


class _OnnxModule(Protocol):
    def load(
        self,
        path: str,
        *,
        load_external_data: bool,
    ) -> _OnnxModel: ...


ort = cast(_OnnxRuntimeModule, import_module("onnxruntime"))

_TOKENIZER_FILE_NAMES = (
    "added_tokens.json",
    "config.json",
    "config_sentence_transformers.json",
    "merges.txt",
    "modules.json",
    "sentence_bert_config.json",
    "sentencepiece.bpe.model",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.json",
)


class OptionalModelExportDependencyError(ModelRuntimeError):
    """Raised when the explicit model-export extra is unavailable."""


class ModelInputTooLongError(ModelRuntimeError):
    """Raised instead of silently truncating an Eval input."""


_CORE_RUNTIME_DISTRIBUTIONS = {
    "huggingface_hub": "huggingface-hub",
    "numpy": "numpy",
    "onnxruntime": "onnxruntime",
    "transformers": "transformers",
}
_MODEL_EXPORT_DISTRIBUTIONS = {
    "onnx": "onnx",
    "optimum": "optimum",
    "optimum_onnx": "optimum-onnx",
    "sentence_transformers": "sentence-transformers",
    "torch": "torch",
}


def verify_runtime_environment(
    config: EmbeddingModelSelectionConfig,
    *,
    include_model_export: bool,
) -> None:
    """Verify exact installed versions and the frozen AVX2 CPU target."""

    expected = config.dependencies.model_dump(mode="python")
    distributions = dict(_CORE_RUNTIME_DISTRIBUTIONS)
    if include_model_export:
        distributions.update(_MODEL_EXPORT_DISTRIBUTIONS)
    for field_name, distribution_name in distributions.items():
        try:
            installed = version(distribution_name)
        except PackageNotFoundError as error:
            exception_type = (
                OptionalModelExportDependencyError
                if field_name in _MODEL_EXPORT_DISTRIBUTIONS
                else ModelRuntimeIntegrityError
            )
            raise exception_type(
                f"Required distribution {distribution_name} is not installed."
            ) from error
        if installed != expected[field_name]:
            raise ModelRuntimeIntegrityError(
                f"Distribution {distribution_name} is {installed}; "
                f"the frozen M8 version is {expected[field_name]}."
            )

    cpu_module = import_module("numpy._core._multiarray_umath")
    cpu_features = cast(
        Mapping[str, object],
        getattr(cpu_module, "__cpu_features__", {}),
    )
    if cpu_features.get("AVX2") is not True:
        raise ModelRuntimeIntegrityError(
            "The frozen M8 runtime requires an AVX2-capable CPU."
        )


@dataclass(frozen=True)
class PreparedRuntimeResult:
    """Small immutable preparation result without exposing local model paths."""

    status: Literal["STORED", "ALREADY_PRESENT"]
    manifest: CandidateRuntimeManifest
    runtime_directory: Path
    preparation_seconds: float


class CandidateRuntimePreparer:
    """Download/export/quantize one approved candidate into ignored storage."""

    def __init__(
        self,
        *,
        config: EmbeddingModelSelectionConfig,
        runtime_root: Path,
    ) -> None:
        self._config = config
        self._runtime_root = runtime_root

    def prepare(
        self,
        candidate: EmbeddingSelectionCandidateConfig,
    ) -> PreparedRuntimeResult:
        verify_runtime_environment(
            self._config,
            include_model_export=True,
        )
        destination = build_candidate_runtime_directory(
            self._runtime_root,
            config=self._config,
            candidate=candidate,
        )
        manifest_path = destination / "runtime-manifest.json"
        if manifest_path.is_file():
            manifest = parse_candidate_runtime_manifest_bytes(manifest_path.read_bytes())
            validate_candidate_runtime_manifest_identity(
                manifest,
                config=self._config,
                candidate=candidate,
            )
            verify_runtime_files(destination, manifest)
            graph_counts = self._verify_quantized_model(
                destination / "onnx" / "model.onnx"
            )
            if graph_counts != (
                manifest.dynamic_quantize_linear_node_count,
                manifest.matmul_integer_node_count,
            ):
                raise ModelRuntimeIntegrityError(
                    "Quantized ONNX node counts conflict with the "
                    "Runtime Manifest."
                )
            return PreparedRuntimeResult(
                status="ALREADY_PRESENT",
                manifest=manifest,
                runtime_directory=destination,
                preparation_seconds=0,
            )
        if destination.exists():
            raise ModelRuntimeIntegrityError(
                f"Partial model runtime already exists at {destination}."
            )

        started = perf_counter()
        destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(
            prefix=f".{candidate.candidate_id}.",
            dir=destination.parent,
        ) as temporary_directory:
            staging = Path(temporary_directory)
            prepared = staging / "prepared"
            prepared.mkdir()
            if candidate.source_format == "official_onnx":
                source_root = self._download_official_onnx(
                    staging,
                    candidate,
                )
            else:
                source_root = self._export_sentence_transformer(
                    staging,
                    candidate,
                )
            self._copy_tokenizer_files(source_root, prepared)
            graph_counts = self._quantize_model(
                source_root=source_root,
                prepared_root=prepared,
                candidate=candidate,
            )
            manifest = CandidateRuntimeManifest(
                schema_version="1.0",
                runtime_version="embedding-selection-runtime-v1",
                config_version=self._config.config_version,
                config_fingerprint=self._config.fingerprint,
                candidate_id=candidate.candidate_id,
                candidate_config_fingerprint=candidate.fingerprint,
                model_id=candidate.model_id,
                model_revision=candidate.model_revision,
                tokenizer_revision=candidate.tokenizer_revision,
                source_format=candidate.source_format,
                pooling=candidate.pooling,
                backend=self._config.runtime.backend,
                execution_provider=(self._config.runtime.execution_provider),
                quantization=self._config.runtime.quantization,
                target_isa_profile=(self._config.runtime.target_isa_profile),
                dependencies=self._config.dependencies,
                files=runtime_files_identity(prepared),
                model_snapshot_verified=True,
                tokenizer_snapshot_verified=True,
                dependency_versions_verified=True,
                avx2_verified=True,
                quantized_runtime_verified=True,
                dynamic_quantize_linear_node_count=graph_counts[0],
                matmul_integer_node_count=graph_counts[1],
            )
            (prepared / "runtime-manifest.json").write_bytes(
                canonical_candidate_runtime_manifest_bytes(manifest)
            )
            os.replace(prepared, destination)

        verify_runtime_files(destination, manifest)
        return PreparedRuntimeResult(
            status="STORED",
            manifest=manifest,
            runtime_directory=destination,
            preparation_seconds=perf_counter() - started,
        )

    def _download_official_onnx(
        self,
        staging: Path,
        candidate: EmbeddingSelectionCandidateConfig,
    ) -> Path:
        source_root = staging / "source"
        allow_patterns = [
            "1_Pooling/config.json",
            "config.json",
            "config_sentence_transformers.json",
            "modules.json",
            "onnx/config.json",
            "onnx/model.onnx",
            "onnx/model.onnx_data",
            "sentence_bert_config.json",
            "sentencepiece.bpe.model",
            "special_tokens_map.json",
            "tokenizer.json",
            "tokenizer_config.json",
        ]
        snapshot_download = cast(
            _SnapshotDownload,
            import_module("huggingface_hub").snapshot_download,
        )
        resolved = snapshot_download(
            repo_id=candidate.model_id,
            revision=candidate.model_revision,
            allow_patterns=allow_patterns,
            local_dir=source_root,
        )
        return Path(resolved)

    def _export_sentence_transformer(
        self,
        staging: Path,
        candidate: EmbeddingSelectionCandidateConfig,
    ) -> Path:
        try:
            sentence_transformers = import_module("sentence_transformers")
        except ModuleNotFoundError as error:
            raise OptionalModelExportDependencyError(
                "Qwen ONNX export requires the alphalens-worker model-export extra."
            ) from error
        sentence_transformer = cast(
            _SentenceTransformerFactory,
            sentence_transformers.SentenceTransformer,
        )

        export_root = staging / "source"
        model = sentence_transformer(
            candidate.model_id,
            revision=candidate.model_revision,
            backend="onnx",
            device="cpu",
            trust_remote_code=False,
            model_kwargs={
                "export": True,
                "provider": self._config.runtime.execution_provider,
            },
        )
        model.max_seq_length = candidate.max_length
        model.save(str(export_root), create_model_card=False)
        return export_root

    def _copy_tokenizer_files(
        self,
        source_root: Path,
        prepared_root: Path,
    ) -> None:
        copied = 0
        for relative_name in _TOKENIZER_FILE_NAMES:
            source = source_root / relative_name
            if source.is_file():
                target = prepared_root / relative_name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                copied += 1
        pooling_source = source_root / "1_Pooling" / "config.json"
        if pooling_source.is_file():
            pooling_target = prepared_root / "1_Pooling" / "config.json"
            pooling_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(pooling_source, pooling_target)
            copied += 1
        if copied < 3 or not (prepared_root / "tokenizer.json").is_file():
            raise ModelRuntimeIntegrityError(
                "Prepared runtime is missing required tokenizer files."
            )

    def _quantize_model(
        self,
        *,
        source_root: Path,
        prepared_root: Path,
        candidate: EmbeddingSelectionCandidateConfig,
    ) -> tuple[int, int]:
        try:
            quantization = import_module("onnxruntime.quantization")
        except ModuleNotFoundError as error:
            raise OptionalModelExportDependencyError(
                "Dynamic ONNX quantization requires the alphalens-worker model-export extra."
            ) from error
        quant_type = cast(_QuantType, quantization.QuantType)
        quantize_dynamic = cast(
            _QuantizeDynamic,
            quantization.quantize_dynamic,
        )

        source_file = (
            source_root / candidate.source_onnx_file
            if candidate.source_onnx_file is not None
            else source_root / "onnx" / "model.onnx"
        )
        if not source_file.is_file():
            raise ModelRuntimeIntegrityError(
                f"Source ONNX graph is missing for {candidate.candidate_id}."
            )
        output_directory = prepared_root / "onnx"
        output_directory.mkdir()
        quantize_dynamic(
            source_file,
            output_directory / "model.onnx",
            per_channel=self._config.runtime.per_channel,
            reduce_range=self._config.runtime.reduce_range,
            weight_type=quant_type.QInt8,
            use_external_data_format=True,
            extra_options={"MatMulConstBOnly": (self._config.runtime.matmul_const_b_only)},
        )
        graph_path = output_directory / "model.onnx"
        data_path = output_directory / "model.onnx.data"
        if not graph_path.is_file() or not data_path.is_file():
            raise ModelRuntimeIntegrityError(
                "Quantized ONNX graph or external data file is missing."
            )
        return self._verify_quantized_model(graph_path)

    @staticmethod
    def _verify_quantized_model(graph_path: Path) -> tuple[int, int]:
        try:
            onnx_module = cast(_OnnxModule, import_module("onnx"))
        except ModuleNotFoundError as error:
            raise OptionalModelExportDependencyError(
                "Quantized graph verification requires the "
                "alphalens-worker model-export extra."
            ) from error
        try:
            model = onnx_module.load(
                str(graph_path),
                load_external_data=False,
            )
        except Exception as error:
            raise ModelRuntimeIntegrityError(
                "Quantized ONNX graph could not be parsed."
            ) from error
        dynamic_count = sum(
            node.op_type == "DynamicQuantizeLinear"
            for node in model.graph.node
        )
        matmul_count = sum(
            node.op_type == "MatMulInteger"
            for node in model.graph.node
        )
        if dynamic_count < 1 or matmul_count < 1:
            raise ModelRuntimeIntegrityError(
                "ONNX graph does not contain the expected dynamic-QInt8 "
                "operators."
            )
        return dynamic_count, matmul_count


class OnnxEmbeddingRuntime:
    """Encode texts with explicit candidate-specific ONNX contracts."""

    def __init__(
        self,
        *,
        config: EmbeddingModelSelectionConfig,
        candidate: EmbeddingSelectionCandidateConfig,
        runtime_directory: Path,
    ) -> None:
        verify_runtime_environment(
            config,
            include_model_export=False,
        )
        self._config = config
        self._candidate = candidate
        self._runtime_directory = runtime_directory.expanduser().resolve()
        manifest_path = self._runtime_directory / "runtime-manifest.json"
        if not manifest_path.is_file():
            raise ModelRuntimeIntegrityError("Candidate Runtime Manifest is missing.")
        self._manifest = parse_candidate_runtime_manifest_bytes(manifest_path.read_bytes())
        validate_candidate_runtime_manifest_identity(
            self._manifest,
            config=config,
            candidate=candidate,
        )
        verify_runtime_files(self._runtime_directory, self._manifest)
        self._tokenizer = self._load_tokenizer()
        self._session = self._load_session()
        self._validate_session_contract()

    @property
    def manifest(self) -> CandidateRuntimeManifest:
        return self._manifest

    @property
    def candidate(self) -> EmbeddingSelectionCandidateConfig:
        return self._candidate

    def token_counts(self, texts: Sequence[str]) -> tuple[int, ...]:
        counts: list[int] = []
        for start in range(0, len(texts), 64):
            encoded = self._tokenizer(
                list(texts[start : start + 64]),
                add_special_tokens=True,
                truncation=False,
            )
            input_ids = cast(
                Sequence[Sequence[int]],
                encoded["input_ids"],
            )
            counts.extend(len(item) for item in input_ids)
        return tuple(counts)

    def encode(
        self,
        texts: Sequence[str],
    ) -> tuple[np.ndarray, tuple[int, ...]]:
        if not texts:
            raise ValueError("embedding input cannot be empty")
        if any(not text for text in texts):
            raise ValueError("embedding input text cannot be empty")
        counts = self.token_counts(texts)
        maximum = max(counts)
        if maximum > self._candidate.max_length:
            raise ModelInputTooLongError(
                f"{self._candidate.candidate_id} input has {maximum} tokens; "
                f"the frozen maximum is {self._candidate.max_length}."
            )
        order = sorted(
            range(len(texts)),
            key=lambda index: (counts[index], index),
        )
        output = np.empty(
            (len(texts), self._candidate.dimensions),
            dtype=np.float32,
        )
        batch_size = self._config.runtime.batch_size
        for start in range(0, len(order), batch_size):
            indices = order[start : start + batch_size]
            batch = [texts[index] for index in indices]
            vectors = self._encode_batch(batch)
            output[indices] = vectors
        if not np.isfinite(output).all():
            raise ModelRuntimeIntegrityError("Embedding runtime produced non-finite vectors.")
        norms = np.linalg.norm(output, axis=1)
        if np.any(norms == 0) or not np.allclose(
            norms,
            1.0,
            rtol=0,
            atol=2e-5,
        ):
            raise ModelRuntimeIntegrityError(
                "Embedding runtime produced zero or non-normalized vectors."
            )
        return output, counts

    def _load_tokenizer(self) -> _Tokenizer:
        auto_tokenizer = cast(
            _AutoTokenizerFactory,
            import_module("transformers").AutoTokenizer,
        )
        tokenizer = auto_tokenizer.from_pretrained(
            self._runtime_directory,
            local_files_only=True,
            fix_mistral_regex=(self._candidate.tokenizer_fix_mistral_regex),
        )
        tokenizer.padding_side = "right"
        return tokenizer

    def _load_session(self) -> _InferenceSession:
        options = ort.SessionOptions()
        options.intra_op_num_threads = self._config.runtime.intra_op_threads
        options.inter_op_num_threads = self._config.runtime.inter_op_threads
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        try:
            return ort.InferenceSession(
                str(self._runtime_directory / "onnx" / "model.onnx"),
                sess_options=options,
                providers=[self._config.runtime.execution_provider],
            )
        except Exception as error:
            raise ModelRuntimeError(
                f"Could not load ONNX runtime for {self._candidate.candidate_id}."
            ) from error

    def _validate_session_contract(self) -> None:
        providers = self._session.get_providers()
        if providers != [self._config.runtime.execution_provider]:
            raise ModelRuntimeIntegrityError(
                "ONNX session did not bind only the approved CPU provider."
            )
        input_names = {item.name for item in self._session.get_inputs()}
        output_names = {item.name for item in self._session.get_outputs()}
        if self._candidate.pooling == "sentence_embedding":
            if input_names != {"input_ids", "attention_mask"}:
                raise ModelRuntimeIntegrityError("BGE ONNX input contract is unexpected.")
            if "sentence_embedding" not in output_names:
                raise ModelRuntimeIntegrityError("BGE ONNX sentence_embedding output is missing.")
        else:
            if input_names != {
                "input_ids",
                "attention_mask",
                "position_ids",
            }:
                raise ModelRuntimeIntegrityError("Qwen ONNX input contract is unexpected.")
            if "last_hidden_state" not in output_names:
                raise ModelRuntimeIntegrityError("Qwen ONNX last_hidden_state output is missing.")

    def _encode_batch(self, texts: list[str]) -> np.ndarray:
        encoded = self._tokenizer(
            texts,
            padding=True,
            truncation=False,
            return_tensors="np",
        )
        input_ids = np.asarray(encoded["input_ids"], dtype=np.int64)
        attention_mask = np.asarray(
            encoded["attention_mask"],
            dtype=np.int64,
        )
        if self._candidate.pooling == "sentence_embedding":
            vectors = self._session.run(
                ["sentence_embedding"],
                {
                    "input_ids": input_ids,
                    "attention_mask": attention_mask,
                },
            )[0]
        else:
            position_ids = build_position_ids(attention_mask)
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
            vectors = last_token_pool(hidden, attention_mask)
        vectors = np.asarray(vectors, dtype=np.float32)
        if vectors.shape != (
            len(texts),
            self._candidate.dimensions,
        ):
            raise ModelRuntimeIntegrityError(
                "ONNX output dimensions conflict with the candidate config."
            )
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        if np.any(norms == 0) or not np.isfinite(norms).all():
            raise ModelRuntimeIntegrityError("ONNX output contains zero or non-finite vectors.")
        return vectors / norms


def build_position_ids(attention_mask: np.ndarray) -> np.ndarray:
    if attention_mask.ndim != 2:
        raise ValueError("attention_mask must be a two-dimensional array")
    mask = np.asarray(attention_mask, dtype=np.int64)
    positions = np.cumsum(mask, axis=1, dtype=np.int64) - 1
    return np.where(mask == 0, 0, positions).astype(np.int64)


def last_token_pool(
    last_hidden_state: np.ndarray,
    attention_mask: np.ndarray,
) -> np.ndarray:
    if last_hidden_state.ndim != 3 or attention_mask.ndim != 2:
        raise ValueError("last-token pooling received invalid array ranks")
    if last_hidden_state.shape[:2] != attention_mask.shape:
        raise ValueError("hidden state and attention mask shapes conflict")
    mask = np.asarray(attention_mask, dtype=np.int64)
    if np.any((mask != 0) & (mask != 1)):
        raise ValueError("attention mask must contain only zero or one")
    token_positions = np.broadcast_to(
        np.arange(mask.shape[1], dtype=np.int64),
        mask.shape,
    )
    sequence_lengths = np.where(mask == 1, token_positions, -1).max(axis=1)
    if np.any(sequence_lengths == -1):
        raise ValueError("last-token pooling cannot process an empty sequence")
    return last_hidden_state[
        np.arange(last_hidden_state.shape[0]),
        sequence_lengths,
    ]
