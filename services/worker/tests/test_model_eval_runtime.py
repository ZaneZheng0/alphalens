from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import alphalens_worker.model_eval.runtime as runtime_module
import numpy as np
import pytest
from alphalens_eval.embedding_selection import (
    EmbeddingModelSelectionConfig,
    EmbeddingSelectionCandidateConfig,
    load_embedding_selection_config,
)
from alphalens_worker.model_eval import (
    CandidateRuntimeManifest,
    CandidateRuntimePreparer,
    ModelInputTooLongError,
    ModelRuntimeIntegrityError,
    OnnxEmbeddingRuntime,
    OptionalModelExportDependencyError,
    build_position_ids,
    last_token_pool,
    verify_runtime_environment,
)
from alphalens_worker.model_eval.models import (
    canonical_candidate_runtime_manifest_bytes,
    parse_candidate_runtime_manifest_bytes,
    runtime_files_identity,
    verify_runtime_files,
)


@dataclass(frozen=True)
class _Node:
    name: str


class _FakeTokenizer:
    def __init__(self, *, token_counts: Mapping[str, int] | None = None) -> None:
        self.padding_side = "left"
        self._token_counts = token_counts or {}

    def __call__(
        self,
        texts: list[str],
        **kwargs: object,
    ) -> Mapping[str, object]:
        lengths = [self._token_counts.get(text, 3) for text in texts]
        if kwargs.get("return_tensors") != "np":
            return {"input_ids": [list(range(length)) for length in lengths]}

        width = max(lengths)
        input_ids = np.zeros((len(texts), width), dtype=np.int64)
        attention_mask = np.zeros((len(texts), width), dtype=np.int64)
        for row, length in enumerate(lengths):
            input_ids[row, :length] = np.arange(1, length + 1)
            attention_mask[row, :length] = 1
        return {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
        }


class _FakeSession:
    def __init__(
        self,
        *,
        candidate: EmbeddingSelectionCandidateConfig,
        providers: Sequence[str] = ("CPUExecutionProvider",),
        input_names: Sequence[str] | None = None,
        output_names: Sequence[str] | None = None,
        output_mode: str = "normal",
    ) -> None:
        self._candidate = candidate
        self._providers = list(providers)
        self._input_names = tuple(
            input_names
            or (
                ("input_ids", "attention_mask")
                if candidate.pooling == "sentence_embedding"
                else ("input_ids", "attention_mask", "position_ids")
            )
        )
        self._output_names = tuple(
            output_names
            or (
                ("sentence_embedding",)
                if candidate.pooling == "sentence_embedding"
                else ("last_hidden_state",)
            )
        )
        self._output_mode = output_mode

    def get_providers(self) -> list[str]:
        return self._providers

    def get_inputs(self) -> Sequence[_Node]:
        return tuple(_Node(name) for name in self._input_names)

    def get_outputs(self) -> Sequence[_Node]:
        return tuple(_Node(name) for name in self._output_names)

    def run(
        self,
        output_names: Sequence[str],
        input_feed: Mapping[str, np.ndarray],
    ) -> Sequence[object]:
        del output_names
        input_ids = input_feed["input_ids"]
        batch_size, sequence_length = input_ids.shape
        dimensions = 12 if self._output_mode == "wrong_dimensions" else self._candidate.dimensions
        value = 0.0 if self._output_mode == "zero" else 1.0
        if self._candidate.pooling == "sentence_embedding":
            output = np.full(
                (batch_size, dimensions),
                value,
                dtype=np.float32,
            )
        else:
            output = np.full(
                (batch_size, sequence_length, dimensions),
                value,
                dtype=np.float32,
            )
        if self._output_mode == "non_finite":
            output.fill(np.inf)
        return (output,)


def test_runtime_manifest_is_canonical_and_detects_file_drift(
    tmp_path: Path,
) -> None:
    config = _config()
    candidate = config.candidates[0]
    runtime_directory = _runtime_directory(
        tmp_path,
        config=config,
        candidate=candidate,
    )
    manifest_path = runtime_directory / "runtime-manifest.json"
    payload = manifest_path.read_bytes()
    manifest = parse_candidate_runtime_manifest_bytes(payload)

    assert canonical_candidate_runtime_manifest_bytes(manifest) == payload
    assert manifest.candidate_config_fingerprint == candidate.fingerprint
    verify_runtime_files(runtime_directory, manifest)

    (runtime_directory / "tokenizer.json").write_bytes(b"drift")
    with pytest.raises(ModelRuntimeIntegrityError):
        verify_runtime_files(runtime_directory, manifest)


def test_position_ids_and_last_token_pool_support_right_and_left_padding() -> None:
    mask = np.asarray(
        [
            [1, 1, 0, 0],
            [0, 0, 1, 1],
        ],
        dtype=np.int64,
    )
    hidden = np.arange(2 * 4 * 3, dtype=np.float32).reshape(2, 4, 3)

    assert build_position_ids(mask).tolist() == [
        [0, 1, 0, 0],
        [0, 0, 0, 1],
    ]
    pooled = last_token_pool(hidden, mask)
    np.testing.assert_array_equal(pooled[0], hidden[0, 1])
    np.testing.assert_array_equal(pooled[1], hidden[1, 3])


@pytest.mark.parametrize(
    ("candidate_index", "providers", "inputs", "outputs"),
    [
        (0, ("CUDAExecutionProvider",), None, None),
        (0, ("CPUExecutionProvider",), ("input_ids",), None),
        (
            1,
            ("CPUExecutionProvider",),
            None,
            ("sentence_embedding",),
        ),
    ],
)
def test_runtime_rejects_unapproved_session_contract(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    candidate_index: int,
    providers: Sequence[str],
    inputs: Sequence[str] | None,
    outputs: Sequence[str] | None,
) -> None:
    config = _config()
    candidate = config.candidates[candidate_index]
    runtime_directory = _runtime_directory(
        tmp_path,
        config=config,
        candidate=candidate,
    )
    session = _FakeSession(
        candidate=candidate,
        providers=providers,
        input_names=inputs,
        output_names=outputs,
    )
    monkeypatch.setattr(
        OnnxEmbeddingRuntime,
        "_load_tokenizer",
        lambda self: _FakeTokenizer(),
    )
    monkeypatch.setattr(
        OnnxEmbeddingRuntime,
        "_load_session",
        lambda self: session,
    )

    with pytest.raises(ModelRuntimeIntegrityError):
        OnnxEmbeddingRuntime(
            config=config,
            candidate=candidate,
            runtime_directory=runtime_directory,
        )


def test_runtime_fails_closed_before_silent_truncation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    candidate = config.candidates[0]
    runtime_directory = _runtime_directory(
        tmp_path,
        config=config,
        candidate=candidate,
    )
    tokenizer = _FakeTokenizer(token_counts={"too long": 1025})
    session = _FakeSession(candidate=candidate)
    monkeypatch.setattr(
        OnnxEmbeddingRuntime,
        "_load_tokenizer",
        lambda self: tokenizer,
    )
    monkeypatch.setattr(
        OnnxEmbeddingRuntime,
        "_load_session",
        lambda self: session,
    )
    runtime = OnnxEmbeddingRuntime(
        config=config,
        candidate=candidate,
        runtime_directory=runtime_directory,
    )

    with pytest.raises(ModelInputTooLongError):
        runtime.encode(("too long",))


@pytest.mark.parametrize(
    "output_mode",
    ["zero", "non_finite", "wrong_dimensions"],
)
def test_runtime_rejects_invalid_vectors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    output_mode: str,
) -> None:
    config = _config()
    candidate = config.candidates[1]
    runtime_directory = _runtime_directory(
        tmp_path,
        config=config,
        candidate=candidate,
    )
    session = _FakeSession(
        candidate=candidate,
        output_mode=output_mode,
    )
    monkeypatch.setattr(
        OnnxEmbeddingRuntime,
        "_load_tokenizer",
        lambda self: _FakeTokenizer(),
    )
    monkeypatch.setattr(
        OnnxEmbeddingRuntime,
        "_load_session",
        lambda self: session,
    )
    runtime = OnnxEmbeddingRuntime(
        config=config,
        candidate=candidate,
        runtime_directory=runtime_directory,
    )

    with pytest.raises(ModelRuntimeIntegrityError):
        runtime.encode(("valid fixture",))


def test_quantization_missing_optional_dependency_has_bounded_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    candidate = config.candidates[0]
    source_root = tmp_path / "source"
    prepared_root = tmp_path / "prepared"
    (source_root / "onnx").mkdir(parents=True)
    (source_root / "onnx" / "model.onnx").write_bytes(b"graph")
    prepared_root.mkdir()
    real_import_module = runtime_module.import_module

    def blocked_import(name: str):
        if name == "onnxruntime.quantization":
            raise ModuleNotFoundError(name)
        return real_import_module(name)

    monkeypatch.setattr(runtime_module, "import_module", blocked_import)
    preparer = CandidateRuntimePreparer(
        config=config,
        runtime_root=tmp_path / "runtimes",
    )

    with pytest.raises(OptionalModelExportDependencyError):
        preparer._quantize_model(
            source_root=source_root,
            prepared_root=prepared_root,
            candidate=candidate,
        )


def test_runtime_environment_rejects_dependency_version_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    installed_version = runtime_module.version

    def drifted_version(distribution_name: str) -> str:
        if distribution_name == "numpy":
            return "0.0.0"
        return installed_version(distribution_name)

    monkeypatch.setattr(runtime_module, "version", drifted_version)

    with pytest.raises(ModelRuntimeIntegrityError, match="frozen M8"):
        verify_runtime_environment(
            config,
            include_model_export=False,
        )


def test_quantized_graph_verification_requires_dynamic_int8_nodes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    preparer = CandidateRuntimePreparer(
        config=config,
        runtime_root=Path("ignored"),
    )
    real_import_module = runtime_module.import_module

    class _Graph:
        node = ()

    class _Model:
        graph = _Graph()

    class _Onnx:
        @staticmethod
        def load(path: str, *, load_external_data: bool):
            del path, load_external_data
            return _Model()

    def fake_import(name: str):
        if name == "onnx":
            return _Onnx()
        return real_import_module(name)

    monkeypatch.setattr(runtime_module, "import_module", fake_import)

    with pytest.raises(ModelRuntimeIntegrityError, match="dynamic-QInt8"):
        preparer._verify_quantized_model(Path("synthetic.onnx"))


def _runtime_directory(
    root: Path,
    *,
    config: EmbeddingModelSelectionConfig,
    candidate: EmbeddingSelectionCandidateConfig,
) -> Path:
    runtime_directory = root / candidate.candidate_id
    files = {
        "onnx/model.onnx": b"graph",
        "onnx/model.onnx.data": b"weights",
        "tokenizer.json": b"tokenizer",
        "tokenizer_config.json": b"config",
    }
    for relative_path, payload in files.items():
        path = runtime_directory / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    manifest = CandidateRuntimeManifest(
        schema_version="1.0",
        runtime_version="embedding-selection-runtime-v1",
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        candidate_id=candidate.candidate_id,
        candidate_config_fingerprint=candidate.fingerprint,
        model_id=candidate.model_id,
        model_revision=candidate.model_revision,
        tokenizer_revision=candidate.tokenizer_revision,
        source_format=candidate.source_format,
        pooling=candidate.pooling,
        backend=config.runtime.backend,
        execution_provider=config.runtime.execution_provider,
        quantization=config.runtime.quantization,
        target_isa_profile=config.runtime.target_isa_profile,
        dependencies=config.dependencies,
        files=runtime_files_identity(runtime_directory),
        model_snapshot_verified=True,
        tokenizer_snapshot_verified=True,
        dependency_versions_verified=True,
        avx2_verified=True,
        quantized_runtime_verified=True,
        dynamic_quantize_linear_node_count=1,
        matmul_integer_node_count=1,
    )
    (runtime_directory / "runtime-manifest.json").write_bytes(
        canonical_candidate_runtime_manifest_bytes(manifest)
    )
    return runtime_directory


def _config() -> EmbeddingModelSelectionConfig:
    root = Path(__file__).resolve().parents[3]
    return load_embedding_selection_config(
        root / "configs" / "eval" / "embedding-model-selection-onnx-int8-v1.json"
    )
