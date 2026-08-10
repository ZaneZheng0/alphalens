"""Prepare and execute pinned ONNX Cross-Encoder reranker runtimes."""

import gc
import importlib.metadata
import json
import os
import platform
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from time import perf_counter
from typing import Any, Literal, Protocol, cast

import numpy as np
from alphalens_eval import (
    RerankerCandidateConfig,
    RerankerSelectionConfig,
)

from alphalens_worker.model_eval.models import (
    runtime_files_identity,
)
from alphalens_worker.reranker_eval.models import (
    RerankerRuntimeIntegrityError,
    RerankerRuntimeManifest,
    build_reranker_runtime_directory,
    canonical_reranker_runtime_manifest_bytes,
    load_reranker_runtime_manifest,
    validate_reranker_runtime_manifest_identity,
    verify_reranker_runtime_files,
)

_TOKENIZER_FILE_NAMES = (
    "added_tokens.json",
    "chat_template.jinja",
    "config.json",
    "generation_config.json",
    "merges.txt",
    "sentence_bert_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.json",
)
_QWEN_SYSTEM = (
    "Judge whether the Document meets the requirements based on the Query "
    'and the Instruct provided. Note that the answer can only be "yes" '
    'or "no".'
)
_QWEN_PREFIX = (
    f"<|im_start|>system\n{_QWEN_SYSTEM}<|im_end|>\n"
    "<|im_start|>user\n"
)
_QWEN_SUFFIX = (
    "<|im_end|>\n<|im_start|>assistant\n"
    "<think>\n\n</think>\n\n"
)


class RerankerOptionalDependencyError(RuntimeError):
    """Raised when local model-export dependencies are unavailable."""


class RerankerInputTooLongError(RuntimeError):
    """Raised when a frozen pair exceeds the committed token boundary."""


class _Tokenizer(Protocol):
    padding_side: str

    def __call__(
        self,
        text: Sequence[str],
        text_pair: Sequence[str] | None = None,
        *,
        add_special_tokens: bool = True,
        padding: bool = False,
        truncation: bool = False,
        max_length: int | None = None,
        return_tensors: str | None = None,
    ) -> Mapping[str, Any]: ...


class _AutoTokenizerFactory(Protocol):
    def from_pretrained(
        self,
        pretrained_model_name_or_path: str | Path,
        **kwargs: object,
    ) -> _Tokenizer: ...


class _NodeArgument(Protocol):
    name: str
    shape: Sequence[str | int | None]


class _InferenceSession(Protocol):
    def get_inputs(self) -> Sequence[_NodeArgument]: ...

    def get_outputs(self) -> Sequence[_NodeArgument]: ...

    def get_providers(self) -> list[str]: ...

    def run(
        self,
        output_names: Sequence[str] | None,
        input_feed: Mapping[str, np.ndarray],
    ) -> list[np.ndarray]: ...


class _SessionOptions(Protocol):
    intra_op_num_threads: int
    inter_op_num_threads: int
    graph_optimization_level: object


class _OnnxRuntimeModule(Protocol):
    class GraphOptimizationLevel(Protocol):
        ORT_ENABLE_ALL: object

    def SessionOptions(self) -> _SessionOptions: ...

    def InferenceSession(
        self,
        path_or_bytes: str,
        *,
        sess_options: _SessionOptions,
        providers: Sequence[str],
    ) -> _InferenceSession: ...


class _SnapshotDownload(Protocol):
    def __call__(
        self,
        *,
        repo_id: str,
        revision: str,
        local_dir: Path,
        allow_patterns: Sequence[str],
    ) -> str: ...


@dataclass(frozen=True)
class PreparedRerankerRuntime:
    status: str
    candidate_id: str
    runtime_directory: Path
    manifest: RerankerRuntimeManifest
    preparation_seconds: float


def verify_reranker_runtime_environment(
    config: RerankerSelectionConfig,
    *,
    include_export_dependencies: bool,
) -> None:
    package_names = {
        "huggingface_hub": "huggingface-hub",
        "numpy": "numpy",
        "onnxruntime": "onnxruntime",
        "transformers": "transformers",
    }
    if include_export_dependencies:
        package_names.update(
            {
                "onnx": "onnx",
                "optimum": "optimum",
                "optimum_onnx": "optimum-onnx",
                "sentence_transformers": "sentence-transformers",
                "torch": "torch",
            }
        )
    expected = config.dependencies.model_dump(mode="json")
    for field, package in package_names.items():
        try:
            actual = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError as error:
            raise RerankerOptionalDependencyError(
                f"Required reranker dependency {package!r} is unavailable."
            ) from error
        if actual != expected[field]:
            raise RerankerRuntimeIntegrityError(
                f"Reranker dependency {package!r} is {actual}, expected "
                f"{expected[field]}."
            )
    if config.runtime.target_isa_profile == "avx2" and not _cpu_has_avx2():
        raise RerankerRuntimeIntegrityError(
            "The frozen M11 runtime requires AVX2."
        )


class RerankerRuntimePreparer:
    """Download, export, quantize, and verify one frozen candidate."""

    def __init__(
        self,
        *,
        config: RerankerSelectionConfig,
        runtime_root: Path,
    ) -> None:
        self._config = config
        self._runtime_root = runtime_root.expanduser().resolve()

    def prepare(
        self,
        candidate: RerankerCandidateConfig,
    ) -> PreparedRerankerRuntime:
        started = perf_counter()
        verify_reranker_runtime_environment(
            self._config,
            include_export_dependencies=True,
        )
        runtime_directory = build_reranker_runtime_directory(
            self._runtime_root,
            config=self._config,
            candidate=candidate,
        )
        if runtime_directory.exists():
            manifest = load_reranker_runtime_manifest(runtime_directory)
            validate_reranker_runtime_manifest_identity(
                manifest,
                config=self._config,
                candidate=candidate,
            )
            verify_reranker_runtime_files(
                runtime_directory,
                manifest,
            )
            return PreparedRerankerRuntime(
                status="ALREADY_PRESENT",
                candidate_id=candidate.candidate_id,
                runtime_directory=runtime_directory,
                manifest=manifest,
                preparation_seconds=perf_counter() - started,
            )

        staging_root = (
            runtime_directory.parent
            / f"{candidate.candidate_id}.staging"
        ).resolve()
        _verify_descendant(self._runtime_root, staging_root)
        if staging_root.exists():
            shutil.rmtree(staging_root)
        snapshot_root = staging_root / "snapshot"
        export_root = staging_root / "export"
        prepared_root = staging_root / "prepared"
        snapshot_root.mkdir(parents=True)
        export_root.mkdir()
        prepared_root.mkdir()
        try:
            self._download_snapshot(
                candidate,
                snapshot_root=snapshot_root,
            )
            source_graph = self._export_candidate(
                candidate,
                snapshot_root=snapshot_root,
                export_root=export_root,
            )
            self._copy_runtime_files(
                export_root=export_root,
                snapshot_root=snapshot_root,
                prepared_root=prepared_root,
            )
            dynamic_count, matmul_count = self._quantize(
                source_graph=source_graph,
                prepared_root=prepared_root,
            )
            (
                input_names,
                output_name,
                output_width,
            ) = _inspect_session_contract(
                prepared_root / "onnx" / "model.onnx",
                config=self._config,
            )
            selected_graph = (
                candidate.architecture == "causal_lm_yes_no"
            )
            files = runtime_files_identity(prepared_root)
            manifest = RerankerRuntimeManifest(
                schema_version="1.0",
                runtime_version="reranker-selection-runtime-v1",
                config_version=self._config.config_version,
                config_fingerprint=self._config.fingerprint,
                candidate_id=candidate.candidate_id,
                candidate_config_fingerprint=candidate.fingerprint,
                model_id=candidate.model_id,
                model_revision=candidate.model_revision,
                tokenizer_revision=candidate.tokenizer_revision,
                architecture=candidate.architecture,
                score_method=candidate.score_method,
                backend=self._config.runtime.backend,
                execution_provider=(
                    self._config.runtime.execution_provider
                ),
                quantization=self._config.runtime.quantization,
                target_isa_profile=(
                    self._config.runtime.target_isa_profile
                ),
                dependency_versions_verified=True,
                model_snapshot_verified=True,
                tokenizer_snapshot_verified=True,
                avx2_verified=True,
                quantized_runtime_verified=True,
                selected_logit_graph_verified=selected_graph,
                dynamic_quantize_linear_node_count=dynamic_count,
                matmul_integer_node_count=matmul_count,
                input_names=input_names,
                output_name=output_name,
                output_width=output_width,
                files=files,
            )
            (prepared_root / "runtime-manifest.json").write_bytes(
                canonical_reranker_runtime_manifest_bytes(manifest)
            )
            runtime_directory.parent.mkdir(parents=True, exist_ok=True)
            os.replace(prepared_root, runtime_directory)
        except Exception:
            if staging_root.exists():
                shutil.rmtree(staging_root)
            raise
        finally:
            gc.collect()
        if staging_root.exists():
            shutil.rmtree(staging_root)
        verify_reranker_runtime_files(runtime_directory, manifest)
        return PreparedRerankerRuntime(
            status="STORED",
            candidate_id=candidate.candidate_id,
            runtime_directory=runtime_directory,
            manifest=manifest,
            preparation_seconds=perf_counter() - started,
        )

    @staticmethod
    def _download_snapshot(
        candidate: RerankerCandidateConfig,
        *,
        snapshot_root: Path,
    ) -> None:
        try:
            hub = import_module("huggingface_hub")
        except ModuleNotFoundError as error:
            raise RerankerOptionalDependencyError(
                "Reranker preparation requires huggingface-hub."
            ) from error
        snapshot_download = cast(
            _SnapshotDownload,
            hub.snapshot_download,
        )
        snapshot_download(
            repo_id=candidate.model_id,
            revision=candidate.model_revision,
            local_dir=snapshot_root,
            allow_patterns=(
                "*.json",
                "*.jinja",
                "*.model",
                "*.safetensors",
                "*.txt",
            ),
        )
        if (
            not (snapshot_root / "config.json").is_file()
            or not (snapshot_root / "model.safetensors").is_file()
            or not (snapshot_root / "tokenizer.json").is_file()
        ):
            raise RerankerRuntimeIntegrityError(
                "Downloaded reranker snapshot is incomplete."
            )

    def _export_candidate(
        self,
        candidate: RerankerCandidateConfig,
        *,
        snapshot_root: Path,
        export_root: Path,
    ) -> Path:
        if candidate.architecture == "sequence_classification":
            self._export_bge(
                snapshot_root=snapshot_root,
                export_root=export_root,
            )
            return export_root / "model.onnx"
        self._export_qwen(
            snapshot_root=snapshot_root,
            export_root=export_root,
        )
        return _rewrite_qwen_selected_logits(
            export_root / "model.onnx",
            no_token_id=cast(int, candidate.no_token_id),
            yes_token_id=cast(int, candidate.yes_token_id),
        )

    @staticmethod
    def _export_bge(
        *,
        snapshot_root: Path,
        export_root: Path,
    ) -> None:
        try:
            optimum_ort = import_module("optimum.onnxruntime")
        except ModuleNotFoundError as error:
            raise RerankerOptionalDependencyError(
                "BGE ONNX export requires optimum[onnxruntime]."
            ) from error
        factory = optimum_ort.ORTModelForSequenceClassification
        model = factory.from_pretrained(
            snapshot_root,
            export=True,
            local_files_only=True,
        )
        model.save_pretrained(export_root)
        del model
        gc.collect()

    @staticmethod
    def _export_qwen(
        *,
        snapshot_root: Path,
        export_root: Path,
    ) -> None:
        try:
            exporter = import_module("optimum.exporters.onnx")
        except ModuleNotFoundError as error:
            raise RerankerOptionalDependencyError(
                "Qwen ONNX export requires optimum-onnx."
            ) from error
        exporter.main_export(
            model_name_or_path=str(snapshot_root),
            output=export_root,
            task="text-generation",
            library_name="transformers",
            local_files_only=True,
            model_kwargs={"use_cache": False},
        )

    @staticmethod
    def _copy_runtime_files(
        *,
        export_root: Path,
        snapshot_root: Path,
        prepared_root: Path,
    ) -> None:
        copied = 0
        for name in _TOKENIZER_FILE_NAMES:
            source = export_root / name
            if not source.is_file():
                source = snapshot_root / name
            if source.is_file():
                shutil.copyfile(source, prepared_root / name)
                copied += 1
        if copied < 4 or not (prepared_root / "tokenizer.json").is_file():
            raise RerankerRuntimeIntegrityError(
                "Prepared reranker runtime lacks tokenizer/config files."
            )

    def _quantize(
        self,
        *,
        source_graph: Path,
        prepared_root: Path,
    ) -> tuple[int, int]:
        try:
            quantization = import_module("onnxruntime.quantization")
        except ModuleNotFoundError as error:
            raise RerankerOptionalDependencyError(
                "Dynamic ONNX quantization requires onnxruntime."
            ) from error
        output_root = prepared_root / "onnx"
        output_root.mkdir()
        quantization.quantize_dynamic(
            source_graph,
            output_root / "model.onnx",
            per_channel=self._config.runtime.per_channel,
            reduce_range=self._config.runtime.reduce_range,
            weight_type=quantization.QuantType.QInt8,
            use_external_data_format=True,
            extra_options={
                "MatMulConstBOnly": (
                    self._config.runtime.matmul_const_b_only
                )
            },
        )
        graph_path = output_root / "model.onnx"
        data_path = output_root / "model.onnx.data"
        if not graph_path.is_file() or not data_path.is_file():
            raise RerankerRuntimeIntegrityError(
                "Quantized reranker graph or external data is missing."
            )
        return _verify_quantized_graph(graph_path)


class OnnxRerankerRuntime:
    """Score Query/Document pairs with one exact M11 runtime."""

    def __init__(
        self,
        *,
        config: RerankerSelectionConfig,
        candidate: RerankerCandidateConfig,
        runtime_directory: Path,
    ) -> None:
        verify_reranker_runtime_environment(
            config,
            include_export_dependencies=False,
        )
        self._config = config
        self._candidate = candidate
        self._runtime_directory = runtime_directory.expanduser().resolve()
        self._manifest = load_reranker_runtime_manifest(
            self._runtime_directory
        )
        validate_reranker_runtime_manifest_identity(
            self._manifest,
            config=config,
            candidate=candidate,
        )
        verify_reranker_runtime_files(
            self._runtime_directory,
            self._manifest,
        )
        self._tokenizer: _Tokenizer | None = None
        self._session: _InferenceSession | None = None

    @property
    def manifest(self) -> RerankerRuntimeManifest:
        return self._manifest

    def token_counts(
        self,
        query: str,
        documents: Sequence[str],
    ) -> tuple[int, ...]:
        tokenizer = self._load_tokenizer()
        if self._candidate.architecture == "sequence_classification":
            encoded = tokenizer(
                [query] * len(documents),
                list(documents),
                padding=False,
                truncation=False,
            )
        else:
            encoded = tokenizer(
                [
                    _format_qwen_pair(
                        query=query,
                        document=document,
                        instruction=cast(
                            str,
                            self._candidate.query_instruction,
                        ),
                    )
                    for document in documents
                ],
                padding=False,
                truncation=False,
            )
        input_ids = cast(Sequence[Sequence[int]], encoded["input_ids"])
        return tuple(len(item) for item in input_ids)

    def score(
        self,
        query: str,
        documents: Sequence[str],
    ) -> tuple[np.ndarray, tuple[int, ...]]:
        if not query.strip() or not documents:
            raise ValueError(
                "reranker scoring requires a query and documents"
            )
        counts = self.token_counts(query, documents)
        if max(counts) > self._config.runtime.max_length:
            raise RerankerInputTooLongError(
                "A frozen reranker pair exceeds 1,024 tokens."
            )
        order = sorted(
            range(len(documents)),
            key=lambda index: (counts[index], index),
        )
        scores = np.empty(len(documents), dtype=np.float32)
        for start in range(0, len(order), self._config.runtime.batch_size):
            indices = order[
                start : start + self._config.runtime.batch_size
            ]
            batch_documents = [documents[index] for index in indices]
            batch_scores = self._score_batch(query, batch_documents)
            for index, score in zip(indices, batch_scores, strict=True):
                scores[index] = score
        if not np.isfinite(scores).all():
            raise RerankerRuntimeIntegrityError(
                "Reranker produced non-finite scores."
            )
        return scores, counts

    def _load_tokenizer(self) -> _Tokenizer:
        if self._tokenizer is None:
            transformers = import_module("transformers")
            factory = cast(
                _AutoTokenizerFactory,
                transformers.AutoTokenizer,
            )
            tokenizer = factory.from_pretrained(
                self._runtime_directory,
                local_files_only=True,
                fix_mistral_regex=(
                    self._candidate.tokenizer_fix_mistral_regex
                ),
            )
            tokenizer.padding_side = (
                "left"
                if self._candidate.architecture == "causal_lm_yes_no"
                else "right"
            )
            self._tokenizer = tokenizer
        return self._tokenizer

    def _load_session(self) -> _InferenceSession:
        if self._session is None:
            runtime = cast(
                _OnnxRuntimeModule,
                import_module("onnxruntime"),
            )
            options = runtime.SessionOptions()
            options.intra_op_num_threads = (
                self._config.runtime.intra_op_threads
            )
            options.inter_op_num_threads = (
                self._config.runtime.inter_op_threads
            )
            options.graph_optimization_level = (
                runtime.GraphOptimizationLevel.ORT_ENABLE_ALL
            )
            self._session = runtime.InferenceSession(
                str(self._runtime_directory / "onnx" / "model.onnx"),
                sess_options=options,
                providers=[self._config.runtime.execution_provider],
            )
            if self._session.get_providers()[0] != (
                self._config.runtime.execution_provider
            ):
                raise RerankerRuntimeIntegrityError(
                    "Reranker session uses the wrong execution provider."
                )
        return self._session

    def _score_batch(
        self,
        query: str,
        documents: Sequence[str],
    ) -> np.ndarray:
        tokenizer = self._load_tokenizer()
        session = self._load_session()
        if self._candidate.architecture == "sequence_classification":
            encoded = tokenizer(
                [query] * len(documents),
                list(documents),
                padding=True,
                truncation=False,
                max_length=self._config.runtime.max_length,
                return_tensors="np",
            )
            feed = {
                name: np.asarray(encoded[name], dtype=np.int64)
                for name in self._manifest.input_names
            }
            logits = np.asarray(
                session.run([self._manifest.output_name], feed)[0],
                dtype=np.float32,
            )
            if logits.shape != (len(documents), 1):
                raise RerankerRuntimeIntegrityError(
                    "BGE reranker output shape is invalid."
                )
            return _sigmoid(logits[:, 0])

        prompts = [
            _format_qwen_pair(
                query=query,
                document=document,
                instruction=cast(
                    str,
                    self._candidate.query_instruction,
                ),
            )
            for document in documents
        ]
        encoded = tokenizer(
            prompts,
            padding=True,
            truncation=False,
            max_length=self._config.runtime.max_length,
            return_tensors="np",
        )
        attention_mask = np.asarray(
            encoded["attention_mask"],
            dtype=np.int64,
        )
        position_ids = attention_mask.cumsum(axis=-1) - 1
        position_ids[attention_mask == 0] = 0
        feed = {
            "input_ids": np.asarray(
                encoded["input_ids"],
                dtype=np.int64,
            ),
            "attention_mask": attention_mask,
            "position_ids": position_ids.astype(np.int64),
        }
        logits = np.asarray(
            session.run([self._manifest.output_name], feed)[0],
            dtype=np.float32,
        )
        if logits.shape != (len(documents), 2):
            raise RerankerRuntimeIntegrityError(
                "Qwen reranker output shape is invalid."
            )
        shifted = logits - logits.max(axis=1, keepdims=True)
        exponentials = np.exp(shifted)
        probabilities = exponentials / exponentials.sum(
            axis=1,
            keepdims=True,
        )
        return probabilities[:, 1]


def reranker_tokenizer_files_sha256(
    manifest: RerankerRuntimeManifest,
) -> str:
    payload = [
        item.model_dump(mode="json")
        for item in manifest.files
        if not item.relative_path.startswith("onnx/")
    ]
    if not payload:
        raise RerankerRuntimeIntegrityError(
            "Reranker runtime lacks tokenizer/config identities."
        )
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return _sha256_text(canonical)


def _format_qwen_pair(
    *,
    query: str,
    document: str,
    instruction: str,
) -> str:
    user = (
        f"<Instruct>: {instruction}\n"
        f"<Query>: {query}\n"
        f"<Document>: {document}"
    )
    return f"{_QWEN_PREFIX}{user}{_QWEN_SUFFIX}"


def _rewrite_qwen_selected_logits(
    source_graph: Path,
    *,
    no_token_id: int,
    yes_token_id: int,
) -> Path:
    try:
        onnx = import_module("onnx")
    except ModuleNotFoundError as error:
        raise RerankerOptionalDependencyError(
            "Qwen graph rewrite requires onnx."
        ) from error
    graph_path = source_graph.expanduser().resolve()
    model = onnx.load(str(graph_path), load_external_data=False)
    final_node = next(
        (
            node
            for node in model.graph.node
            if list(node.output) == ["logits"]
        ),
        None,
    )
    if final_node is None or final_node.op_type != "MatMul":
        raise RerankerRuntimeIntegrityError(
            "Qwen export lacks the expected final LM-head MatMul."
        )
    weight_name = final_node.input[1]
    weight = next(
        (
            item
            for item in model.graph.initializer
            if item.name == weight_name
        ),
        None,
    )
    if (
        weight is None
        or list(weight.dims) != [1024, 151669]
        or weight.data_type != 1
    ):
        raise RerankerRuntimeIntegrityError(
            "Qwen LM-head weight identity is unexpected."
        )
    external = {
        item.key: item.value for item in weight.external_data
    }
    data_path = graph_path.parent / external.get("location", "")
    if (
        not data_path.is_file()
        or "offset" not in external
        or "length" not in external
    ):
        raise RerankerRuntimeIntegrityError(
            "Qwen LM-head external data is unavailable."
        )
    matrix = np.memmap(
        data_path,
        dtype=np.float32,
        mode="r",
        offset=int(external["offset"]),
        shape=(1024, 151669),
    )
    selected = np.asarray(
        matrix[:, [no_token_id, yes_token_id]],
    ).copy()
    del matrix

    helper = onnx.helper
    numpy_helper = onnx.numpy_helper
    tensor_proto = onnx.TensorProto
    model.graph.node.remove(final_node)
    model.graph.initializer.remove(weight)
    model.graph.initializer.extend(
        [
            numpy_helper.from_array(
                np.asarray(-1, dtype=np.int64),
                name="alphalens_last_index",
            ),
            numpy_helper.from_array(
                selected,
                name="alphalens_yes_no_weight",
            ),
        ]
    )
    model.graph.node.extend(
        [
            helper.make_node(
                "Gather",
                [final_node.input[0], "alphalens_last_index"],
                ["alphalens_last_hidden"],
                name="alphalens/last_hidden",
                axis=1,
            ),
            helper.make_node(
                "MatMul",
                [
                    "alphalens_last_hidden",
                    "alphalens_yes_no_weight",
                ],
                ["relevance_logits"],
                name="alphalens/yes_no_logits",
            ),
        ]
    )
    del model.graph.output[:]
    model.graph.output.extend(
        [
            helper.make_tensor_value_info(
                "relevance_logits",
                tensor_proto.FLOAT,
                ["batch_size", 2],
            )
        ]
    )
    target = graph_path.parent / "model-selected.onnx"
    onnx.save(model, str(target))
    onnx.checker.check_model(str(target))
    return target


def _verify_quantized_graph(graph_path: Path) -> tuple[int, int]:
    try:
        onnx = import_module("onnx")
    except ModuleNotFoundError as error:
        raise RerankerOptionalDependencyError(
            "Quantized graph verification requires onnx."
        ) from error
    model = onnx.load(
        str(graph_path),
        load_external_data=False,
    )
    dynamic_count = sum(
        node.op_type == "DynamicQuantizeLinear"
        for node in model.graph.node
    )
    matmul_count = sum(
        node.op_type == "MatMulInteger"
        for node in model.graph.node
    )
    if dynamic_count < 1 or matmul_count < 1:
        raise RerankerRuntimeIntegrityError(
            "Reranker graph lacks expected dynamic-QInt8 operators."
        )
    return dynamic_count, matmul_count


def _inspect_session_contract(
    graph_path: Path,
    *,
    config: RerankerSelectionConfig,
) -> tuple[tuple[str, ...], str, Literal[1, 2]]:
    runtime = cast(
        _OnnxRuntimeModule,
        import_module("onnxruntime"),
    )
    options = runtime.SessionOptions()
    options.intra_op_num_threads = config.runtime.intra_op_threads
    options.inter_op_num_threads = config.runtime.inter_op_threads
    options.graph_optimization_level = (
        runtime.GraphOptimizationLevel.ORT_ENABLE_ALL
    )
    session = runtime.InferenceSession(
        str(graph_path),
        sess_options=options,
        providers=[config.runtime.execution_provider],
    )
    inputs = tuple(sorted(item.name for item in session.get_inputs()))
    outputs = session.get_outputs()
    if len(outputs) != 1:
        raise RerankerRuntimeIntegrityError(
            "Reranker graph must expose exactly one output."
        )
    output = outputs[0]
    width = output.shape[-1]
    if not isinstance(width, int) or width not in {1, 2}:
        raise RerankerRuntimeIntegrityError(
            "Reranker graph output width is invalid."
        )
    return inputs, output.name, cast(Literal[1, 2], width)


def _sigmoid(values: np.ndarray) -> np.ndarray:
    positive = values >= 0
    output = np.empty_like(values, dtype=np.float32)
    output[positive] = 1 / (1 + np.exp(-values[positive]))
    exponentials = np.exp(values[~positive])
    output[~positive] = exponentials / (1 + exponentials)
    return output


def _cpu_has_avx2() -> bool:
    if platform.machine().lower() not in {"amd64", "x86_64"}:
        return False
    try:
        runtime = import_module("onnxruntime")
        build_info = str(runtime.get_build_info()).lower()
    except (AttributeError, ModuleNotFoundError):
        return False
    if "avx2" in build_info:
        return True
    if os.name == "nt":
        try:
            import ctypes

            return bool(
                ctypes.windll.kernel32.IsProcessorFeaturePresent(40)
            )
        except (AttributeError, OSError):
            return False
    return False


def _verify_descendant(root: Path, path: Path) -> None:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError as error:
        raise RerankerRuntimeIntegrityError(
            "Reranker staging path escapes its runtime root."
        ) from error


def _sha256_text(value: str) -> str:
    import hashlib

    return hashlib.sha256(value.encode()).hexdigest()
