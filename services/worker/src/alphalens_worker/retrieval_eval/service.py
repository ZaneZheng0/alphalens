"""Run the frozen M10 BM25, Dense, and application-layer RRF experiment."""

import hashlib
import math
import re
import subprocess
from collections.abc import Mapping, Sequence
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
from alphalens_core.documents import (
    DocumentIR,
    DocumentIRStore,
    DocumentManifest,
    DocumentManifestCatalog,
    build_document_ir_object_key,
    parse_document_ir_bytes,
)
from alphalens_core.indexing import (
    IndexConfig,
    SearchHit,
    SearchIndexBackend,
    SearchQueryFilters,
    SearchResultPage,
    build_physical_index_name,
    evaluate_index_inspection,
)
from alphalens_core.temporal import (
    TemporalCorpusBatchReport,
    TemporalCorpusCatalog,
    TemporalCorpusManifest,
    load_temporal_batch_report,
    validate_temporal_batch_report,
)
from alphalens_eval import (
    EmbeddingModelSelectionConfig,
    EmbeddingSelectionCandidateConfig,
    GoldDataset,
    HybridCaseEvaluation,
    HybridCaseTiming,
    HybridRetrievalConfig,
    HybridRetrievalFoundationReport,
    HybridRuntimeObservation,
    QwenFoundationEmbeddingConfig,
    RankedRetrievalResult,
    RetrievedSourceSpan,
    build_hybrid_decision,
    build_hybrid_retrieval_run_id,
    build_query_bundle,
    build_strategy_evaluations,
    canonical_hybrid_retrieval_report_bytes,
    evaluate_case,
    evaluate_hybrid_gate,
    expected_foundation_index_mapping_meta,
    fuse_rrf,
    load_embedding_selection_config,
    load_embedding_selection_report,
    load_foundation_embedding_config,
    load_foundation_embedding_manifest,
    load_foundation_index_report,
    load_gold_dataset,
    load_hybrid_retrieval_report,
    validate_dataset_artifacts,
    validate_dataset_temporal_corpus,
    validate_embedding_selection_report_config,
    validate_foundation_embedding_config,
    validate_foundation_embedding_manifest,
    validate_foundation_index_report,
    validate_hybrid_retrieval_report_config,
    validate_rrf_case,
)
from pydantic import BaseModel, ConfigDict

from alphalens_worker.model_eval.models import (
    CandidateRuntimeManifest,
    build_candidate_runtime_directory,
)
from alphalens_worker.model_eval.runtime import OnnxEmbeddingRuntime

_GIT_COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40}$")


class HybridRetrievalRunError(RuntimeError):
    """Fail-closed M10 execution error with a stable machine code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class _QueryEncoder(Protocol):
    @property
    def manifest(self) -> CandidateRuntimeManifest: ...

    def encode(
        self,
        texts: Sequence[str],
    ) -> tuple[np.ndarray, tuple[int, ...]]: ...


@dataclass(frozen=True)
class HybridRetrievalPaths:
    """All frozen M7/M8/M9 inputs and the M10 report output."""

    repository_root: Path
    retrieval_config_path: Path
    retrieval_report_path: Path
    selection_config_path: Path
    selection_report_path: Path
    foundation_embedding_config_path: Path
    foundation_embedding_manifest_path: Path
    foundation_index_report_path: Path
    corpus_directory: Path
    corpus_file_name: str
    batch_report_path: Path
    dataset_path: Path
    runtime_root: Path


class HybridRetrievalRunResult(BaseModel):
    """Machine-readable result of one bounded M10 run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["STORED", "ALREADY_PRESENT"]
    report: HybridRetrievalFoundationReport
    output_path: Path


@dataclass(frozen=True)
class _DocumentSearchIdentity:
    manifest: DocumentManifest
    chunk_set: ChunkSet
    chunk_set_hash: str


@dataclass(frozen=True)
class _FrozenInputs:
    selection_config: EmbeddingModelSelectionConfig
    selected_candidate: EmbeddingSelectionCandidateConfig
    foundation_embedding_config: QwenFoundationEmbeddingConfig
    corpus: TemporalCorpusManifest
    batch_report: TemporalCorpusBatchReport
    dataset: GoldDataset
    document_irs: Mapping[str, DocumentIR]
    chunk_sets: Mapping[str, ChunkSet]
    documents: Mapping[str, _DocumentSearchIdentity]
    children: Mapping[str, ChildChunk]


class HybridRetrievalService:
    """Evaluate the exact M9 Alias without enabling the product answer path."""

    def __init__(
        self,
        *,
        paths: HybridRetrievalPaths,
        manifest_catalog: DocumentManifestCatalog,
        document_ir_store: DocumentIRStore,
        chunk_set_store: ChunkSetStore,
        index_config: IndexConfig,
        search_backend: SearchIndexBackend,
    ) -> None:
        self._paths = paths
        self._manifest_catalog = manifest_catalog
        self._document_ir_store = document_ir_store
        self._chunk_set_store = chunk_set_store
        self._index_config = index_config
        self._search_backend = search_backend

    def run(
        self,
        config: HybridRetrievalConfig,
        *,
        experiment_commit: str,
        executed_on: date,
    ) -> HybridRetrievalRunResult:
        """Run or revalidate the immutable M10 report."""

        if _GIT_COMMIT_PATTERN.fullmatch(experiment_commit) is None:
            raise HybridRetrievalRunError(
                "invalid_experiment_commit",
                "experiment_commit must be a full lowercase Git SHA.",
            )
        output_path = self._paths.retrieval_report_path.expanduser().resolve()
        inputs = self._load_frozen_inputs(config)
        self._verify_live_index(config, inputs=inputs)
        if output_path.is_file():
            report = load_hybrid_retrieval_report(output_path)
            self._validate_existing_report(
                report,
                config=config,
                experiment_commit=experiment_commit,
                inputs=inputs,
            )
            return HybridRetrievalRunResult(
                status="ALREADY_PRESENT",
                report=report,
                output_path=output_path,
            )

        self._verify_frozen_repository(experiment_commit)
        encoder = self._build_query_encoder(inputs)
        if (
            encoder.manifest.fingerprint
            != config.embedding.runtime_fingerprint
        ):
            raise HybridRetrievalRunError(
                "query_runtime_identity_conflict",
                "Qwen query Runtime fingerprint conflicts with M10 Config.",
            )

        case_results: list[HybridCaseEvaluation] = []
        for case in inputs.dataset.cases:
            query = build_query_bundle(
                case_id=case.case_id,
                question=case.question,
                language=case.language,
                query_type=case.query_type,
                company_codes=case.query_filters.company_codes,
                config=config,
            )
            formatted_query = (
                inputs.foundation_embedding_config.format_query(
                    query.normalized_query
                )
            )
            embedding_started = perf_counter()
            query_vectors, token_counts = encoder.encode((formatted_query,))
            query_embedding_ms = (
                perf_counter() - embedding_started
            ) * 1_000
            if (
                query_vectors.shape != (1, config.dense.dimensions)
                or token_counts[0] > 1_024
            ):
                raise HybridRetrievalRunError(
                    "query_vector_shape_conflict",
                    f"Query vector contract drifted for {case.case_id}.",
                )
            vector = np.asarray(query_vectors[0], dtype=np.float32)
            if (
                not np.isfinite(vector).all()
                or not math.isclose(
                    float(np.linalg.norm(vector)),
                    1,
                    rel_tol=0,
                    abs_tol=2e-5,
                )
            ):
                raise HybridRetrievalRunError(
                    "query_vector_normalization_conflict",
                    f"Query vector is invalid for {case.case_id}.",
                )

            bm25_started = perf_counter()
            bm25_page = self._search_backend.search_bm25(
                index_name=config.index.alias_name,
                query=query.normalized_query,
                filters=query.filters,
                fields=config.bm25.fields,
                top_k=config.bm25.top_k,
            )
            bm25_wall_ms = (perf_counter() - bm25_started) * 1_000
            bm25_results = self._rank_hits(
                bm25_page,
                filters=query.filters,
                inputs=inputs,
                config=config,
                score_precision_decimals=(
                    config.bm25.score_precision_decimals
                ),
            )
            bm25_metrics = evaluate_case(case, bm25_results)

            dense_started = perf_counter()
            dense_page = self._search_backend.search_dense(
                index_name=config.index.alias_name,
                query_vector=tuple(float(value) for value in vector),
                filters=query.filters,
                vector_field=config.dense.vector_field,
                top_k=config.dense.top_k,
                num_candidates=config.dense.num_candidates,
            )
            dense_wall_ms = (perf_counter() - dense_started) * 1_000
            dense_results = self._rank_hits(
                dense_page,
                filters=query.filters,
                inputs=inputs,
                config=config,
                score_precision_decimals=(
                    config.dense.score_precision_decimals
                ),
            )
            dense_metrics = evaluate_case(case, dense_results)

            fusion_started = perf_counter()
            rrf_results, rrf_trace = fuse_rrf(
                bm25_results=bm25_results,
                dense_results=dense_results,
                config=config.rrf,
            )
            fusion_ms = (perf_counter() - fusion_started) * 1_000
            rrf_metrics = evaluate_case(case, rrf_results)
            evaluation = HybridCaseEvaluation(
                query=query,
                query_token_count=token_counts[0],
                bm25=bm25_metrics,
                dense=dense_metrics,
                rrf=rrf_metrics,
                rrf_trace=rrf_trace,
                timing=HybridCaseTiming(
                    query_embedding_milliseconds=round(
                        query_embedding_ms,
                        6,
                    ),
                    bm25_wall_milliseconds=round(bm25_wall_ms, 6),
                    bm25_engine_milliseconds=(
                        bm25_page.took_milliseconds
                    ),
                    dense_wall_milliseconds=round(
                        dense_wall_ms,
                        6,
                    ),
                    dense_engine_milliseconds=(
                        dense_page.took_milliseconds
                    ),
                    fusion_milliseconds=round(fusion_ms, 6),
                ),
            )
            validate_rrf_case(evaluation, config=config)
            case_results.append(evaluation)

        cases = tuple(case_results)
        strategies = build_strategy_evaluations(cases)
        gate = evaluate_hybrid_gate(
            config=config,
            strategies=strategies,
        )
        run_id = build_hybrid_retrieval_run_id(
            experiment_commit=experiment_commit,
            config_fingerprint=config.fingerprint,
            dataset_fingerprint=config.dataset.dataset_fingerprint,
            corpus_fingerprint=config.corpus.corpus_fingerprint,
            index_identity=config.index.index_identity,
            cases=cases,
        )
        report = HybridRetrievalFoundationReport(
            schema_version="1.0",
            report_id="hybrid_retrieval_foundation",
            report_version="hybrid_retrieval_foundation_v1",
            run_id=run_id,
            executed_on=executed_on,
            experiment_commit=experiment_commit,
            config_version=config.config_version,
            config_fingerprint=config.fingerprint,
            dataset=config.dataset,
            corpus=config.corpus,
            selection=config.selection,
            embedding=config.embedding,
            index=config.index,
            cases=cases,
            strategies=strategies,
            gate=gate,
            decision=build_hybrid_decision(gate),
            observation=HybridRuntimeObservation(
                case_count=len(cases),
                maximum_query_tokens=max(
                    case.query_token_count for case in cases
                ),
                truncated_query_count=0,
                total_query_embedding_seconds=round(
                    math.fsum(
                        case.timing.query_embedding_milliseconds
                        for case in cases
                    )
                    / 1_000,
                    6,
                ),
                total_bm25_wall_seconds=round(
                    math.fsum(
                        case.timing.bm25_wall_milliseconds
                        for case in cases
                    )
                    / 1_000,
                    6,
                ),
                total_dense_wall_seconds=round(
                    math.fsum(
                        case.timing.dense_wall_milliseconds
                        for case in cases
                    )
                    / 1_000,
                    6,
                ),
                total_fusion_seconds=round(
                    math.fsum(
                        case.timing.fusion_milliseconds
                        for case in cases
                    )
                    / 1_000,
                    6,
                ),
            ),
            real_index_retrieval_evaluated=True,
            hybrid_retrieval_evaluated=True,
            rrf_evaluated=True,
            debug_replay_available=True,
            live_query_api_available=False,
            answer_path_enabled=False,
            reranker_evaluated=False,
            production_approved=False,
            retrieval_quality_claimable=False,
            limitations=(
                "The held-out split contains one NVIDIA company/event chain "
                "and is not an unbiased final test.",
                "Debug API responses replay this frozen real-index run; the "
                "API does not execute arbitrary queries or load model weights.",
                "No reranker, Context Compiler, answer generation, Temporal "
                "resolution, online concurrency, or production SLA is included.",
            ),
        )
        validate_hybrid_retrieval_report_config(report, config)
        self._write_immutable(
            output_path,
            canonical_hybrid_retrieval_report_bytes(report),
        )
        return HybridRetrievalRunResult(
            status="STORED",
            report=report,
            output_path=output_path,
        )

    def _load_frozen_inputs(
        self,
        config: HybridRetrievalConfig,
    ) -> _FrozenInputs:
        try:
            selection_config = load_embedding_selection_config(
                self._paths.selection_config_path
            )
            selection_report = load_embedding_selection_report(
                self._paths.selection_report_path
            )
            validate_embedding_selection_report_config(
                selection_report,
                selection_config,
            )
            foundation_config = load_foundation_embedding_config(
                self._paths.foundation_embedding_config_path
            )
            validate_foundation_embedding_config(
                foundation_config,
                selection_config=selection_config,
                selection_report=selection_report,
            )
            embedding_manifest = load_foundation_embedding_manifest(
                self._paths.foundation_embedding_manifest_path
            )
            index_report = load_foundation_index_report(
                self._paths.foundation_index_report_path
            )
            corpus = TemporalCorpusCatalog(
                self._paths.corpus_directory
            ).load_corpus(self._paths.corpus_file_name)
            batch_report = load_temporal_batch_report(
                self._paths.batch_report_path
            )
            validate_temporal_batch_report(batch_report, corpus=corpus)
            dataset = load_gold_dataset(self._paths.dataset_path)
            validate_dataset_temporal_corpus(dataset, corpus=corpus)
            validate_foundation_embedding_manifest(
                embedding_manifest,
                embedding_config=foundation_config,
                corpus=corpus,
                batch_report=batch_report,
            )
            validate_foundation_index_report(
                index_report,
                embedding_config=foundation_config,
                embedding_manifest=embedding_manifest,
                index_config=self._index_config,
            )
        except (OSError, RuntimeError, ValueError) as error:
            raise HybridRetrievalRunError(
                "upstream_artifact_integrity_error",
                "M7, M8, or M9 frozen artifacts could not be verified.",
            ) from error

        selected_candidate = next(
            (
                candidate
                for candidate in selection_config.candidates
                if candidate.candidate_id
                == foundation_config.candidate_id
            ),
            None,
        )
        if selected_candidate is None:
            raise HybridRetrievalRunError(
                "selected_candidate_missing",
                "The M8-selected Qwen candidate is missing from Config.",
            )
        if (
            config.dataset.dataset_id != dataset.dataset_id
            or config.dataset.dataset_version != dataset.dataset_version
            or config.dataset.dataset_fingerprint != dataset.fingerprint
            or config.corpus.corpus_id != corpus.corpus_id
            or config.corpus.corpus_version != corpus.corpus_version
            or config.corpus.corpus_fingerprint != corpus.fingerprint
            or config.selection.config_version
            != selection_config.config_version
            or config.selection.config_fingerprint
            != selection_config.fingerprint
            or config.selection.report_version
            != selection_report.report_version
            or config.selection.report_fingerprint
            != selection_report.fingerprint
            or config.selection.run_id != selection_report.run_id
            or config.embedding.config_version
            != foundation_config.config_version
            or config.embedding.config_fingerprint
            != foundation_config.fingerprint
            or config.embedding.candidate_id
            != foundation_config.candidate_id
            or config.embedding.runtime_fingerprint
            != foundation_config.runtime_fingerprint
            or config.index.report_version != index_report.report_version
            or config.index.report_fingerprint != index_report.fingerprint
            or config.index.index_config_version
            != self._index_config.config_version
            or config.index.index_config_fingerprint
            != self._index_config.fingerprint
            or config.index.index_identity != index_report.index_identity
            or config.index.index_name != index_report.index_name
            or config.index.alias_name != index_report.alias_name
        ):
            raise HybridRetrievalRunError(
                "retrieval_config_upstream_drift",
                "M10 Config conflicts with frozen M7, M8, or M9 identities.",
            )

        batch_by_id = {
            item.document_id: item for item in batch_report.documents
        }
        document_irs: dict[str, DocumentIR] = {}
        chunk_sets: dict[str, ChunkSet] = {}
        documents: dict[str, _DocumentSearchIdentity] = {}
        children: dict[str, ChildChunk] = {}
        for source in dataset.source_documents:
            batch = batch_by_id.get(source.document_id)
            if (
                batch is None
                or batch.source_hash != source.source_hash
                or batch.document_ir_hash != source.document_ir_hash
                or batch.chunk_set_hash != source.chunk_set_hash
                or batch.chunk_config_fingerprint
                != source.chunk_config_fingerprint
            ):
                raise HybridRetrievalRunError(
                    "dataset_batch_identity_conflict",
                    f"M7 source identity drifted for {source.document_id}.",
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
            try:
                document_ir_payload = self._document_ir_store.read_bytes(
                    document_ir_key
                )
                chunk_set_payload = self._chunk_set_store.read_bytes(
                    chunk_set_key
                )
                document_ir = parse_document_ir_bytes(document_ir_payload)
                chunk_set = parse_chunk_set_bytes(chunk_set_payload)
            except (OSError, RuntimeError, ValueError) as error:
                raise HybridRetrievalRunError(
                    "source_artifact_unavailable",
                    f"Derived artifacts are unavailable for {source.document_id}.",
                ) from error
            if (
                hashlib.sha256(document_ir_payload).hexdigest()
                != source.document_ir_hash
                or hashlib.sha256(chunk_set_payload).hexdigest()
                != source.chunk_set_hash
            ):
                raise HybridRetrievalRunError(
                    "source_artifact_hash_conflict",
                    f"Derived artifact Hash drifted for {source.document_id}.",
                )
            corpus_document = next(
                item
                for item in corpus.documents
                if item.document_id == source.document_id
            )
            manifest = self._manifest_catalog.load_manifest(
                corpus_document.manifest_file_name
            )
            if (
                manifest.document.document_id != source.document_id
                or manifest.document.company_code != source.company_code
                or manifest.document.published_date != batch.published_date
            ):
                raise HybridRetrievalRunError(
                    "source_manifest_identity_conflict",
                    f"Source Manifest drifted for {source.document_id}.",
                )
            document_irs[source.document_id] = document_ir
            chunk_sets[source.document_id] = chunk_set
            documents[source.document_id] = _DocumentSearchIdentity(
                manifest=manifest,
                chunk_set=chunk_set,
                chunk_set_hash=source.chunk_set_hash,
            )
            for child in chunk_set.children:
                if child.chunk_id in children:
                    raise HybridRetrievalRunError(
                        "duplicate_corpus_child_id",
                        f"Duplicate Child ID {child.chunk_id}.",
                    )
                children[child.chunk_id] = child
        validate_dataset_artifacts(
            dataset,
            document_irs=document_irs,
            chunk_sets=chunk_sets,
        )
        return _FrozenInputs(
            selection_config=selection_config,
            selected_candidate=selected_candidate,
            foundation_embedding_config=foundation_config,
            corpus=corpus,
            batch_report=batch_report,
            dataset=dataset,
            document_irs=document_irs,
            chunk_sets=chunk_sets,
            documents=documents,
            children=children,
        )

    def _verify_live_index(
        self,
        config: HybridRetrievalConfig,
        *,
        inputs: _FrozenInputs,
    ) -> None:
        embedding_manifest = load_foundation_embedding_manifest(
            self._paths.foundation_embedding_manifest_path
        )
        index_report = load_foundation_index_report(
            self._paths.foundation_index_report_path
        )
        runtime = self._search_backend.runtime_info()
        if (
            runtime.engine != self._index_config.engine
            or runtime.major_version
            != self._index_config.supported_server_major
            or set(self._index_config.required_plugins)
            - set(runtime.installed_plugins)
        ):
            raise HybridRetrievalRunError(
                "search_runtime_identity_conflict",
                "Elasticsearch runtime or SmartCN plugin drifted.",
            )
        expected_chunk_ids = tuple(sorted(inputs.children))
        mapping_meta = expected_foundation_index_mapping_meta(
            report_selection=inputs.foundation_embedding_config.selection,
            corpus=inputs.foundation_embedding_config.corpus,
            embedding_config=inputs.foundation_embedding_config,
            embedding_manifest=embedding_manifest,
            index_config=self._index_config,
            index_identity=config.index.index_identity,
            complete_chunk_id_set_hash=(
                index_report.complete_chunk_id_set_hash
            ),
        )
        inspection = self._search_backend.inspect(
            index_name=config.index.index_name,
            alias_name=config.index.alias_name,
            expected_chunk_ids=expected_chunk_ids,
        )
        verification = evaluate_index_inspection(
            inspection,
            expected_mapping_meta=mapping_meta,
            expected_chunk_ids=expected_chunk_ids,
            alias_name=config.index.alias_name,
        )
        if (
            build_physical_index_name(
                self._index_config,
                config.index.index_identity,
            )
            != config.index.index_name
            or not verification.structurally_verified
            or not verification.alias_target_verified
        ):
            raise HybridRetrievalRunError(
                "foundation_index_live_state_drift",
                "M9 physical index, complete Child set, or Alias drifted.",
            )

    def _build_query_encoder(
        self,
        inputs: _FrozenInputs,
    ) -> _QueryEncoder:
        runtime_directory = build_candidate_runtime_directory(
            self._paths.runtime_root,
            config=inputs.selection_config,
            candidate=inputs.selected_candidate,
        )
        return OnnxEmbeddingRuntime(
            config=inputs.selection_config,
            candidate=inputs.selected_candidate,
            runtime_directory=runtime_directory,
        )

    def _rank_hits(
        self,
        page: SearchResultPage,
        *,
        filters: SearchQueryFilters,
        inputs: _FrozenInputs,
        config: HybridRetrievalConfig,
        score_precision_decimals: int,
    ) -> tuple[RankedRetrievalResult, ...]:
        allowed_companies = set(filters.company_codes)
        results: list[RankedRetrievalResult] = []
        for rank, hit in enumerate(page.hits, start=1):
            child = inputs.children.get(hit.chunk_id)
            document = inputs.documents.get(hit.document_id)
            if child is None or document is None:
                raise HybridRetrievalRunError(
                    "search_hit_outside_frozen_corpus",
                    f"Search hit {hit.chunk_id} is outside the frozen corpus.",
                )
            self._validate_hit(
                hit,
                child=child,
                document=document,
                filters=filters,
                config=config,
            )
            if hit.company_code not in allowed_companies:
                raise HybridRetrievalRunError(
                    "search_hit_filter_violation",
                    f"Search hit {hit.chunk_id} crossed its company filter.",
                )
            results.append(
                RankedRetrievalResult(
                    rank=rank,
                    score=round(
                        hit.score,
                        score_precision_decimals,
                    ),
                    chunk_id=child.chunk_id,
                    parent_chunk_id=child.parent_chunk_id,
                    document_id=hit.document_id,
                    company_code=hit.company_code,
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
                    content_excerpt=_content_excerpt(
                        hit.contextualized_content
                    ),
                )
            )
        return tuple(results)

    def _validate_hit(
        self,
        hit: SearchHit,
        *,
        child: ChildChunk,
        document: _DocumentSearchIdentity,
        filters: SearchQueryFilters,
        config: HybridRetrievalConfig,
    ) -> None:
        source = document.manifest.document
        contextualized = f"{child.context_prefix}\n{child.content}"
        if (
            hit.parent_chunk_id != child.parent_chunk_id
            or hit.document_id != source.document_id
            or hit.company_code != source.company_code
            or hit.document_type != source.document_type
            or hit.published_date != source.published_date.isoformat()
            or hit.section_path != child.section_path
            or hit.page_number != child.page_number
            or hit.content != child.content
            or hit.contextualized_content != contextualized
            or hit.content_hash != child.content_hash
            or hit.contextualized_content_hash
            != child.contextualized_content_hash
            or hit.source_block_ids != child.source_block_ids
            or hit.chunk_set_hash != document.chunk_set_hash
            or hit.embedding_config_fingerprint
            != config.embedding.config_fingerprint
            or hit.index_config_fingerprint
            != config.index.index_config_fingerprint
            or (
                filters.document_ids
                and hit.document_id not in filters.document_ids
            )
            or (
                filters.document_types
                and hit.document_type not in filters.document_types
            )
            or (
                filters.published_from
                and hit.published_date < filters.published_from
            )
            or (
                filters.published_to
                and hit.published_date > filters.published_to
            )
        ):
            raise HybridRetrievalRunError(
                "search_hit_identity_conflict",
                f"Search hit identity drifted for {hit.chunk_id}.",
            )

    def _validate_existing_report(
        self,
        report: HybridRetrievalFoundationReport,
        *,
        config: HybridRetrievalConfig,
        experiment_commit: str,
        inputs: _FrozenInputs,
    ) -> None:
        validate_hybrid_retrieval_report_config(report, config)
        if (
            report.experiment_commit != experiment_commit
            or tuple(case.query.case_id for case in report.cases)
            != tuple(case.case_id for case in inputs.dataset.cases)
        ):
            raise HybridRetrievalRunError(
                "existing_report_identity_conflict",
                "Existing M10 report conflicts with this invocation.",
            )
        for case in report.cases:
            validate_rrf_case(case, config=config)

    def _verify_frozen_repository(
        self,
        experiment_commit: str,
    ) -> None:
        root = self._paths.repository_root.expanduser().resolve()
        head = self._run_git(root, "rev-parse", "HEAD")
        if head != experiment_commit:
            raise HybridRetrievalRunError(
                "freeze_commit_conflict",
                f"Current Git HEAD is {head}; expected {experiment_commit}.",
            )
        status = self._run_git(
            root,
            "status",
            "--porcelain=v1",
            "--untracked-files=all",
        )
        if status:
            raise HybridRetrievalRunError(
                "dirty_freeze_worktree",
                "M10 formal evaluation requires a clean Git worktree.",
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
            raise HybridRetrievalRunError(
                "git_inspection_failed",
                "Could not inspect the M10 Git freeze state.",
            ) from error
        if completed.returncode != 0:
            message = completed.stderr.strip() or completed.stdout.strip()
            raise HybridRetrievalRunError(
                "git_inspection_failed",
                f"Git freeze verification failed: {message}",
            )
        return completed.stdout.strip()

    @staticmethod
    def _write_immutable(path: Path, payload: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("xb") as output:
                output.write(payload)
                output.flush()
        except FileExistsError:
            if path.read_bytes() != payload:
                raise HybridRetrievalRunError(
                    "immutable_report_conflict",
                    f"Immutable report already exists with different bytes: {path}.",
                ) from None


def _content_excerpt(text: str) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= 320:
        return normalized
    return f"{normalized[:319]}…"

