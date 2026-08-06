"""Execute M22 final-corpus BM25, Dense, and RRF retrieval evaluation."""

from __future__ import annotations

import math
import re
import subprocess
from collections import OrderedDict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from time import perf_counter
from typing import Literal, Protocol

import numpy as np
from alphalens_core.chunks import ChildChunk
from alphalens_core.final_corpus import (
    FinalCorpusIntegrityError,
    FinalCorpusManifest,
    parse_final_corpus_manifest_bytes,
    validate_final_corpus_manifest,
)
from alphalens_core.indexing import (
    IndexConfig,
    SearchHit,
    SearchIndexBackend,
    SearchQueryFilters,
    SearchResultPage,
)
from alphalens_eval import (
    EmbeddingModelSelectionConfig,
    EmbeddingSelectionCandidateConfig,
    FinalEmbeddingCorpusManifest,
    FinalGoldCase,
    FinalGoldDataset,
    FinalHoldbackManifest,
    FinalIndexReport,
    FinalQwenEmbeddingConfig,
    FinalRetrievalCaseResult,
    FinalRetrievalConfig,
    FinalRetrievalHit,
    FinalRetrievalReport,
    FinalRetrievalRunScope,
    FinalStrategyCaseResult,
    QwenFoundationEmbeddingConfig,
    aggregate_final_strategy,
    build_final_case_selection_fingerprint,
    canonical_final_retrieval_report_bytes,
    evaluate_final_ranking,
    expected_final_index_mapping_meta,
    fuse_final_rrf,
    load_embedding_selection_config,
    load_embedding_selection_report,
    load_final_embedding_config,
    load_final_embedding_manifest,
    load_final_index_report,
    load_final_retrieval_report,
    load_foundation_embedding_config,
    parse_final_gold_dataset_bytes,
    parse_final_holdback_bytes,
    validate_embedding_selection_report_config,
    validate_final_dataset_against_corpus,
    validate_final_embedding_config,
    validate_final_embedding_manifest,
    validate_final_index_report,
    validate_foundation_embedding_config,
)
from pydantic import BaseModel, ConfigDict

from alphalens_worker.final_index import FinalIndexBuildError, load_final_chunk_set
from alphalens_worker.model_eval.models import (
    CandidateRuntimeManifest,
    ModelRuntimeIntegrityError,
    build_candidate_runtime_directory,
    parse_candidate_runtime_manifest_bytes,
    validate_candidate_runtime_manifest_identity,
    verify_runtime_files,
)
from alphalens_worker.model_eval.runtime import OnnxEmbeddingRuntime

_GIT_SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")
_CASE_IDENTIFIER_SUFFIX = re.compile(
    r"(?:\s*编号\s+final_[a-z0-9_]+。?|\s+Case\s+final_[a-z0-9_]+\.)\s*$",
    re.IGNORECASE,
)


class FinalRetrievalRunError(RuntimeError):
    """Fail-closed M22 retrieval execution error with a stable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class FinalQueryEncoder(Protocol):
    def encode(self, texts: Sequence[str]) -> tuple[np.ndarray, tuple[int, ...]]: ...


class FinalHitResolver(Protocol):
    def resolve(
        self,
        page: SearchResultPage,
        *,
        filters: SearchQueryFilters,
        score_precision_decimals: int,
    ) -> tuple[FinalRetrievalHit, ...]: ...


@dataclass(frozen=True)
class FinalRetrievalPaths:
    repository_root: Path
    retrieval_config_path: Path
    output_path: Path
    selection_config_path: Path
    selection_report_path: Path
    foundation_embedding_config_path: Path
    final_embedding_config_path: Path
    final_embedding_manifest_path: Path
    final_index_report_path: Path
    final_corpus_path: Path
    final_dataset_path: Path
    final_holdback_path: Path
    runtime_root: Path
    raw_root: Path


class FinalRetrievalRunResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["STORED", "ALREADY_PRESENT", "EXECUTED_NOT_STORED"]
    report: FinalRetrievalReport
    output_path: Path


@dataclass(frozen=True)
class _RuntimeOwners:
    selection_config: EmbeddingModelSelectionConfig
    candidate: EmbeddingSelectionCandidateConfig
    runtime_directory: Path
    runtime_manifest: CandidateRuntimeManifest
    foundation_config: QwenFoundationEmbeddingConfig
    final_config: FinalQwenEmbeddingConfig


@dataclass(frozen=True)
class _FrozenInputs:
    corpus: FinalCorpusManifest
    dataset: FinalGoldDataset
    holdback: FinalHoldbackManifest
    embedding_manifest: FinalEmbeddingCorpusManifest
    index_report: FinalIndexReport
    runtime: _RuntimeOwners


class FinalRetrievalCaseExecutor:
    """Run selected final Cases against one verified Alias."""

    def __init__(
        self,
        *,
        config: FinalRetrievalConfig,
        embedding_config: QwenFoundationEmbeddingConfig,
        encoder: FinalQueryEncoder,
        search_backend: SearchIndexBackend,
        hit_resolver: FinalHitResolver,
    ) -> None:
        self._config = config
        self._embedding_config = embedding_config
        self._encoder = encoder
        self._search_backend = search_backend
        self._hit_resolver = hit_resolver

    def execute(
        self,
        cases: Sequence[FinalGoldCase],
    ) -> tuple[FinalRetrievalCaseResult, ...]:
        results: list[FinalRetrievalCaseResult] = []
        for case in cases:
            if not case.required_evidence:
                raise FinalRetrievalRunError(
                    "final_retrieval_case_ineligible",
                    f"Retrieval Case {case.case_id} has no required Evidence.",
                )
            query = normalize_final_retrieval_query(case.question)
            formatted_query = self._embedding_config.format_query(query)
            embedding_started = perf_counter()
            vectors, token_counts = self._encoder.encode((formatted_query,))
            embedding_milliseconds = (perf_counter() - embedding_started) * 1_000
            if vectors.shape != (1, self._config.dense.dimensions):
                raise FinalRetrievalRunError(
                    "final_retrieval_query_shape_conflict",
                    f"Query vector shape drifted for {case.case_id}.",
                )
            if len(token_counts) != 1 or not 1 <= token_counts[0] <= 1_024:
                raise FinalRetrievalRunError(
                    "final_retrieval_query_token_conflict",
                    f"Query token count drifted for {case.case_id}.",
                )
            vector = np.asarray(vectors[0], dtype=np.float32)
            if not np.isfinite(vector).all() or not math.isclose(
                float(np.linalg.norm(vector)),
                1,
                rel_tol=0,
                abs_tol=2e-5,
            ):
                raise FinalRetrievalRunError(
                    "final_retrieval_query_vector_invalid",
                    f"Query vector is invalid for {case.case_id}.",
                )
            filters = SearchQueryFilters(
                company_codes=case.company_codes,
                published_to=case.as_of.isoformat() if case.as_of else None,
            )
            bm25_started = perf_counter()
            bm25_page = self._search_backend.search_bm25(
                index_name=self._config.alias_name,
                query=query,
                filters=filters,
                fields=self._config.bm25.fields,
                top_k=self._config.bm25.top_k,
            )
            bm25_wall = (perf_counter() - bm25_started) * 1_000
            bm25_hits = self._hit_resolver.resolve(
                bm25_page,
                filters=filters,
                score_precision_decimals=self._config.bm25.score_precision_decimals,
            )
            dense_started = perf_counter()
            dense_page = self._search_backend.search_dense(
                index_name=self._config.alias_name,
                query_vector=tuple(float(value) for value in vector),
                filters=filters,
                vector_field=self._config.dense.vector_field,
                top_k=self._config.dense.top_k,
                num_candidates=self._config.dense.num_candidates,
            )
            dense_wall = (perf_counter() - dense_started) * 1_000
            dense_hits = self._hit_resolver.resolve(
                dense_page,
                filters=filters,
                score_precision_decimals=self._config.dense.score_precision_decimals,
            )
            rrf_started = perf_counter()
            rrf_hits = fuse_final_rrf(
                bm25_results=bm25_hits,
                dense_results=dense_hits,
                rank_constant=self._config.rrf.rank_constant,
                top_k=self._config.rrf.top_k,
            )
            rrf_wall = (perf_counter() - rrf_started) * 1_000
            results.append(
                FinalRetrievalCaseResult(
                    case_id=case.case_id,
                    category=case.category,
                    split=case.split,
                    language=case.language,
                    question=case.question,
                    company_codes=case.company_codes,
                    required_evidence_ids=tuple(
                        value.evidence_id for value in case.required_evidence
                    ),
                    hard_negative_ids=tuple(
                        value.negative_id for value in case.hard_negatives
                    ),
                    query_token_count=token_counts[0],
                    query_embedding_milliseconds=round(embedding_milliseconds, 6),
                    bm25=FinalStrategyCaseResult(
                        strategy="bm25",
                        engine_took_milliseconds=bm25_page.took_milliseconds,
                        wall_milliseconds=round(bm25_wall, 6),
                        results=bm25_hits,
                        metrics=evaluate_final_ranking(
                            required_evidence=case.required_evidence,
                            hard_negatives=case.hard_negatives,
                            results=bm25_hits,
                        ),
                    ),
                    dense=FinalStrategyCaseResult(
                        strategy="dense",
                        engine_took_milliseconds=dense_page.took_milliseconds,
                        wall_milliseconds=round(dense_wall, 6),
                        results=dense_hits,
                        metrics=evaluate_final_ranking(
                            required_evidence=case.required_evidence,
                            hard_negatives=case.hard_negatives,
                            results=dense_hits,
                        ),
                    ),
                    rrf=FinalStrategyCaseResult(
                        strategy="rrf",
                        engine_took_milliseconds=0,
                        wall_milliseconds=round(rrf_wall, 6),
                        results=rrf_hits,
                        metrics=evaluate_final_ranking(
                            required_evidence=case.required_evidence,
                            hard_negatives=case.hard_negatives,
                            results=rrf_hits,
                        ),
                    ),
                )
            )
        return tuple(results)


class FinalCorpusHitResolver:
    """Revalidate Elasticsearch hits against immutable final ChunkSets."""

    def __init__(
        self,
        *,
        corpus: FinalCorpusManifest,
        raw_root: Path,
        embedding_config_fingerprint: str,
        index_config_fingerprint: str,
    ) -> None:
        self._documents = {value.document_id: value for value in corpus.documents}
        self._raw_root = raw_root
        self._embedding_config_fingerprint = embedding_config_fingerprint
        self._index_config_fingerprint = index_config_fingerprint
        self._child_cache: OrderedDict[str, Mapping[str, ChildChunk]] = OrderedDict()

    def resolve(
        self,
        page: SearchResultPage,
        *,
        filters: SearchQueryFilters,
        score_precision_decimals: int,
    ) -> tuple[FinalRetrievalHit, ...]:
        if len(page.hits) > 30:
            raise FinalRetrievalRunError(
                "final_retrieval_top_k_conflict",
                "Elasticsearch returned more than 30 final retrieval hits.",
            )
        resolved: list[FinalRetrievalHit] = []
        for rank, hit in enumerate(page.hits, start=1):
            self._validate_filter_scope(hit, filters=filters)
            document = self._documents.get(hit.document_id)
            if document is None:
                raise FinalRetrievalRunError(
                    "final_retrieval_unknown_document",
                    f"Search hit references unknown document {hit.document_id}.",
                )
            child = self._children(document.document_id).get(hit.chunk_id)
            if child is None:
                raise FinalRetrievalRunError(
                    "final_retrieval_unknown_child",
                    f"Search hit references unknown Child {hit.chunk_id}.",
                )
            if (
                hit.company_code != document.company_code
                or hit.document_type != document.document_type
                or hit.published_date != document.filing_date.isoformat()
                or hit.chunk_set_hash != document.chunk_set_sha256
                or hit.embedding_config_fingerprint
                != self._embedding_config_fingerprint
                or hit.index_config_fingerprint != self._index_config_fingerprint
                or hit.parent_chunk_id != child.parent_chunk_id
                or hit.section_path != child.section_path
                or hit.page_number != child.page_number
                or hit.content != child.content
                or hit.contextualized_content
                != f"{child.context_prefix}\n{child.content}"
                or hit.content_hash != child.content_hash
                or hit.contextualized_content_hash
                != child.contextualized_content_hash
                or hit.source_block_ids != child.source_block_ids
            ):
                raise FinalRetrievalRunError(
                    "final_retrieval_hit_identity_conflict",
                    f"Search hit identity drifted for {hit.chunk_id}.",
                )
            excerpt = " ".join(hit.content.split())[:320]
            resolved.append(
                FinalRetrievalHit(
                    rank=rank,
                    score=round(hit.score, score_precision_decimals),
                    chunk_id=hit.chunk_id,
                    parent_chunk_id=hit.parent_chunk_id,
                    document_id=hit.document_id,
                    company_code=hit.company_code,
                    page_number=hit.page_number,
                    source_block_ids=hit.source_block_ids,
                    content_excerpt=excerpt,
                )
            )
        return tuple(resolved)

    def _children(self, document_id: str) -> Mapping[str, ChildChunk]:
        cached = self._child_cache.pop(document_id, None)
        if cached is not None:
            self._child_cache[document_id] = cached
            return cached
        document = self._documents[document_id]
        try:
            chunk_set = load_final_chunk_set(
                raw_root=self._raw_root,
                document=document,
            )
        except FinalIndexBuildError as error:
            raise FinalRetrievalRunError(error.code, error.message) from error
        children = {value.chunk_id: value for value in chunk_set.children}
        self._child_cache[document_id] = children
        if len(self._child_cache) > 8:
            self._child_cache.popitem(last=False)
        return children

    @staticmethod
    def _validate_filter_scope(hit: SearchHit, *, filters: SearchQueryFilters) -> None:
        if hit.company_code not in filters.company_codes:
            raise FinalRetrievalRunError(
                "final_retrieval_company_filter_leak",
                f"Search hit {hit.chunk_id} escaped the company filter.",
            )
        if filters.document_ids and hit.document_id not in filters.document_ids:
            raise FinalRetrievalRunError(
                "final_retrieval_document_filter_leak",
                f"Search hit {hit.chunk_id} escaped the document filter.",
            )
        if filters.document_types and hit.document_type not in filters.document_types:
            raise FinalRetrievalRunError(
                "final_retrieval_type_filter_leak",
                f"Search hit {hit.chunk_id} escaped the document-type filter.",
            )
        if filters.published_from and hit.published_date < filters.published_from:
            raise FinalRetrievalRunError(
                "final_retrieval_date_filter_leak",
                f"Search hit {hit.chunk_id} escaped the lower date filter.",
            )
        if filters.published_to and hit.published_date > filters.published_to:
            raise FinalRetrievalRunError(
                "final_retrieval_future_leak",
                f"Search hit {hit.chunk_id} escaped the As-Of filter.",
            )


class FinalRetrievalService:
    """Load frozen M21 identities and materialize one immutable M22 report."""

    def __init__(
        self,
        *,
        paths: FinalRetrievalPaths,
        index_config: IndexConfig,
        search_backend: SearchIndexBackend,
    ) -> None:
        self._paths = paths
        self._index_config = index_config
        self._search_backend = search_backend

    def run(
        self,
        config: FinalRetrievalConfig,
        *,
        scope: FinalRetrievalRunScope,
        git_commit: str,
        executed_on: date,
        thresholds_frozen_before_final: bool,
        write: bool,
    ) -> FinalRetrievalRunResult:
        if (scope == "final") != thresholds_frozen_before_final:
            raise FinalRetrievalRunError(
                "final_retrieval_threshold_freeze_conflict",
                "Only the atomic final holdback run may set the threshold-freeze flag.",
            )
        self._verify_git_state(git_commit, require_clean=scope == "final")
        inputs = self._load_inputs(config)
        self._verify_live_index(inputs)
        output_path = self._paths.output_path.expanduser().resolve()
        if output_path.is_file():
            report = load_final_retrieval_report(output_path)
            self._validate_existing_report(
                report,
                config=config,
                scope=scope,
                git_commit=git_commit,
                inputs=inputs,
            )
            return FinalRetrievalRunResult(
                status="ALREADY_PRESENT",
                report=report,
                output_path=output_path,
            )
        selected = select_final_retrieval_cases(
            inputs.dataset,
            scope=scope,
            config=config,
        )
        encoder = OnnxEmbeddingRuntime(
            config=inputs.runtime.selection_config,
            candidate=inputs.runtime.candidate,
            runtime_directory=inputs.runtime.runtime_directory,
        )
        executor = FinalRetrievalCaseExecutor(
            config=config,
            embedding_config=inputs.runtime.foundation_config,
            encoder=encoder,
            search_backend=self._search_backend,
            hit_resolver=FinalCorpusHitResolver(
                corpus=inputs.corpus,
                raw_root=self._paths.raw_root,
                embedding_config_fingerprint=inputs.runtime.final_config.fingerprint,
                index_config_fingerprint=self._index_config.fingerprint,
            ),
        )
        cases = executor.execute(selected)
        aggregates = tuple(
            aggregate_final_strategy(cases, strategy=strategy, split=split)
            for strategy in ("bm25", "dense", "rrf")
            for split in _present_splits(cases)
        )
        eligible_final_ids = tuple(
            value.case_id
            for value in inputs.holdback.cases
            if value.required_evidence
        )
        report = FinalRetrievalReport(
            schema_version="1.0",
            report_id="alphalens_final_retrieval",
            report_version="alphalens_final_retrieval_v1",
            run_scope=scope,
            executed_on=executed_on,
            git_commit=git_commit,
            config_version=config.config_version,
            config_fingerprint=config.fingerprint,
            corpus_fingerprint=inputs.corpus.fingerprint,
            dataset_fingerprint=inputs.dataset.fingerprint,
            embedding_manifest_fingerprint=inputs.embedding_manifest.fingerprint,
            index_report_fingerprint=inputs.index_report.fingerprint,
            index_identity=inputs.index_report.index_identity,
            index_name=inputs.index_report.index_name,
            alias_name="alphalens_final_corpus_current",
            cases=cases,
            aggregates=aggregates,
            selected_case_ids=tuple(value.case_id for value in cases),
            case_selection_fingerprint=build_final_case_selection_fingerprint(
                tuple(value.case_id for value in cases)
            ),
            smoke_case_ids=inputs.dataset.smoke_case_ids,
            final_holdback_case_ids=inputs.dataset.final_holdback_case_ids,
            eligible_final_holdback_case_ids=eligible_final_ids,
            final_holdback_executed=scope == "final",
            thresholds_frozen_before_final=thresholds_frozen_before_final,
            reranker_enabled=False,
            production_approved=False,
            limitations=config.limitations,
        )
        payload = canonical_final_retrieval_report_bytes(report)
        status: Literal["STORED", "EXECUTED_NOT_STORED"]
        if write:
            self._write_immutable(output_path, payload)
            status = "STORED"
        else:
            status = "EXECUTED_NOT_STORED"
        return FinalRetrievalRunResult(
            status=status,
            report=report,
            output_path=output_path,
        )

    def _load_inputs(self, config: FinalRetrievalConfig) -> _FrozenInputs:
        try:
            corpus = parse_final_corpus_manifest_bytes(
                self._paths.final_corpus_path.read_bytes()
            )
            validate_final_corpus_manifest(corpus)
            dataset = parse_final_gold_dataset_bytes(
                self._paths.final_dataset_path.read_bytes()
            )
            validate_final_dataset_against_corpus(dataset, corpus)
            holdback = parse_final_holdback_bytes(
                self._paths.final_holdback_path.read_bytes()
            )
        except (OSError, FinalCorpusIntegrityError, ValueError) as error:
            raise FinalRetrievalRunError(
                "final_retrieval_input_invalid",
                "Final corpus, Dataset, or holdback could not be verified.",
            ) from error
        if (
            holdback.dataset_fingerprint != dataset.fingerprint
            or holdback.corpus_fingerprint != corpus.fingerprint
            or tuple(value.case_id for value in holdback.cases)
            != dataset.final_holdback_case_ids
            or config.corpus_fingerprint != corpus.fingerprint
            or config.dataset_fingerprint != dataset.fingerprint
        ):
            raise FinalRetrievalRunError(
                "final_retrieval_dataset_identity_conflict",
                "Final retrieval Config, Dataset, corpus, or holdback drifted.",
            )
        runtime = self._load_runtime(config)
        embedding_manifest = load_final_embedding_manifest(
            self._paths.final_embedding_manifest_path
        )
        validate_final_embedding_manifest(
            embedding_manifest,
            config=runtime.final_config,
            corpus=corpus,
        )
        index_report = load_final_index_report(self._paths.final_index_report_path)
        validate_final_index_report(
            index_report,
            corpus=corpus,
            embedding_config=runtime.final_config,
            embedding_manifest=embedding_manifest,
            index_config=self._index_config,
        )
        return _FrozenInputs(
            corpus=corpus,
            dataset=dataset,
            holdback=holdback,
            embedding_manifest=embedding_manifest,
            index_report=index_report,
            runtime=runtime,
        )

    def _load_runtime(self, config: FinalRetrievalConfig) -> _RuntimeOwners:
        selection_config = load_embedding_selection_config(
            self._paths.selection_config_path
        )
        selection_report = load_embedding_selection_report(
            self._paths.selection_report_path
        )
        validate_embedding_selection_report_config(selection_report, selection_config)
        foundation_config = load_foundation_embedding_config(
            self._paths.foundation_embedding_config_path
        )
        validate_foundation_embedding_config(
            foundation_config,
            selection_config=selection_config,
            selection_report=selection_report,
        )
        final_config = load_final_embedding_config(
            self._paths.final_embedding_config_path
        )
        validate_final_embedding_config(final_config, foundation_config=foundation_config)
        if (
            final_config.fingerprint != config.final_embedding_config_fingerprint
            or self._index_config.fingerprint != config.final_index_config_fingerprint
            or final_config.runtime_fingerprint != config.runtime_fingerprint
            or self._index_config.alias_name != config.alias_name
        ):
            raise FinalRetrievalRunError(
                "final_retrieval_config_binding_conflict",
                "Final retrieval Config does not bind the accepted runtime/index identity.",
            )
        candidate = next(
            value
            for value in selection_config.candidates
            if value.candidate_id == final_config.candidate_id
        )
        runtime_directory = build_candidate_runtime_directory(
            self._paths.runtime_root,
            config=selection_config,
            candidate=candidate,
        )
        try:
            runtime_manifest = parse_candidate_runtime_manifest_bytes(
                (runtime_directory / "runtime-manifest.json").read_bytes()
            )
            validate_candidate_runtime_manifest_identity(
                runtime_manifest,
                config=selection_config,
                candidate=candidate,
            )
            verify_runtime_files(runtime_directory, runtime_manifest)
        except (OSError, ModelRuntimeIntegrityError) as error:
            raise FinalRetrievalRunError(
                "final_retrieval_runtime_invalid",
                "Selected Qwen runtime could not be verified.",
            ) from error
        if runtime_manifest.fingerprint != config.runtime_fingerprint:
            raise FinalRetrievalRunError(
                "final_retrieval_runtime_fingerprint_conflict",
                "Selected Qwen runtime fingerprint drifted.",
            )
        return _RuntimeOwners(
            selection_config=selection_config,
            candidate=candidate,
            runtime_directory=runtime_directory,
            runtime_manifest=runtime_manifest,
            foundation_config=foundation_config,
            final_config=final_config,
        )

    def _verify_live_index(self, inputs: _FrozenInputs) -> None:
        mapping_meta = expected_final_index_mapping_meta(
            corpus=inputs.corpus,
            embedding_config=inputs.runtime.final_config,
            embedding_manifest=inputs.embedding_manifest,
            index_config=self._index_config,
            index_identity=inputs.index_report.index_identity,
            complete_chunk_id_set_hash=inputs.index_report.complete_chunk_id_set_hash,
        )
        inspection = self._search_backend.inspect(
            index_name=inputs.index_report.index_name,
            alias_name=inputs.index_report.alias_name,
            expected_chunk_ids=(),
        )
        if (
            not inspection.index_exists
            or inspection.mapping_meta != mapping_meta
            or inspection.document_count != inputs.index_report.indexed_child_count
            or inspection.alias_targets != (inputs.index_report.index_name,)
        ):
            raise FinalRetrievalRunError(
                "final_retrieval_live_index_conflict",
                "Live final-corpus index or Alias conflicts with the M21 Report.",
            )

    def _verify_git_state(self, git_commit: str, *, require_clean: bool) -> None:
        if _GIT_SHA_PATTERN.fullmatch(git_commit) is None:
            raise FinalRetrievalRunError(
                "final_retrieval_git_sha_invalid",
                "M22 retrieval requires a full lowercase Git SHA.",
            )
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=self._paths.repository_root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        if head != git_commit:
            raise FinalRetrievalRunError(
                "final_retrieval_git_sha_conflict",
                "M22 retrieval Git SHA does not match HEAD.",
            )
        if require_clean:
            dirty = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=self._paths.repository_root,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            if dirty:
                raise FinalRetrievalRunError(
                    "final_retrieval_final_tree_dirty",
                    "Final holdback execution requires a clean frozen worktree.",
                )

    @staticmethod
    def _validate_existing_report(
        report: FinalRetrievalReport,
        *,
        config: FinalRetrievalConfig,
        scope: FinalRetrievalRunScope,
        git_commit: str,
        inputs: _FrozenInputs,
    ) -> None:
        if (
            report.run_scope != scope
            or report.git_commit != git_commit
            or report.config_fingerprint != config.fingerprint
            or report.corpus_fingerprint != inputs.corpus.fingerprint
            or report.dataset_fingerprint != inputs.dataset.fingerprint
            or report.embedding_manifest_fingerprint
            != inputs.embedding_manifest.fingerprint
            or report.index_report_fingerprint != inputs.index_report.fingerprint
            or report.index_identity != inputs.index_report.index_identity
            or report.index_name != inputs.index_report.index_name
        ):
            raise FinalRetrievalRunError(
                "final_retrieval_existing_report_conflict",
                "Existing final retrieval Report conflicts with frozen inputs.",
            )

    @staticmethod
    def _write_immutable(path: Path, payload: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("xb") as output:
                output.write(payload)
                output.flush()
        except FileExistsError:
            if path.read_bytes() != payload:
                raise FinalRetrievalRunError(
                    "final_retrieval_immutable_report_conflict",
                    f"Immutable retrieval Report conflicts at {path}.",
                ) from None


def normalize_final_retrieval_query(question: str) -> str:
    """Remove only the Dataset-owned uniqueness suffix before retrieval."""

    normalized = " ".join(question.strip().split())
    normalized = _CASE_IDENTIFIER_SUFFIX.sub("", normalized).strip()
    if not normalized:
        raise FinalRetrievalRunError(
            "final_retrieval_query_empty",
            "Final retrieval query became empty after deterministic cleanup.",
        )
    return normalized


def select_final_retrieval_cases(
    dataset: FinalGoldDataset,
    *,
    scope: FinalRetrievalRunScope,
    config: FinalRetrievalConfig,
) -> tuple[FinalGoldCase, ...]:
    eligible = tuple(value for value in dataset.cases if value.required_evidence)
    smoke_ids = set(dataset.smoke_case_ids)
    if len(eligible) != config.execution.expected_eligible_case_count:
        raise FinalRetrievalRunError(
            "final_retrieval_eligible_count_conflict",
            "Eligible final retrieval Case count drifted.",
        )
    smoke = tuple(value for value in eligible if value.case_id in smoke_ids)
    acceptance = tuple(value for value in eligible if value.split != "final_test")
    final_holdback = tuple(value for value in eligible if value.split == "final_test")
    if (
        len(smoke) != config.execution.expected_smoke_case_count
        or len(acceptance) != config.execution.expected_acceptance_case_count
        or len(final_holdback)
        != config.execution.expected_final_holdback_case_count
    ):
        raise FinalRetrievalRunError(
            "final_retrieval_scope_count_conflict",
            "Smoke, acceptance, or final retrieval Case count drifted.",
        )
    if scope == "smoke":
        return smoke
    if scope == "acceptance":
        return acceptance
    return eligible


def _present_splits(
    cases: Sequence[FinalRetrievalCaseResult],
) -> tuple[Literal["all", "development", "held_out", "final_test", "adversarial"], ...]:
    result: list[
        Literal["all", "development", "held_out", "final_test", "adversarial"]
    ] = ["all"]
    for split in ("development", "held_out", "final_test", "adversarial"):
        if any(value.split == split for value in cases):
            result.append(split)
    return tuple(result)
