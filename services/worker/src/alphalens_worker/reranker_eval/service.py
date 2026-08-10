"""Run the frozen M11 Cross-Encoder reranker selection experiment."""

import hashlib
import re
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from time import perf_counter
from typing import Literal, Protocol

import numpy as np
from alphalens_core.chunks import (
    ChildChunk,
    ChunkSet,
    ChunkSetStore,
    build_chunk_set_object_key,
    parse_chunk_set_bytes,
)
from alphalens_core.temporal import (
    TemporalCorpusManifest,
    load_temporal_batch_report,
    load_temporal_corpus,
    validate_temporal_batch_report,
)
from alphalens_eval import (
    GoldDataset,
    HybridRetrievalConfig,
    HybridRetrievalFoundationReport,
    RerankerCandidateConfig,
    RerankerCandidateEvaluation,
    RerankerCaseEvaluation,
    RerankerRuntimeIdentity,
    RerankerRuntimeObservation,
    RerankerSelectionConfig,
    RerankerSelectionReport,
    build_reranker_selection_run_id,
    build_reranker_split_evaluation,
    canonical_reranker_selection_report_bytes,
    evaluate_case,
    evaluate_reranker_gate,
    load_gold_dataset,
    load_hybrid_retrieval_config,
    load_hybrid_retrieval_report,
    load_reranker_selection_report,
    rerank_rrf_candidates,
    select_reranker_candidate,
    validate_dataset_temporal_corpus,
    validate_hybrid_retrieval_report_config,
    validate_reranker_config_hybrid_identity,
    validate_reranker_selection_report_config,
)
from pydantic import BaseModel, ConfigDict

from alphalens_worker.reranker_eval.models import (
    RerankerRuntimeManifest,
    build_reranker_runtime_directory,
    load_reranker_runtime_manifest,
    validate_reranker_runtime_manifest_identity,
    verify_reranker_runtime_files,
)
from alphalens_worker.reranker_eval.runtime import (
    OnnxRerankerRuntime,
    PreparedRerankerRuntime,
    RerankerRuntimePreparer,
    reranker_tokenizer_files_sha256,
)

_GIT_COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40}$")


class _SourceSpanLike(Protocol):
    block_id: str
    page_index: int
    page_number: int
    start_char: int
    end_char: int


class _RerankerRuntime(Protocol):
    @property
    def manifest(self) -> RerankerRuntimeManifest: ...

    def score(
        self,
        query: str,
        documents: Sequence[str],
    ) -> tuple[np.ndarray, tuple[int, ...]]: ...


RerankerRuntimeFactory = Callable[
    [RerankerSelectionConfig, RerankerCandidateConfig, Path],
    _RerankerRuntime,
]


class RerankerSelectionRunError(RuntimeError):
    """Fail-closed M11 execution error with a stable machine code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class RerankerSelectionPaths:
    repository_root: Path
    config_path: Path
    report_path: Path
    hybrid_config_path: Path
    hybrid_report_path: Path
    corpus_path: Path
    batch_report_path: Path
    dataset_path: Path
    runtime_root: Path


class RerankerPreparationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    config_fingerprint: str
    candidates: tuple[PreparedRerankerRuntime, ...]


class RerankerSelectionRunResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["STORED", "ALREADY_PRESENT"]
    report: RerankerSelectionReport
    output_path: Path


@dataclass(frozen=True)
class _FrozenInputs:
    hybrid_config: HybridRetrievalConfig
    hybrid_report: HybridRetrievalFoundationReport
    corpus: TemporalCorpusManifest
    dataset: GoldDataset
    chunk_sets: Mapping[str, ChunkSet]
    children: Mapping[str, ChildChunk]
    child_document: Mapping[str, str]
    child_text: Mapping[str, str]


class RerankerSelectionService:
    """Evaluate exact Cross-Encoders without mutating M10 retrieval."""

    def __init__(
        self,
        *,
        paths: RerankerSelectionPaths,
        chunk_set_store: ChunkSetStore,
        runtime_factory: RerankerRuntimeFactory | None = None,
    ) -> None:
        self._paths = paths
        self._chunk_set_store = chunk_set_store
        self._runtime_factory = (
            runtime_factory or _build_runtime
        )

    def prepare(
        self,
        config: RerankerSelectionConfig,
        *,
        candidate_ids: tuple[str, ...] = (),
    ) -> RerankerPreparationResult:
        selected = _select_candidates(
            config,
            candidate_ids=candidate_ids,
        )
        preparer = RerankerRuntimePreparer(
            config=config,
            runtime_root=self._paths.runtime_root,
        )
        results = tuple(
            preparer.prepare(candidate)
            for candidate in selected
        )
        return RerankerPreparationResult(
            config_fingerprint=config.fingerprint,
            candidates=results,
        )

    def run(
        self,
        config: RerankerSelectionConfig,
        *,
        experiment_commit: str,
        executed_on: date,
    ) -> RerankerSelectionRunResult:
        if _GIT_COMMIT_PATTERN.fullmatch(experiment_commit) is None:
            raise RerankerSelectionRunError(
                "invalid_experiment_commit",
                "experiment_commit must be a full lowercase Git SHA.",
            )
        inputs = self._load_frozen_inputs(config)
        output_path = self._paths.report_path.expanduser().resolve()
        if output_path.is_file():
            report = load_reranker_selection_report(output_path)
            self._validate_report(
                report,
                config=config,
                experiment_commit=experiment_commit,
                inputs=inputs,
            )
            return RerankerSelectionRunResult(
                status="ALREADY_PRESENT",
                report=report,
                output_path=output_path,
            )

        self._verify_frozen_repository(experiment_commit)
        candidates = tuple(
            self._evaluate_candidate(
                config=config,
                candidate=candidate,
                inputs=inputs,
            )
            for candidate in config.candidates
        )
        decision = select_reranker_candidate(candidates)
        run_id = build_reranker_selection_run_id(
            experiment_commit=experiment_commit,
            config_fingerprint=config.fingerprint,
            hybrid_report_fingerprint=(
                inputs.hybrid_report.fingerprint
            ),
            candidates=candidates,
        )
        report = RerankerSelectionReport(
            schema_version="1.0",
            report_id="reranker_selection_foundation",
            report_version="reranker_selection_foundation_v1",
            run_id=run_id,
            executed_on=executed_on,
            experiment_commit=experiment_commit,
            config_version=config.config_version,
            config_fingerprint=config.fingerprint,
            dataset=config.dataset,
            corpus=config.corpus,
            hybrid=config.hybrid,
            candidates=candidates,
            decision=decision,
            production_approved=False,
            retrieval_quality_claimable=False,
            final_test_available=False,
            adversarial_split_available=False,
            arbitrary_query_api_available=False,
            product_retrieval_available=False,
            context_compiler_available=False,
            answer_path_enabled=False,
            limitations=(
                "The held-out split contains one NVIDIA company/event "
                "chain and is not an unbiased final test.",
                "The report reranks only the frozen M10 RRF Top-30 pools; "
                "it is not an arbitrary online query observation.",
                "CPU scoring time is one bounded local run, not an online "
                "concurrency or SLA measurement.",
            ),
        )
        self._validate_report(
            report,
            config=config,
            experiment_commit=experiment_commit,
            inputs=inputs,
        )
        _write_immutable(
            output_path,
            canonical_reranker_selection_report_bytes(report),
        )
        return RerankerSelectionRunResult(
            status="STORED",
            report=report,
            output_path=output_path,
        )

    def _evaluate_candidate(
        self,
        *,
        config: RerankerSelectionConfig,
        candidate: RerankerCandidateConfig,
        inputs: _FrozenInputs,
    ) -> RerankerCandidateEvaluation:
        runtime_directory = build_reranker_runtime_directory(
            self._paths.runtime_root,
            config=config,
            candidate=candidate,
        )
        runtime = self._runtime_factory(
            config,
            candidate,
            runtime_directory,
        )
        development: list[RerankerCaseEvaluation] = []
        held_out: list[RerankerCaseEvaluation] = []
        split_by_case = {
            case.case_id: case.split for case in inputs.dataset.cases
        }
        dataset_case_by_id = {
            case.case_id: case for case in inputs.dataset.cases
        }
        maximum_tokens = 0
        pair_count = 0
        scoring_seconds = 0.0
        for hybrid_case in inputs.hybrid_report.cases:
            source_results = hybrid_case.rrf.results
            documents = tuple(
                inputs.child_text[result.chunk_id]
                for result in source_results
            )
            started = perf_counter()
            scores, token_counts = runtime.score(
                hybrid_case.query.raw_query,
                documents,
            )
            scoring_seconds += perf_counter() - started
            maximum_tokens = max(maximum_tokens, max(token_counts))
            pair_count += len(documents)
            reranked, traces = rerank_rrf_candidates(
                source_results,
                scores=scores.tolist(),
                score_precision_decimals=(
                    config.runtime.score_precision_decimals
                ),
                top_k=config.runtime.rerank_top_k,
            )
            dataset_case = dataset_case_by_id[
                hybrid_case.query.case_id
            ]
            evaluation = RerankerCaseEvaluation(
                metrics=evaluate_case(dataset_case, reranked),
                traces=traces,
            )
            target = (
                development
                if split_by_case[dataset_case.case_id] == "development"
                else held_out
            )
            target.append(evaluation)
        if scoring_seconds <= 0:
            raise RerankerSelectionRunError(
                "invalid_runtime_observation",
                "Reranker scoring duration must be positive.",
            )
        development_result = build_reranker_split_evaluation(
            split="development",
            cases=tuple(development),
        )
        held_out_result = build_reranker_split_evaluation(
            split="held_out",
            cases=tuple(held_out),
        )
        manifest = runtime.manifest
        runtime_identity = RerankerRuntimeIdentity(
            candidate_id=candidate.candidate_id,
            model_id=candidate.model_id,
            model_revision=candidate.model_revision,
            tokenizer_revision=candidate.tokenizer_revision,
            candidate_config_fingerprint=candidate.fingerprint,
            runtime_fingerprint=manifest.fingerprint,
            execution_provider=manifest.execution_provider,
            quantization=manifest.quantization,
            runtime_files_sha256=manifest.files_fingerprint,
            tokenizer_files_sha256=(
                reranker_tokenizer_files_sha256(manifest)
            ),
            graph_file_count=sum(
                item.relative_path.startswith("onnx/")
                for item in manifest.files
            ),
            runtime_identity_verified=True,
        )
        observation = RerankerRuntimeObservation(
            case_count=len(inputs.dataset.cases),
            pair_count=pair_count,
            maximum_pair_tokens=maximum_tokens,
            truncated_input_count=0,
            scoring_seconds=scoring_seconds,
            pairs_per_second=pair_count / scoring_seconds,
        )
        gate = evaluate_reranker_gate(
            policy=config.selection_policy,
            baseline=config.hybrid.baseline_held_out,
            held_out=held_out_result,
            runtime_identity_verified=True,
            truncated_input_count=0,
        )
        return RerankerCandidateEvaluation(
            candidate_id=candidate.candidate_id,
            model_id=candidate.model_id,
            model_revision=candidate.model_revision,
            tokenizer_revision=candidate.tokenizer_revision,
            candidate_config_fingerprint=candidate.fingerprint,
            runtime=runtime_identity,
            observation=observation,
            development=development_result,
            held_out=held_out_result,
            gate=gate,
        )

    def _load_frozen_inputs(
        self,
        config: RerankerSelectionConfig,
    ) -> _FrozenInputs:
        try:
            hybrid_config = load_hybrid_retrieval_config(
                self._paths.hybrid_config_path
            )
            hybrid_report = load_hybrid_retrieval_report(
                self._paths.hybrid_report_path
            )
            validate_hybrid_retrieval_report_config(
                hybrid_report,
                hybrid_config,
            )
            validate_reranker_config_hybrid_identity(
                config,
                hybrid_config=hybrid_config,
                hybrid_report=hybrid_report,
            )
            corpus = load_temporal_corpus(self._paths.corpus_path)
            batch_report = load_temporal_batch_report(
                self._paths.batch_report_path
            )
            validate_temporal_batch_report(
                batch_report,
                corpus=corpus,
            )
            dataset = load_gold_dataset(self._paths.dataset_path)
            validate_dataset_temporal_corpus(dataset, corpus=corpus)
        except (OSError, RuntimeError, ValueError) as error:
            raise RerankerSelectionRunError(
                "frozen_input_invalid",
                "M7/M10 inputs cannot be validated for M11.",
            ) from error

        if (
            config.dataset.dataset_fingerprint != dataset.fingerprint
            or config.corpus.corpus_fingerprint != corpus.fingerprint
            or tuple(
                item.query.case_id for item in hybrid_report.cases
            )
            != tuple(case.case_id for case in dataset.cases)
        ):
            raise RerankerSelectionRunError(
                "frozen_input_identity_drift",
                "M11 Dataset, Corpus, or M10 Case order drifted.",
            )
        batch_by_id = {
            item.document_id: item for item in batch_report.documents
        }
        chunk_sets: dict[str, ChunkSet] = {}
        children: dict[str, ChildChunk] = {}
        child_document: dict[str, str] = {}
        child_text: dict[str, str] = {}
        company_by_document = {
            source.document_id: source.company_code
            for source in dataset.source_documents
        }
        for source in dataset.source_documents:
            batch = batch_by_id.get(source.document_id)
            if (
                batch is None
                or batch.chunk_set_hash != source.chunk_set_hash
                or batch.chunk_config_fingerprint
                != source.chunk_config_fingerprint
            ):
                raise RerankerSelectionRunError(
                    "chunk_set_identity_drift",
                    f"ChunkSet batch identity drifted for "
                    f"{source.document_id}.",
                )
            object_key = build_chunk_set_object_key(
                source.document_id,
                source.document_ir_hash,
                source.chunk_config_fingerprint,
            )
            try:
                payload = self._chunk_set_store.read_bytes(object_key)
                chunk_set = parse_chunk_set_bytes(payload)
            except (OSError, RuntimeError, ValueError) as error:
                raise RerankerSelectionRunError(
                    "chunk_set_unavailable",
                    f"ChunkSet is unavailable for {source.document_id}.",
                ) from error
            if (
                hashlib.sha256(payload).hexdigest()
                != source.chunk_set_hash
                or chunk_set.document_id != source.document_id
            ):
                raise RerankerSelectionRunError(
                    "chunk_set_hash_drift",
                    f"ChunkSet Hash drifted for {source.document_id}.",
                )
            chunk_sets[source.document_id] = chunk_set
            for child in chunk_set.children:
                if child.chunk_id in children:
                    raise RerankerSelectionRunError(
                        "duplicate_child_id",
                        f"Duplicate corpus Child ID {child.chunk_id}.",
                    )
                children[child.chunk_id] = child
                child_document[child.chunk_id] = source.document_id
                child_text[child.chunk_id] = (
                    f"{child.context_prefix}\n{child.content}"
                )
        self._validate_m10_candidate_pool(
            hybrid_report,
            children=children,
            child_document=child_document,
            company_by_document=company_by_document,
        )
        return _FrozenInputs(
            hybrid_config=hybrid_config,
            hybrid_report=hybrid_report,
            corpus=corpus,
            dataset=dataset,
            chunk_sets=chunk_sets,
            children=children,
            child_document=child_document,
            child_text=child_text,
        )

    @staticmethod
    def _validate_m10_candidate_pool(
        report: HybridRetrievalFoundationReport,
        *,
        children: Mapping[str, ChildChunk],
        child_document: Mapping[str, str],
        company_by_document: Mapping[str, str],
    ) -> None:
        for case in report.cases:
            results = case.rrf.results
            if (
                len(results) != 30
                or [item.rank for item in results]
                != list(range(1, 31))
                or len({item.chunk_id for item in results}) != 30
            ):
                raise RerankerSelectionRunError(
                    "invalid_rrf_candidate_pool",
                    f"M10 RRF pool is invalid for {case.query.case_id}.",
                )
            for result in results:
                child = children.get(result.chunk_id)
                if (
                    child is None
                    or child.parent_chunk_id != result.parent_chunk_id
                    or child_document.get(result.chunk_id)
                    != result.document_id
                    or child.page_number != result.page_number
                    or child.section_path != result.section_path
                    or _source_span_identity(child.source_spans)
                    != _source_span_identity(result.source_spans)
                    or company_by_document.get(result.document_id)
                    != result.company_code
                    or result.company_code
                    not in case.query.filters.company_codes
                ):
                    raise RerankerSelectionRunError(
                        "rrf_candidate_source_drift",
                        f"M10 result source drifted for {result.chunk_id}.",
                    )

    def _validate_report(
        self,
        report: RerankerSelectionReport,
        *,
        config: RerankerSelectionConfig,
        experiment_commit: str,
        inputs: _FrozenInputs,
    ) -> None:
        try:
            validate_reranker_selection_report_config(
                report,
                config,
                hybrid_config=inputs.hybrid_config,
                hybrid_report=inputs.hybrid_report,
            )
        except ValueError as error:
            raise RerankerSelectionRunError(
                "reranker_report_invalid",
                "M11 Report conflicts with Config or M10.",
            ) from error
        if report.experiment_commit != experiment_commit:
            raise RerankerSelectionRunError(
                "experiment_commit_drift",
                "M11 Report belongs to another freeze commit.",
            )
        dataset_by_id = {
            case.case_id: case for case in inputs.dataset.cases
        }
        hybrid_by_id = {
            case.query.case_id: case
            for case in inputs.hybrid_report.cases
        }
        for candidate_config, candidate_report in zip(
            config.candidates,
            report.candidates,
            strict=True,
        ):
            runtime_directory = build_reranker_runtime_directory(
                self._paths.runtime_root,
                config=config,
                candidate=candidate_config,
            )
            manifest = load_reranker_runtime_manifest(
                runtime_directory
            )
            validate_reranker_runtime_manifest_identity(
                manifest,
                config=config,
                candidate=candidate_config,
            )
            verify_reranker_runtime_files(
                runtime_directory,
                manifest,
            )
            if (
                candidate_report.runtime.runtime_fingerprint
                != manifest.fingerprint
                or candidate_report.runtime.runtime_files_sha256
                != manifest.files_fingerprint
                or candidate_report.runtime.tokenizer_files_sha256
                != reranker_tokenizer_files_sha256(manifest)
            ):
                raise RerankerSelectionRunError(
                    "runtime_report_drift",
                    f"M11 Runtime drifted for "
                    f"{candidate_config.candidate_id}.",
                )
            all_cases = (
                *candidate_report.development.cases,
                *candidate_report.held_out.cases,
            )
            for case_report in all_cases:
                case_id = case_report.metrics.case_id
                dataset_case = dataset_by_id.get(case_id)
                hybrid_case = hybrid_by_id.get(case_id)
                if (
                    dataset_case is None
                    or hybrid_case is None
                    or evaluate_case(
                        dataset_case,
                        case_report.metrics.results,
                    )
                    != case_report.metrics
                ):
                    raise RerankerSelectionRunError(
                        "case_metric_drift",
                        f"M11 Case metrics drifted for {case_id}.",
                    )
                source_by_chunk = {
                    item.chunk_id: item
                    for item in hybrid_case.rrf.results
                }
                for trace in case_report.traces:
                    source = source_by_chunk.get(trace.chunk_id)
                    if (
                        source is None
                        or source.rank != trace.rrf_rank
                        or source.score != trace.rrf_score
                    ):
                        raise RerankerSelectionRunError(
                            "rrf_provenance_drift",
                            f"M11 RRF provenance drifted for "
                            f"{trace.chunk_id}.",
                        )

    def _verify_frozen_repository(
        self,
        experiment_commit: str,
    ) -> None:
        root = self._paths.repository_root.expanduser().resolve()
        head = _run_git(root, "rev-parse", "HEAD")
        if head != experiment_commit:
            raise RerankerSelectionRunError(
                "head_commit_mismatch",
                "Current HEAD does not match experiment_commit.",
            )
        status = _run_git(root, "status", "--porcelain")
        if status:
            raise RerankerSelectionRunError(
                "dirty_worktree",
                "Formal M11 run requires a clean worktree.",
            )
        for path in (
            self._paths.config_path,
            self._paths.hybrid_config_path,
            self._paths.hybrid_report_path,
            self._paths.corpus_path,
            self._paths.batch_report_path,
            self._paths.dataset_path,
        ):
            resolved = path.expanduser().resolve()
            try:
                relative = resolved.relative_to(root).as_posix()
            except ValueError as error:
                raise RerankerSelectionRunError(
                    "untracked_frozen_input",
                    "M11 frozen input escapes the repository.",
                ) from error
            _run_git(
                root,
                "ls-files",
                "--error-unmatch",
                relative,
            )


def _select_candidates(
    config: RerankerSelectionConfig,
    *,
    candidate_ids: tuple[str, ...],
) -> tuple[RerankerCandidateConfig, ...]:
    if not candidate_ids:
        return config.candidates
    if len(candidate_ids) != len(set(candidate_ids)):
        raise RerankerSelectionRunError(
            "duplicate_candidate",
            "Candidate IDs must be unique.",
        )
    by_id = {
        candidate.candidate_id: candidate
        for candidate in config.candidates
    }
    try:
        return tuple(by_id[item] for item in candidate_ids)
    except KeyError as error:
        raise RerankerSelectionRunError(
            "unknown_candidate",
            f"Unknown M11 candidate {error.args[0]!r}.",
        ) from error


def _build_runtime(
    config: RerankerSelectionConfig,
    candidate: RerankerCandidateConfig,
    runtime_directory: Path,
) -> OnnxRerankerRuntime:
    return OnnxRerankerRuntime(
        config=config,
        candidate=candidate,
        runtime_directory=runtime_directory,
    )


def _run_git(root: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ("git", "-C", str(root), *arguments),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip()
        raise RerankerSelectionRunError(
            "git_verification_failed",
            f"Git verification failed: {message}",
        )
    return completed.stdout.strip()


def _write_immutable(path: Path, payload: bytes) -> None:
    resolved = path.expanduser().resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    if resolved.exists():
        if resolved.read_bytes() != payload:
            raise RerankerSelectionRunError(
                "report_already_exists",
                "M11 Report exists with different bytes.",
            )
        return
    temporary = resolved.with_suffix(f"{resolved.suffix}.tmp")
    if temporary.exists():
        temporary.unlink()
    temporary.write_bytes(payload)
    temporary.replace(resolved)


def _source_span_identity(
    spans: Sequence[_SourceSpanLike],
) -> tuple[tuple[str, int, int, int, int], ...]:
    return tuple(
        (
            span.block_id,
            span.page_index,
            span.page_number,
            span.start_char,
            span.end_char,
        )
        for span in spans
    )
