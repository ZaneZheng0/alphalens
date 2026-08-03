"""Pinned dense-candidate configuration, ranking, and selection reports."""

import hashlib
import json
import math
import string
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Literal

import numpy as np
from alphalens_core.chunks import ChunkSet
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_eval.models import SHA256_PATTERN
from alphalens_eval.report import (
    AggregateRetrievalMetrics,
    CaseRetrievalMetrics,
    RetrievalMetricSlice,
    aggregate_case_metrics,
    build_metric_slices,
)
from alphalens_eval.retrieval import (
    RankedRetrievalResult,
    RetrievedSourceSpan,
)

GIT_COMMIT_PATTERN = r"^[0-9a-f]{40}$"
MODEL_REVISION_PATTERN = r"^[0-9a-f]{40}$"

SelectionStatus = Literal[
    "FOUNDATION_SELECTED_FOR_INDEXING",
    "NO_CANDIDATE_PASSED",
    "TIED_NO_SELECTION",
]
GateFailureReason = Literal[
    "HELD_OUT_RECALL_AT_10_BELOW_MINIMUM",
    "HELD_OUT_ZERO_HIT_CASES_ABOVE_MAXIMUM",
    "HELD_OUT_HARD_NEGATIVE_OUTRANK_RATE_ABOVE_MAXIMUM",
    "HELD_OUT_CHINESE_RECALL_AT_10_BELOW_MINIMUM",
    "RUNTIME_IDENTITY_NOT_VERIFIED",
    "INPUT_TRUNCATION_DETECTED",
]


class EmbeddingSelectionError(ValueError):
    """Raised when a candidate-selection artifact cannot be trusted."""


class EmbeddingSelectionIntegrityError(EmbeddingSelectionError):
    """Raised when canonical bytes or derived selection identities drift."""


class SelectionModel(BaseModel):
    """Base model for immutable strict M8 values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class SelectionDatasetIdentity(SelectionModel):
    dataset_id: str
    dataset_version: str
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)


class SelectionCorpusIdentity(SelectionModel):
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)


class SelectionDependencyVersions(SelectionModel):
    huggingface_hub: Literal["0.36.2"]
    numpy: Literal["2.5.1"]
    onnx: Literal["1.22.0"]
    onnxruntime: Literal["1.28.0"]
    optimum: Literal["2.1.0"]
    optimum_onnx: Literal["0.1.0"]
    sentence_transformers: Literal["5.6.1"]
    torch: Literal["2.13.0"]
    transformers: Literal["4.57.6"]


class SelectionRuntimeConfig(SelectionModel):
    backend: Literal["onnxruntime"]
    execution_provider: Literal["CPUExecutionProvider"]
    quantization: Literal["dynamic_qint8"]
    target_isa_profile: Literal["avx2"]
    per_channel: Literal[False]
    reduce_range: Literal[False]
    matmul_const_b_only: Literal[True]
    normalized: Literal[True]
    input_field: Literal["contextualized_content"]
    batch_size: Literal[4]
    length_bucketing: Literal["ascending_exact_token_count"]
    intra_op_threads: Literal[8]
    inter_op_threads: Literal[1]
    score_precision_decimals: Literal[8]
    top_k: Literal[10]


class SelectionBoundaryConfig(SelectionModel):
    production_approval_available: Literal[False]
    retrieval_quality_claimable: Literal[False]
    final_test_available: Literal[False]
    adversarial_split_available: Literal[False]
    product_retrieval_available: Literal[False]
    reranker_evaluated: Literal[False]


class EmbeddingSelectionCandidateConfig(SelectionModel):
    candidate_id: Literal["bge-m3", "qwen3-embedding-0.6b"]
    model_id: str = Field(min_length=3, max_length=200)
    model_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    tokenizer_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    dimensions: Literal[1024]
    max_length: Literal[1024]
    source_format: Literal[
        "official_onnx",
        "sentence_transformers_export",
    ]
    source_onnx_file: str | None
    pooling: Literal["sentence_embedding", "last_token"]
    query_instruction: str | None
    query_template: str = Field(min_length=3, max_length=500)
    tokenizer_fix_mistral_regex: bool

    @model_validator(mode="after")
    def validate_candidate(self) -> "EmbeddingSelectionCandidateConfig":
        if self.model_revision != self.tokenizer_revision:
            raise ValueError(
                "M8 model and tokenizer revisions must use the same snapshot"
            )
        if self.source_format == "official_onnx":
            if (
                self.source_onnx_file != "onnx/model.onnx"
                or self.pooling != "sentence_embedding"
                or self.query_instruction is not None
                or self.query_template != "{query}"
                or self.tokenizer_fix_mistral_regex
            ):
                raise ValueError("BGE official ONNX profile is inconsistent")
        else:
            if (
                self.source_onnx_file is not None
                or self.pooling != "last_token"
                or not self.query_instruction
                or not self.tokenizer_fix_mistral_regex
            ):
                raise ValueError("Qwen exported ONNX profile is inconsistent")
        fields = {
            field_name
            for _, field_name, _, _ in string.Formatter().parse(
                self.query_template
            )
            if field_name is not None
        }
        expected_fields = (
            {"query"}
            if self.query_instruction is None
            else {"instruction", "query"}
        )
        if fields != expected_fields:
            raise ValueError("query_template placeholders do not match its profile")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(_canonical_json_bytes(self)).hexdigest()

    def format_query(self, question: str) -> str:
        if not question:
            raise ValueError("embedding query cannot be empty")
        return self.query_template.format(
            instruction=self.query_instruction or "",
            query=question,
        )


class FoundationSelectionPolicy(SelectionModel):
    primary_metric: Literal["held_out_recall_at_10"]
    tie_breakers: tuple[
        Literal["held_out_ndcg_at_10"],
        Literal["held_out_mrr"],
        Literal["held_out_recall_at_5"],
        Literal["held_out_hard_negative_outrank_rate_ascending"],
    ]
    minimum_held_out_recall_at_10: float = Field(ge=0, le=1)
    maximum_held_out_zero_hit_case_count: int = Field(ge=0)
    maximum_held_out_hard_negative_outrank_rate: float = Field(ge=0, le=1)
    minimum_held_out_zh_recall_at_10: float = Field(ge=0, le=1)
    exact_tie_result: Literal["TIED_NO_SELECTION"]

    @model_validator(mode="after")
    def validate_tie_breakers(self) -> "FoundationSelectionPolicy":
        if self.tie_breakers != (
            "held_out_ndcg_at_10",
            "held_out_mrr",
            "held_out_recall_at_5",
            "held_out_hard_negative_outrank_rate_ascending",
        ):
            raise ValueError("M8 tie breakers must remain in pre-registered order")
        return self


class EmbeddingModelSelectionConfig(SelectionModel):
    schema_version: Literal["1.0"]
    config_version: Literal["embedding-model-selection-onnx-int8-v1"]
    purpose: Literal["FOUNDATION_MODEL_SELECTION"]
    dataset: SelectionDatasetIdentity
    corpus: SelectionCorpusIdentity
    dependencies: SelectionDependencyVersions
    runtime: SelectionRuntimeConfig
    candidates: tuple[EmbeddingSelectionCandidateConfig, ...] = Field(
        min_length=2,
        max_length=2,
    )
    selection_policy: FoundationSelectionPolicy
    boundaries: SelectionBoundaryConfig

    @model_validator(mode="after")
    def validate_config(self) -> "EmbeddingModelSelectionConfig":
        candidate_ids = [candidate.candidate_id for candidate in self.candidates]
        model_ids = [candidate.model_id for candidate in self.candidates]
        if candidate_ids != ["bge-m3", "qwen3-embedding-0.6b"]:
            raise ValueError("M8 candidates must remain in frozen canonical order")
        if len(model_ids) != len(set(model_ids)):
            raise ValueError("M8 candidate model IDs must be unique")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_embedding_selection_config_bytes(self)
        ).hexdigest()


class DenseCorpusRecord(SelectionModel):
    chunk_id: str
    parent_chunk_id: str
    document_id: str
    company_code: str
    page_number: int = Field(ge=1)
    section_path: tuple[str, ...] = Field(min_length=1)
    source_spans: tuple[RetrievedSourceSpan, ...] = Field(min_length=1)
    content_excerpt: str = Field(min_length=1, max_length=320)


class EmbeddingRuntimeIdentity(SelectionModel):
    candidate_id: str
    model_id: str
    model_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    tokenizer_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    candidate_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    runtime_fingerprint: str = Field(pattern=SHA256_PATTERN)
    execution_provider: Literal["CPUExecutionProvider"]
    quantization: Literal["dynamic_qint8"]
    onnx_model_sha256: str = Field(pattern=SHA256_PATTERN)
    onnx_model_size_bytes: int = Field(ge=1)
    onnx_data_sha256: str = Field(pattern=SHA256_PATTERN)
    onnx_data_size_bytes: int = Field(ge=1)
    tokenizer_files_sha256: str = Field(pattern=SHA256_PATTERN)
    runtime_identity_verified: Literal[True]


class EmbeddingRuntimeObservation(SelectionModel):
    document_count: int = Field(ge=1)
    child_count: int = Field(ge=1)
    maximum_document_tokens: int = Field(ge=1)
    maximum_query_tokens: int = Field(ge=1)
    truncated_input_count: Literal[0]
    embedding_seconds: float = Field(ge=0)
    query_embedding_seconds: float = Field(ge=0)
    retrieval_seconds: float = Field(ge=0)
    contexts_per_second: float = Field(gt=0)
    cache_created_document_count: int = Field(ge=0)
    cache_reused_document_count: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_observation(self) -> "EmbeddingRuntimeObservation":
        if (
            self.cache_created_document_count
            + self.cache_reused_document_count
            != self.document_count
        ):
            raise ValueError("runtime cache counts must match document_count")
        for value in (
            self.embedding_seconds,
            self.query_embedding_seconds,
            self.retrieval_seconds,
            self.contexts_per_second,
        ):
            if not math.isfinite(value):
                raise ValueError("runtime observations must be finite")
        return self


class CandidateSplitEvaluation(SelectionModel):
    split: Literal["development", "held_out"]
    metrics: AggregateRetrievalMetrics
    slices: tuple[RetrievalMetricSlice, ...]
    cases: tuple[CaseRetrievalMetrics, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_split(self) -> "CandidateSplitEvaluation":
        if self.metrics != aggregate_case_metrics(self.cases):
            raise ValueError("candidate split metrics do not match cases")
        if self.slices != build_metric_slices(self.cases):
            raise ValueError("candidate split slices do not match cases")
        return self


class FoundationGateResult(SelectionModel):
    passed: bool
    held_out_chinese_recall_at_10: float = Field(ge=0, le=1)
    failure_reasons: tuple[GateFailureReason, ...]

    @model_validator(mode="after")
    def validate_gate(self) -> "FoundationGateResult":
        if self.passed == bool(self.failure_reasons):
            raise ValueError("gate pass state conflicts with failure reasons")
        return self


class EmbeddingCandidateEvaluation(SelectionModel):
    candidate_id: str
    model_id: str
    model_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    tokenizer_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    candidate_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    runtime: EmbeddingRuntimeIdentity
    observation: EmbeddingRuntimeObservation
    development: CandidateSplitEvaluation
    held_out: CandidateSplitEvaluation
    gate: FoundationGateResult

    @model_validator(mode="after")
    def validate_candidate_result(self) -> "EmbeddingCandidateEvaluation":
        if self.development.split != "development":
            raise ValueError("candidate development result has the wrong split")
        if self.held_out.split != "held_out":
            raise ValueError("candidate held-out result has the wrong split")
        if (
            self.runtime.candidate_id != self.candidate_id
            or self.runtime.model_id != self.model_id
            or self.runtime.model_revision != self.model_revision
            or self.runtime.tokenizer_revision != self.tokenizer_revision
            or self.runtime.candidate_config_fingerprint
            != self.candidate_config_fingerprint
        ):
            raise ValueError("candidate result conflicts with runtime identity")
        return self


class EmbeddingSelectionDecision(SelectionModel):
    status: SelectionStatus
    selected_candidate_id: str | None
    passing_candidate_ids: tuple[str, ...]
    ordered_candidate_ids: tuple[str, ...]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    rationale: str = Field(min_length=20, max_length=800)

    @model_validator(mode="after")
    def validate_decision(self) -> "EmbeddingSelectionDecision":
        if len(self.passing_candidate_ids) != len(
            set(self.passing_candidate_ids)
        ):
            raise ValueError("passing candidate IDs must be unique")
        if len(self.ordered_candidate_ids) != len(
            set(self.ordered_candidate_ids)
        ):
            raise ValueError("ordered candidate IDs must be unique")
        if not set(self.passing_candidate_ids).issubset(
            self.ordered_candidate_ids
        ):
            raise ValueError(
                "passing candidates must belong to ordered candidates"
            )
        if self.status == "FOUNDATION_SELECTED_FOR_INDEXING":
            if (
                self.selected_candidate_id is None
                or self.selected_candidate_id not in self.passing_candidate_ids
            ):
                raise ValueError("selected decision must reference a passing candidate")
        elif self.selected_candidate_id is not None:
            raise ValueError(
                "no-selection decision cannot contain a selected candidate"
            )
        if (
            self.status == "NO_CANDIDATE_PASSED"
            and self.passing_candidate_ids
        ):
            raise ValueError(
                "no-candidate decision cannot contain passing candidates"
            )
        if (
            self.status == "TIED_NO_SELECTION"
            and len(self.passing_candidate_ids) < 2
        ):
            raise ValueError(
                "tie decision requires at least two passing candidates"
            )
        return self


class EmbeddingModelSelectionReport(SelectionModel):
    schema_version: Literal["1.0"]
    report_id: Literal["embedding_model_selection_foundation"]
    report_version: Literal["embedding_model_selection_foundation_v1"]
    run_id: str = Field(pattern=SHA256_PATTERN)
    executed_on: date
    experiment_commit: str = Field(pattern=GIT_COMMIT_PATTERN)
    config_version: str
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    dataset: SelectionDatasetIdentity
    corpus: SelectionCorpusIdentity
    lexical_reference_run_id: str = Field(pattern=SHA256_PATTERN)
    candidates: tuple[EmbeddingCandidateEvaluation, ...] = Field(
        min_length=2,
        max_length=2,
    )
    decision: EmbeddingSelectionDecision
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    final_test_available: Literal[False]
    adversarial_split_available: Literal[False]
    product_retrieval_available: Literal[False]
    reranker_evaluated: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_report(self) -> "EmbeddingModelSelectionReport":
        candidate_ids = tuple(candidate.candidate_id for candidate in self.candidates)
        if candidate_ids != ("bge-m3", "qwen3-embedding-0.6b"):
            raise ValueError(
                "candidate reports must use the frozen canonical order"
            )
        if self.decision.ordered_candidate_ids != candidate_ids:
            raise ValueError(
                "selection decision candidate order conflicts with reports"
            )
        if self.decision != select_foundation_candidate(self.candidates):
            raise ValueError(
                "selection decision does not match candidate gate results"
            )
        expected_run_id = build_embedding_selection_run_id(
            experiment_commit=self.experiment_commit,
            config_fingerprint=self.config_fingerprint,
            dataset_fingerprint=self.dataset.dataset_fingerprint,
            corpus_fingerprint=self.corpus.corpus_fingerprint,
            lexical_reference_run_id=self.lexical_reference_run_id,
            candidates=self.candidates,
        )
        if self.run_id != expected_run_id:
            raise ValueError("embedding selection run_id does not match results")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_embedding_selection_report_bytes(self)
        ).hexdigest()


def load_embedding_selection_config(
    path: Path,
) -> EmbeddingModelSelectionConfig:
    return _load_bytes(
        path,
        label="embedding model selection config",
        parser=parse_embedding_selection_config_bytes,
    )


def parse_embedding_selection_config_bytes(
    payload: bytes,
) -> EmbeddingModelSelectionConfig:
    return _parse_canonical_json_model(
        payload,
        EmbeddingModelSelectionConfig,
        "embedding model selection config",
        canonical_embedding_selection_config_bytes,
    )


def canonical_embedding_selection_config_bytes(
    config: EmbeddingModelSelectionConfig,
) -> bytes:
    return _canonical_pretty_json_bytes(config)


def load_embedding_selection_report(
    path: Path,
) -> EmbeddingModelSelectionReport:
    return _load_bytes(
        path,
        label="embedding model selection report",
        parser=parse_embedding_selection_report_bytes,
    )


def parse_embedding_selection_report_bytes(
    payload: bytes,
) -> EmbeddingModelSelectionReport:
    return _parse_canonical_json_model(
        payload,
        EmbeddingModelSelectionReport,
        "embedding model selection report",
        canonical_embedding_selection_report_bytes,
    )


def canonical_embedding_selection_report_bytes(
    report: EmbeddingModelSelectionReport,
) -> bytes:
    return _canonical_pretty_json_bytes(report)


def build_dense_corpus_records(
    chunk_sets: Mapping[str, ChunkSet],
    *,
    company_codes: Mapping[str, str],
) -> tuple[DenseCorpusRecord, ...]:
    if set(chunk_sets) != set(company_codes):
        raise ValueError("ChunkSet and company-code identities must match")
    records: list[DenseCorpusRecord] = []
    for document_id in sorted(chunk_sets):
        chunk_set = chunk_sets[document_id]
        if chunk_set.document_id != document_id:
            raise ValueError("ChunkSet mapping key conflicts with document_id")
        for child in chunk_set.children:
            text = f"{child.context_prefix}\n{child.content}"
            records.append(
                DenseCorpusRecord(
                    chunk_id=child.chunk_id,
                    parent_chunk_id=child.parent_chunk_id,
                    document_id=document_id,
                    company_code=company_codes[document_id],
                    page_number=child.page_number,
                    section_path=child.section_path,
                    source_spans=tuple(
                        RetrievedSourceSpan(
                            block_id=span.block_id,
                            page_index=span.page_index,
                            page_number=span.page_number,
                            start_char=span.start_char,
                            end_char=span.end_char,
                        )
                        for span in child.source_spans
                    ),
                    content_excerpt=_content_excerpt(text),
                )
            )
    return tuple(records)


def rank_dense_results(
    *,
    query_vector: np.ndarray,
    corpus_vectors: np.ndarray,
    records: tuple[DenseCorpusRecord, ...],
    company_codes: Sequence[str],
    top_k: int,
    score_precision_decimals: int,
) -> tuple[RankedRetrievalResult, ...]:
    if query_vector.shape != (corpus_vectors.shape[1],):
        raise ValueError("query vector dimension conflicts with corpus vectors")
    if corpus_vectors.shape[0] != len(records):
        raise ValueError("corpus vector count conflicts with records")
    if not np.isfinite(query_vector).all() or not np.isfinite(corpus_vectors).all():
        raise ValueError("dense vectors must be finite")
    query_norm = float(np.linalg.norm(query_vector))
    if not math.isclose(query_norm, 1.0, rel_tol=0, abs_tol=2e-5):
        raise ValueError("query vector must be L2 normalized")

    allowed = set(company_codes)
    selected_indices = [
        index
        for index, record in enumerate(records)
        if record.company_code in allowed
    ]
    if not selected_indices:
        return ()
    selected_matrix = corpus_vectors[selected_indices]
    scores = selected_matrix @ query_vector
    ranked = sorted(
        (
            (
                round(float(score), score_precision_decimals),
                records[selected_indices[offset]],
            )
            for offset, score in enumerate(scores)
        ),
        key=lambda item: (-item[0], item[1].chunk_id),
    )[:top_k]
    return tuple(
        RankedRetrievalResult(
            rank=rank,
            score=score,
            chunk_id=record.chunk_id,
            parent_chunk_id=record.parent_chunk_id,
            document_id=record.document_id,
            company_code=record.company_code,
            page_number=record.page_number,
            section_path=record.section_path,
            source_spans=record.source_spans,
            content_excerpt=record.content_excerpt,
        )
        for rank, (score, record) in enumerate(ranked, start=1)
    )


def build_candidate_split_evaluation(
    *,
    split: Literal["development", "held_out"],
    cases: tuple[CaseRetrievalMetrics, ...],
) -> CandidateSplitEvaluation:
    return CandidateSplitEvaluation(
        split=split,
        metrics=aggregate_case_metrics(cases),
        slices=build_metric_slices(cases),
        cases=cases,
    )


def evaluate_foundation_gate(
    *,
    policy: FoundationSelectionPolicy,
    held_out: CandidateSplitEvaluation,
    runtime_identity_verified: bool,
    truncated_input_count: int,
) -> FoundationGateResult:
    chinese_slice = next(
        (
            item.metrics
            for item in held_out.slices
            if item.dimension == "language" and item.value == "zh-CN"
        ),
        None,
    )
    if chinese_slice is None:
        raise ValueError("held-out result is missing the Chinese language slice")
    hard_negative_rate = held_out.metrics.hard_negative_outrank_rate
    failures: list[GateFailureReason] = []
    if held_out.metrics.recall_at_10 < policy.minimum_held_out_recall_at_10:
        failures.append("HELD_OUT_RECALL_AT_10_BELOW_MINIMUM")
    if (
        held_out.metrics.zero_hit_case_count
        > policy.maximum_held_out_zero_hit_case_count
    ):
        failures.append("HELD_OUT_ZERO_HIT_CASES_ABOVE_MAXIMUM")
    if (
        hard_negative_rate is None
        or hard_negative_rate
        > policy.maximum_held_out_hard_negative_outrank_rate
    ):
        failures.append(
            "HELD_OUT_HARD_NEGATIVE_OUTRANK_RATE_ABOVE_MAXIMUM"
        )
    if (
        chinese_slice.recall_at_10
        < policy.minimum_held_out_zh_recall_at_10
    ):
        failures.append("HELD_OUT_CHINESE_RECALL_AT_10_BELOW_MINIMUM")
    if not runtime_identity_verified:
        failures.append("RUNTIME_IDENTITY_NOT_VERIFIED")
    if truncated_input_count:
        failures.append("INPUT_TRUNCATION_DETECTED")
    return FoundationGateResult(
        passed=not failures,
        held_out_chinese_recall_at_10=chinese_slice.recall_at_10,
        failure_reasons=tuple(failures),
    )


def select_foundation_candidate(
    candidates: tuple[EmbeddingCandidateEvaluation, ...],
) -> EmbeddingSelectionDecision:
    passing = tuple(
        candidate for candidate in candidates if candidate.gate.passed
    )
    passing_ids = tuple(candidate.candidate_id for candidate in passing)
    ordered_ids = tuple(candidate.candidate_id for candidate in candidates)
    if not passing:
        return EmbeddingSelectionDecision(
            status="NO_CANDIDATE_PASSED",
            selected_candidate_id=None,
            passing_candidate_ids=(),
            ordered_candidate_ids=ordered_ids,
            production_approved=False,
            retrieval_quality_claimable=False,
            rationale=(
                "No candidate satisfied every pre-registered held-out "
                "foundation gate."
            ),
        )
    scored = [
        (_selection_key(candidate), candidate)
        for candidate in passing
    ]
    best_key = max(key for key, _ in scored)
    winners = [
        candidate for key, candidate in scored if key == best_key
    ]
    if len(winners) != 1:
        return EmbeddingSelectionDecision(
            status="TIED_NO_SELECTION",
            selected_candidate_id=None,
            passing_candidate_ids=passing_ids,
            ordered_candidate_ids=ordered_ids,
            production_approved=False,
            retrieval_quality_claimable=False,
            rationale=(
                "Passing candidates tied on every pre-registered selection "
                "metric; candidate ID order was not used as a tie breaker."
            ),
        )
    winner = winners[0]
    return EmbeddingSelectionDecision(
        status="FOUNDATION_SELECTED_FOR_INDEXING",
        selected_candidate_id=winner.candidate_id,
        passing_candidate_ids=passing_ids,
        ordered_candidate_ids=ordered_ids,
        production_approved=False,
        retrieval_quality_claimable=False,
        rationale=(
            "The selected foundation candidate passed every held-out gate "
            "and won by the pre-registered metric ordering."
        ),
    )


def build_embedding_selection_run_id(
    *,
    experiment_commit: str,
    config_fingerprint: str,
    dataset_fingerprint: str,
    corpus_fingerprint: str,
    lexical_reference_run_id: str,
    candidates: tuple[EmbeddingCandidateEvaluation, ...],
) -> str:
    payload = {
        "candidates": [
            {
                "candidate_id": candidate.candidate_id,
                "observation": {
                    "child_count": candidate.observation.child_count,
                    "document_count": (
                        candidate.observation.document_count
                    ),
                    "maximum_document_tokens": (
                        candidate.observation.maximum_document_tokens
                    ),
                    "maximum_query_tokens": (
                        candidate.observation.maximum_query_tokens
                    ),
                    "truncated_input_count": (
                        candidate.observation.truncated_input_count
                    ),
                },
                "runtime_fingerprint": candidate.runtime.runtime_fingerprint,
                "splits": [
                    {
                        "cases": [
                            {
                                "case_id": case.case_id,
                                "ranked": [
                                    {
                                        "chunk_id": result.chunk_id,
                                        "rank": result.rank,
                                        "score": result.score,
                                    }
                                    for result in case.results
                                ],
                            }
                            for case in split_result.cases
                        ],
                        "split": split_result.split,
                    }
                    for split_result in (
                        candidate.development,
                        candidate.held_out,
                    )
                ],
            }
            for candidate in candidates
        ],
        "config_fingerprint": config_fingerprint,
        "corpus_fingerprint": corpus_fingerprint,
        "dataset_fingerprint": dataset_fingerprint,
        "experiment_commit": experiment_commit,
        "lexical_reference_run_id": lexical_reference_run_id,
    }
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def validate_embedding_selection_report_config(
    report: EmbeddingModelSelectionReport,
    config: EmbeddingModelSelectionConfig,
) -> None:
    """Cross-check a canonical report against the exact frozen M8 config."""

    if (
        report.config_version != config.config_version
        or report.config_fingerprint != config.fingerprint
        or report.dataset != config.dataset
        or report.corpus != config.corpus
        or report.production_approved
        or report.retrieval_quality_claimable
        or report.final_test_available
        or report.adversarial_split_available
        or report.product_retrieval_available
        or report.reranker_evaluated
    ):
        raise EmbeddingSelectionIntegrityError(
            "Embedding selection report conflicts with frozen config "
            "identity or capability boundaries."
        )
    for candidate_config, candidate_report in zip(
        config.candidates,
        report.candidates,
        strict=True,
    ):
        if (
            candidate_report.candidate_id
            != candidate_config.candidate_id
            or candidate_report.model_id != candidate_config.model_id
            or candidate_report.model_revision
            != candidate_config.model_revision
            or candidate_report.tokenizer_revision
            != candidate_config.tokenizer_revision
            or candidate_report.candidate_config_fingerprint
            != candidate_config.fingerprint
            or candidate_report.runtime.execution_provider
            != config.runtime.execution_provider
            or candidate_report.runtime.quantization
            != config.runtime.quantization
            or candidate_report.observation.truncated_input_count != 0
        ):
            raise EmbeddingSelectionIntegrityError(
                f"Candidate report conflicts for "
                f"{candidate_config.candidate_id}."
            )
        expected_gate = evaluate_foundation_gate(
            policy=config.selection_policy,
            held_out=candidate_report.held_out,
            runtime_identity_verified=(
                candidate_report.runtime.runtime_identity_verified
            ),
            truncated_input_count=(
                candidate_report.observation.truncated_input_count
            ),
        )
        if candidate_report.gate != expected_gate:
            raise EmbeddingSelectionIntegrityError(
                f"Candidate gate drifted for "
                f"{candidate_config.candidate_id}."
            )
    if report.decision != select_foundation_candidate(report.candidates):
        raise EmbeddingSelectionIntegrityError(
            "Embedding selection decision drifted from candidate results."
        )


def _selection_key(
    candidate: EmbeddingCandidateEvaluation,
) -> tuple[float, float, float, float, float]:
    metrics = candidate.held_out.metrics
    hard_negative_rate = metrics.hard_negative_outrank_rate
    if hard_negative_rate is None:
        raise ValueError("candidate held-out result lacks Hard Negative metrics")
    return (
        metrics.recall_at_10,
        metrics.ndcg_at_10,
        metrics.mrr,
        metrics.recall_at_5,
        -hard_negative_rate,
    )


def _load_bytes[ModelT: BaseModel](
    path: Path,
    *,
    label: str,
    parser: Callable[[bytes], ModelT],
) -> ModelT:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise EmbeddingSelectionError(
            f"{label.title()} {resolved} does not exist."
        )
    try:
        payload = resolved.read_bytes()
    except OSError as error:
        raise EmbeddingSelectionError(
            f"{label.title()} {resolved} cannot be read."
        ) from error
    return parser(payload)


def _parse_canonical_json_model[ModelT: BaseModel](
    payload: bytes,
    model_type: type[ModelT],
    label: str,
    serializer: Callable[[ModelT], bytes],
) -> ModelT:
    try:
        model = model_type.model_validate_json(payload)
    except ValidationError as error:
        raise EmbeddingSelectionIntegrityError(
            f"{label.title()} does not satisfy schema 1.0."
        ) from error
    expected = serializer(model)
    if expected != payload:
        raise EmbeddingSelectionIntegrityError(
            f"{label.title()} bytes are valid JSON but are not canonical."
        )
    return model


def _canonical_json_bytes(model: BaseModel) -> bytes:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def _canonical_pretty_json_bytes(model: BaseModel) -> bytes:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def _content_excerpt(text: str) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= 320:
        return normalized
    return f"{normalized[:319]}…"
