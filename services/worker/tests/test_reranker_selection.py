from pathlib import Path

import numpy as np
import pytest
from alphalens_eval import load_reranker_selection_config
from alphalens_worker.model_eval.models import runtime_files_identity
from alphalens_worker.reranker_eval.models import (
    RerankerRuntimeIntegrityError,
    RerankerRuntimeManifest,
    canonical_reranker_runtime_manifest_bytes,
    parse_reranker_runtime_manifest_bytes,
    validate_reranker_runtime_manifest_identity,
    verify_reranker_runtime_files,
)
from alphalens_worker.reranker_eval.runtime import (
    OnnxRerankerRuntime,
    RerankerInputTooLongError,
)


class _FakeTokenizer:
    def __init__(self, *, long: bool = False) -> None:
        self.padding_side = "right"
        self.long = long

    def __call__(
        self,
        text,
        text_pair=None,
        *,
        add_special_tokens=True,
        padding=False,
        truncation=False,
        max_length=None,
        return_tensors=None,
    ):
        del add_special_tokens, padding, truncation, max_length
        count = len(text)
        width = 1025 if self.long else 4
        if return_tensors == "np":
            return {
                "input_ids": np.ones((count, width), dtype=np.int64),
                "attention_mask": np.ones(
                    (count, width),
                    dtype=np.int64,
                ),
            }
        del text_pair
        return {"input_ids": [[1] * width for _ in range(count)]}


class _FakeSession:
    def __init__(self, output: np.ndarray) -> None:
        self.output = output

    def run(self, output_names, input_feed):
        del output_names, input_feed
        return [self.output]


def test_reranker_runtime_manifest_is_canonical_and_detects_drift(
    tmp_path: Path,
) -> None:
    config = _config()
    candidate = config.candidates[0]
    _write_runtime_files(tmp_path)
    manifest = _manifest(tmp_path, candidate_index=0)
    payload = canonical_reranker_runtime_manifest_bytes(manifest)

    assert parse_reranker_runtime_manifest_bytes(payload) == manifest
    validate_reranker_runtime_manifest_identity(
        manifest,
        config=config,
        candidate=candidate,
    )
    verify_reranker_runtime_files(tmp_path, manifest)

    (tmp_path / "tokenizer.json").write_text(
        '{"drift":true}',
        encoding="utf-8",
    )
    with pytest.raises(
        RerankerRuntimeIntegrityError,
        match="conflict",
    ):
        verify_reranker_runtime_files(tmp_path, manifest)


def test_onnx_runtime_applies_candidate_specific_score_contracts(
    tmp_path: Path,
) -> None:
    config = _config()
    bge = _runtime(
        tmp_path / "bge",
        candidate_index=0,
        output=np.asarray([[0.0], [2.0]], dtype=np.float32),
    )
    bge_scores, bge_counts = bge.score(
        "query",
        ("first document", "second document"),
    )
    assert bge_counts == (4, 4)
    assert bge_scores.tolist() == pytest.approx(
        [0.5, 0.880797],
        abs=1e-6,
    )

    qwen = _runtime(
        tmp_path / "qwen",
        candidate_index=1,
        output=np.asarray(
            [[0.0, 1.0], [1.0, 0.0]],
            dtype=np.float32,
        ),
    )
    qwen_scores, qwen_counts = qwen.score(
        "query",
        ("first document", "second document"),
    )
    assert qwen_counts == (4, 4)
    assert qwen_scores.tolist() == pytest.approx(
        [0.731059, 0.268941],
        abs=1e-6,
    )
    assert config.runtime.batch_size == 2


def test_onnx_runtime_fails_closed_on_pair_truncation(
    tmp_path: Path,
) -> None:
    runtime = _runtime(
        tmp_path,
        candidate_index=0,
        output=np.asarray([[0.0]], dtype=np.float32),
        long=True,
    )

    with pytest.raises(RerankerInputTooLongError, match="1,024"):
        runtime.score("query", ("document",))


def _runtime(
    root: Path,
    *,
    candidate_index: int,
    output: np.ndarray,
    long: bool = False,
) -> OnnxRerankerRuntime:
    root.mkdir(parents=True, exist_ok=True)
    _write_runtime_files(root)
    runtime = object.__new__(OnnxRerankerRuntime)
    runtime._config = _config()
    runtime._candidate = runtime._config.candidates[candidate_index]
    runtime._runtime_directory = root
    runtime._manifest = _manifest(
        root,
        candidate_index=candidate_index,
    )
    runtime._tokenizer = _FakeTokenizer(long=long)
    runtime._session = _FakeSession(output)
    return runtime


def _manifest(
    root: Path,
    *,
    candidate_index: int,
) -> RerankerRuntimeManifest:
    config = _config()
    candidate = config.candidates[candidate_index]
    is_qwen = candidate_index == 1
    return RerankerRuntimeManifest(
        schema_version="1.0",
        runtime_version="reranker-selection-runtime-v1",
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        candidate_id=candidate.candidate_id,
        candidate_config_fingerprint=candidate.fingerprint,
        model_id=candidate.model_id,
        model_revision=candidate.model_revision,
        tokenizer_revision=candidate.tokenizer_revision,
        architecture=candidate.architecture,
        score_method=candidate.score_method,
        backend="onnxruntime",
        execution_provider="CPUExecutionProvider",
        quantization="dynamic_qint8",
        target_isa_profile="avx2",
        dependency_versions_verified=True,
        model_snapshot_verified=True,
        tokenizer_snapshot_verified=True,
        avx2_verified=True,
        quantized_runtime_verified=True,
        selected_logit_graph_verified=is_qwen,
        dynamic_quantize_linear_node_count=1,
        matmul_integer_node_count=1,
        input_names=(
            ("attention_mask", "input_ids", "position_ids")
            if is_qwen
            else ("attention_mask", "input_ids")
        ),
        output_name="relevance_logits" if is_qwen else "logits",
        output_width=2 if is_qwen else 1,
        files=runtime_files_identity(root),
    )


def _write_runtime_files(root: Path) -> None:
    (root / "onnx").mkdir(parents=True, exist_ok=True)
    for path in (
        root / "config.json",
        root / "tokenizer.json",
        root / "tokenizer_config.json",
        root / "onnx" / "model.onnx",
        root / "onnx" / "model.onnx.data",
    ):
        path.write_bytes(path.as_posix().encode())


def _config():
    return load_reranker_selection_config(
        Path(__file__).resolve().parents[3]
        / "configs"
        / "eval"
        / "reranker-selection-onnx-int8-v1.json"
    )
