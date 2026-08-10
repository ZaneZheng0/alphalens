"""Orchestrate the frozen M8 runtime, cache, retrieval, and report pipeline."""

import hashlib
import math
import re
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from time import perf_counter
from typing import Literal

import numpy as np
from alphalens_core.chunks import (
    ChunkSet,
    ChunkSetStore,
    build_chunk_set_object_key,
    parse_chunk_set_bytes,
)
from alphalens_core.documents import (
    DocumentIR,
    DocumentIRStore,
    build_document_ir_object_key,
    parse_document_ir_bytes,
)
from alphalens_core.temporal import (
    TemporalCorpusBatchReport,
    TemporalCorpusCatalog,
    TemporalCorpusManifest,
    load_temporal_batch_report,
    validate_temporal_batch_report,
)
from alphalens_eval.embedding_selection import (
    EmbeddingCandidateEvaluation,
    EmbeddingModelSelectionConfig,
    EmbeddingModelSelectionReport,
    EmbeddingRuntimeIdentity,
    EmbeddingRuntimeObservation,
    EmbeddingSelectionCandidateConfig,
    build_candidate_split_evaluation,
    build_dense_corpus_records,
    build_embedding_selection_run_id,
    canonical_embedding_selection_report_bytes,
    evaluate_foundation_gate,
    load_embedding_selection_report,
    rank_dense_results,
    select_foundation_candidate,
    validate_embedding_selection_report_config,
)
from alphalens_eval.models import (
    GoldDataset,
    load_gold_dataset,
    validate_dataset_artifacts,
    validate_dataset_temporal_corpus,
)
from alphalens_eval.report import (
    RetrievalEvalReport,
    canonical_retrieval_eval_report_bytes,
    evaluate_case,
    load_retrieval_eval_report,
    run_retrieval_evaluation,
)
from alphalens_eval.retrieval import (
    corpus_identity,
    load_lexical_baseline_config,
)

from alphalens_worker.model_eval.cache import DocumentVectorCache
from alphalens_worker.model_eval.models import (
    CandidateRuntimeManifest,
    ModelRuntimeIntegrityError,
    build_candidate_runtime_directory,
    runtime_tokenizer_files_sha256,
)
from alphalens_worker.model_eval.runtime import (
    CandidateRuntimePreparer,
    OnnxEmbeddingRuntime,
)

_GIT_COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40}$")
ProgressCallback = Callable[[str], None]


class EmbeddingSelectionRunError(RuntimeError):
    """Raised when the frozen M8 experiment cannot be completed safely."""


@dataclass(frozen=True)
class EmbeddingSelectionPaths:
    corpus_directory: Path
    corpus_file_name: str
    batch_report_path: Path
    dataset_path: Path
    runtime_root: Path
    vector_cache_root: Path
    lexical_config_path: Path
    lexical_report_path: Path
    selection_report_path: Path
    repository_root: Path


@dataclass(frozen=True)
class CandidatePreparationResult:
    candidate_id: str
    status: Literal["STORED", "ALREADY_PRESENT"]
    runtime_fingerprint: str
    preparation_seconds: float


@dataclass(frozen=True)
class EmbeddingSelectionPreparationResult:
    config_fingerprint: str
    candidates: tuple[CandidatePreparationResult, ...]


@dataclass(frozen=True)
class EmbeddingSelectionRunResult:
    status: Literal["STORED", "ALREADY_PRESENT"]
    report: EmbeddingModelSelectionReport
    output_path: Path


@dataclass(frozen=True)
class _FrozenInputs:
    corpus: TemporalCorpusManifest
    batch_report: TemporalCorpusBatchReport
    dataset: GoldDataset
    document_irs: Mapping[str, DocumentIR]
    chunk_sets: Mapping[str, ChunkSet]


class EmbeddingModelSelectionService:
    """Run exactly the committed M8 candidate-selection experiment."""

    def __init__(
        self,
        *,
        paths: EmbeddingSelectionPaths,
        document_ir_store: DocumentIRStore,
        chunk_set_store: ChunkSetStore,
    ) -> None:
        self._paths = paths
        self._document_ir_store = document_ir_store
        self._chunk_set_store = chunk_set_store

    def prepare(
        self,
        config: EmbeddingModelSelectionConfig,
        *,
        candidate_ids: tuple[str, ...] = (),
        progress: ProgressCallback | None = None,
    ) -> EmbeddingSelectionPreparationResult:
        candidates = self._select_candidates(config, candidate_ids)
        preparer = CandidateRuntimePreparer(
            config=config,
            runtime_root=self._paths.runtime_root,
        )
        results: list[CandidatePreparationResult] = []
        for candidate in candidates:
            self._emit(
                progress,
                f"prepare {candidate.candidate_id}: start",
            )
            prepared = preparer.prepare(candidate)
            results.append(
                CandidatePreparationResult(
                    candidate_id=candidate.candidate_id,
                    status=prepared.status,
                    runtime_fingerprint=prepared.manifest.fingerprint,
                    preparation_seconds=round(
                        prepared.preparation_seconds,
                        6,
                    ),
                )
            )
            self._emit(
                progress,
                f"prepare {candidate.candidate_id}: {prepared.status}",
            )
        return EmbeddingSelectionPreparationResult(
            config_fingerprint=config.fingerprint,
            candidates=tuple(results),
        )

    def run(
        self,
        config: EmbeddingModelSelectionConfig,
        *,
        experiment_commit: str,
        executed_on: date,
        progress: ProgressCallback | None = None,
    ) -> EmbeddingSelectionRunResult:
        if _GIT_COMMIT_PATTERN.fullmatch(experiment_commit) is None:
            raise EmbeddingSelectionRunError("experiment_commit must be a full lowercase Git SHA.")
        output_path = self._paths.selection_report_path.expanduser().resolve()
        if output_path.is_file():
            report = load_embedding_selection_report(output_path)
            self._validate_existing_selection_report(
                report,
                config=config,
                experiment_commit=experiment_commit,
            )
            return EmbeddingSelectionRunResult(
                status="ALREADY_PRESENT",
                report=report,
                output_path=output_path,
            )

        self._verify_frozen_repository(experiment_commit)
        inputs = self._load_frozen_inputs(config)
        lexical_reference = self._load_or_create_lexical_reference(
            inputs,
            executed_on=executed_on,
        )
        evaluations = tuple(
            self._evaluate_candidate(
                config=config,
                candidate_index=index,
                inputs=inputs,
                progress=progress,
            )
            for index in range(len(config.candidates))
        )
        decision = select_foundation_candidate(evaluations)
        run_id = build_embedding_selection_run_id(
            experiment_commit=experiment_commit,
            config_fingerprint=config.fingerprint,
            dataset_fingerprint=inputs.dataset.fingerprint,
            corpus_fingerprint=inputs.corpus.fingerprint,
            lexical_reference_run_id=lexical_reference.run_id,
            candidates=evaluations,
        )
        report = EmbeddingModelSelectionReport(
            schema_version="1.0",
            report_id="embedding_model_selection_foundation",
            report_version="embedding_model_selection_foundation_v1",
            run_id=run_id,
            executed_on=executed_on,
            experiment_commit=experiment_commit,
            config_version=config.config_version,
            config_fingerprint=config.fingerprint,
            dataset=config.dataset,
            corpus=config.corpus,
            lexical_reference_run_id=lexical_reference.run_id,
            candidates=evaluations,
            decision=decision,
            production_approved=False,
            retrieval_quality_claimable=False,
            final_test_available=False,
            adversarial_split_available=False,
            product_retrieval_available=False,
            reranker_evaluated=False,
            limitations=(
                "The held-out split contains eight NVIDIA cases from one "
                "company/event chain and is one selection observation, not "
                "an unbiased final test.",
                "Results compare each candidate together with its pinned "
                "dynamic-QInt8 ONNX CPU deployment profile.",
                "No product retrieval index, hybrid fusion, reranker, answer "
                "generation, or production approval is included.",
            ),
        )
        validate_embedding_selection_report_config(report, config)
        payload = canonical_embedding_selection_report_bytes(report)
        self._write_immutable(output_path, payload)
        self._emit(
            progress,
            f"selection: {report.decision.status}",
        )
        return EmbeddingSelectionRunResult(
            status="STORED",
            report=report,
            output_path=output_path,
        )

    def _load_frozen_inputs(
        self,
        config: EmbeddingModelSelectionConfig,
    ) -> _FrozenInputs:
        corpus = TemporalCorpusCatalog(self._paths.corpus_directory).load_corpus(
            self._paths.corpus_file_name
        )
        batch_report = load_temporal_batch_report(self._paths.batch_report_path)
        validate_temporal_batch_report(batch_report, corpus=corpus)
        dataset = load_gold_dataset(self._paths.dataset_path)
        if (
            config.corpus.corpus_id != corpus.corpus_id
            or config.corpus.corpus_version != corpus.corpus_version
            or config.corpus.corpus_fingerprint != corpus.fingerprint
            or config.dataset.dataset_id != dataset.dataset_id
            or config.dataset.dataset_version != dataset.dataset_version
            or config.dataset.dataset_fingerprint != dataset.fingerprint
        ):
            raise EmbeddingSelectionRunError(
                "M8 config conflicts with the frozen M7 corpus or Dataset."
            )
        validate_dataset_temporal_corpus(dataset, corpus=corpus)

        batch_by_id = {document.document_id: document for document in batch_report.documents}
        document_irs: dict[str, DocumentIR] = {}
        chunk_sets: dict[str, ChunkSet] = {}
        for source in dataset.source_documents:
            batch_document = batch_by_id.get(source.document_id)
            if (
                batch_document is None
                or batch_document.source_hash != source.source_hash
                or batch_document.document_ir_hash != source.document_ir_hash
                or batch_document.chunk_set_hash != source.chunk_set_hash
                or batch_document.chunk_config_fingerprint != source.chunk_config_fingerprint
            ):
                raise EmbeddingSelectionRunError(
                    f"M7 batch identity conflicts for {source.document_id}."
                )
            document_ir_key = build_document_ir_object_key(
                source.document_id,
                source.source_hash,
                source.parser_fingerprint,
            )
            chunk_set_key = build_chunk_set_object_key(
                source.document_id,
                source.document_ir_hash,
                source.chunk_config_fingerprint,
            )
            document_ir_payload = self._document_ir_store.read_bytes(document_ir_key)
            chunk_set_payload = self._chunk_set_store.read_bytes(chunk_set_key)
            if (
                hashlib.sha256(document_ir_payload).hexdigest() != source.document_ir_hash
                or hashlib.sha256(chunk_set_payload).hexdigest() != source.chunk_set_hash
            ):
                raise EmbeddingSelectionRunError(
                    f"Artifact bytes drifted for {source.document_id}."
                )
            document_irs[source.document_id] = parse_document_ir_bytes(document_ir_payload)
            chunk_sets[source.document_id] = parse_chunk_set_bytes(chunk_set_payload)
        validate_dataset_artifacts(
            dataset,
            document_irs=document_irs,
            chunk_sets=chunk_sets,
        )
        return _FrozenInputs(
            corpus=corpus,
            batch_report=batch_report,
            dataset=dataset,
            document_irs=document_irs,
            chunk_sets=chunk_sets,
        )

    def _load_or_create_lexical_reference(
        self,
        inputs: _FrozenInputs,
        *,
        executed_on: date,
    ) -> RetrievalEvalReport:
        path = self._paths.lexical_report_path.expanduser().resolve()
        config = load_lexical_baseline_config(self._paths.lexical_config_path)
        if path.is_file():
            report = load_retrieval_eval_report(path)
        else:
            report = run_retrieval_evaluation(
                inputs.dataset,
                document_irs=dict(inputs.document_irs),
                chunk_sets=dict(inputs.chunk_sets),
                config=config,
                executed_on=executed_on,
            )
            self._write_immutable(
                path,
                canonical_retrieval_eval_report_bytes(report),
            )
        if (
            report.dataset_id != inputs.dataset.dataset_id
            or report.dataset_version != inputs.dataset.dataset_version
            or report.dataset_fingerprint != inputs.dataset.fingerprint
            or report.corpus_identity != corpus_identity(inputs.chunk_sets)
            or report.retriever.fingerprint != config.fingerprint
            or report.production_candidate_models_evaluated
            or report.retrieval_quality_claimable
        ):
            raise EmbeddingSelectionRunError(
                "Lexical reference conflicts with the frozen M8 inputs."
            )
        return report

    def _evaluate_candidate(
        self,
        *,
        config: EmbeddingModelSelectionConfig,
        candidate_index: int,
        inputs: _FrozenInputs,
        progress: ProgressCallback | None,
    ) -> EmbeddingCandidateEvaluation:
        candidate = config.candidates[candidate_index]
        runtime_directory = build_candidate_runtime_directory(
            self._paths.runtime_root,
            config=config,
            candidate=candidate,
        )
        runtime = OnnxEmbeddingRuntime(
            config=config,
            candidate=candidate,
            runtime_directory=runtime_directory,
        )
        cache = DocumentVectorCache(self._paths.vector_cache_root)
        cache_created = 0
        cache_reused = 0
        embedding_seconds = 0.0
        maximum_document_tokens = 0
        vectors_by_document: dict[str, np.ndarray] = {}
        child_count = 0
        source_by_id = {source.document_id: source for source in inputs.dataset.source_documents}
        for document_id in sorted(inputs.chunk_sets):
            chunk_set = inputs.chunk_sets[document_id]
            source = source_by_id[document_id]
            self._emit(
                progress,
                f"{candidate.candidate_id}: {document_id} start",
            )
            result = cache.load_or_create(
                candidate=candidate,
                runtime_manifest=runtime.manifest,
                document_id=document_id,
                chunk_set_hash=source.chunk_set_hash,
                chunk_config_fingerprint=(source.chunk_config_fingerprint),
                chunk_ids=tuple(child.chunk_id for child in chunk_set.children),
                texts=tuple(
                    f"{child.context_prefix}\n{child.content}" for child in chunk_set.children
                ),
                encoder=runtime.encode,
            )
            vectors_by_document[document_id] = result.vectors
            child_count += result.manifest.vector_count
            embedding_seconds += result.manifest.embedding_seconds
            maximum_document_tokens = max(
                maximum_document_tokens,
                result.manifest.maximum_token_count,
            )
            if result.status == "STORED":
                cache_created += 1
            else:
                cache_reused += 1
            self._emit(
                progress,
                f"{candidate.candidate_id}: {document_id} {result.status}",
            )
        if embedding_seconds <= 0 or not math.isfinite(embedding_seconds):
            raise ModelRuntimeIntegrityError(
                "Persisted embedding duration must be positive and finite."
            )

        company_codes = {
            source.document_id: source.company_code for source in inputs.dataset.source_documents
        }
        records = build_dense_corpus_records(
            inputs.chunk_sets,
            company_codes=company_codes,
        )
        corpus_vectors = np.concatenate(
            [vectors_by_document[document_id] for document_id in sorted(vectors_by_document)],
            axis=0,
        )
        questions = tuple(candidate.format_query(case.question) for case in inputs.dataset.cases)
        query_started = perf_counter()
        query_vectors, query_token_counts = runtime.encode(questions)
        query_embedding_seconds = perf_counter() - query_started

        retrieval_started = perf_counter()
        case_metrics = tuple(
            evaluate_case(
                case,
                rank_dense_results(
                    query_vector=query_vectors[index],
                    corpus_vectors=corpus_vectors,
                    records=records,
                    company_codes=case.query_filters.company_codes,
                    top_k=config.runtime.top_k,
                    score_precision_decimals=(config.runtime.score_precision_decimals),
                ),
            )
            for index, case in enumerate(inputs.dataset.cases)
        )
        retrieval_seconds = perf_counter() - retrieval_started
        development = build_candidate_split_evaluation(
            split="development",
            cases=tuple(
                metrics
                for metrics, case in zip(
                    case_metrics,
                    inputs.dataset.cases,
                    strict=True,
                )
                if case.split == "development"
            ),
        )
        held_out = build_candidate_split_evaluation(
            split="held_out",
            cases=tuple(
                metrics
                for metrics, case in zip(
                    case_metrics,
                    inputs.dataset.cases,
                    strict=True,
                )
                if case.split == "held_out"
            ),
        )
        runtime_identity = self._runtime_identity(
            runtime.manifest,
        )
        observation = EmbeddingRuntimeObservation(
            document_count=len(inputs.chunk_sets),
            child_count=child_count,
            maximum_document_tokens=maximum_document_tokens,
            maximum_query_tokens=max(query_token_counts),
            truncated_input_count=0,
            embedding_seconds=round(embedding_seconds, 6),
            query_embedding_seconds=round(
                query_embedding_seconds,
                6,
            ),
            retrieval_seconds=round(retrieval_seconds, 6),
            contexts_per_second=round(
                child_count / embedding_seconds,
                6,
            ),
            cache_created_document_count=cache_created,
            cache_reused_document_count=cache_reused,
        )
        gate = evaluate_foundation_gate(
            policy=config.selection_policy,
            held_out=held_out,
            runtime_identity_verified=True,
            truncated_input_count=0,
        )
        return EmbeddingCandidateEvaluation(
            candidate_id=candidate.candidate_id,
            model_id=candidate.model_id,
            model_revision=candidate.model_revision,
            tokenizer_revision=candidate.tokenizer_revision,
            candidate_config_fingerprint=candidate.fingerprint,
            runtime=runtime_identity,
            observation=observation,
            development=development,
            held_out=held_out,
            gate=gate,
        )

    @staticmethod
    def _runtime_identity(
        manifest: CandidateRuntimeManifest,
    ) -> EmbeddingRuntimeIdentity:
        files = {item.relative_path: item for item in manifest.files}
        try:
            graph = files["onnx/model.onnx"]
            data = files["onnx/model.onnx.data"]
        except KeyError as error:
            raise ModelRuntimeIntegrityError(
                "Runtime Manifest is missing quantized ONNX files."
            ) from error
        return EmbeddingRuntimeIdentity(
            candidate_id=manifest.candidate_id,
            model_id=manifest.model_id,
            model_revision=manifest.model_revision,
            tokenizer_revision=manifest.tokenizer_revision,
            candidate_config_fingerprint=(manifest.candidate_config_fingerprint),
            runtime_fingerprint=manifest.fingerprint,
            execution_provider=manifest.execution_provider,
            quantization=manifest.quantization,
            onnx_model_sha256=graph.sha256,
            onnx_model_size_bytes=graph.size_bytes,
            onnx_data_sha256=data.sha256,
            onnx_data_size_bytes=data.size_bytes,
            tokenizer_files_sha256=runtime_tokenizer_files_sha256(manifest),
            runtime_identity_verified=True,
        )

    @staticmethod
    def _select_candidates(
        config: EmbeddingModelSelectionConfig,
        candidate_ids: tuple[str, ...],
    ) -> tuple[EmbeddingSelectionCandidateConfig, ...]:
        if not candidate_ids:
            return config.candidates
        if len(candidate_ids) != len(set(candidate_ids)):
            raise EmbeddingSelectionRunError("candidate IDs must be unique.")
        known = {candidate.candidate_id: candidate for candidate in config.candidates}
        try:
            return tuple(known[candidate_id] for candidate_id in candidate_ids)
        except KeyError as error:
            raise EmbeddingSelectionRunError(
                f"Unknown M8 candidate ID: {error.args[0]}."
            ) from error

    @staticmethod
    def _validate_existing_selection_report(
        report: EmbeddingModelSelectionReport,
        *,
        config: EmbeddingModelSelectionConfig,
        experiment_commit: str,
    ) -> None:
        validate_embedding_selection_report_config(report, config)
        if (
            report.experiment_commit != experiment_commit
            or report.config_version != config.config_version
            or report.config_fingerprint != config.fingerprint
            or report.dataset != config.dataset
            or report.corpus != config.corpus
        ):
            raise EmbeddingSelectionRunError(
                "Existing M8 report conflicts with this invocation."
            )

    def _verify_frozen_repository(
        self,
        experiment_commit: str,
    ) -> None:
        root = self._paths.repository_root.expanduser().resolve()
        head = self._run_git(
            root,
            "rev-parse",
            "HEAD",
        )
        if head != experiment_commit:
            raise EmbeddingSelectionRunError(
                f"Current Git HEAD is {head}; expected freeze commit "
                f"{experiment_commit}."
            )
        status = self._run_git(
            root,
            "status",
            "--porcelain=v1",
            "--untracked-files=all",
        )
        if status:
            raise EmbeddingSelectionRunError(
                "M8 formal evaluation requires a clean Git worktree."
            )

    @staticmethod
    def _run_git(root: Path, *arguments: str) -> str:
        try:
            completed = subprocess.run(
                ("git", "-C", str(root), *arguments),
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise EmbeddingSelectionRunError(
                "Could not inspect the M8 Git freeze state."
            ) from error
        if completed.returncode != 0:
            message = (
                completed.stderr.strip()
                or completed.stdout.strip()
            )
            raise EmbeddingSelectionRunError(
                f"Git freeze verification failed: {message}"
            )
        return completed.stdout.strip()

    @staticmethod
    def _write_immutable(path: Path, payload: bytes) -> None:
        resolved = path.expanduser().resolve()
        resolved.parent.mkdir(parents=True, exist_ok=True)
        try:
            with resolved.open("xb") as output:
                output.write(payload)
                output.flush()
        except FileExistsError:
            if resolved.read_bytes() != payload:
                raise EmbeddingSelectionRunError(
                    f"Immutable report already exists with different bytes: {resolved}."
                ) from None

    @staticmethod
    def _emit(
        progress: ProgressCallback | None,
        message: str,
    ) -> None:
        if progress is not None:
            progress(message)
