"""Execute bounded online retrieval with M13 Temporal / As-Of resolution."""

import hashlib
import json
from collections.abc import Callable, Mapping
from datetime import date
from time import perf_counter
from typing import Literal, Protocol, cast

from alphalens_core.chunks import ChildChunk, ChunkSourceSpan
from alphalens_core.indexing import (
    SearchHit,
    SearchIndexBackend,
    SearchIndexError,
    SearchIndexIntegrityError,
    SearchIndexUnavailableError,
    SearchQueryFilters,
    SearchResultPage,
)
from alphalens_core.retrieval import (
    ContextPack,
    ControlledQueryInput,
    ControlledRetrievalConfig,
    OnlineRetrievalResult,
    OnlineRrfContribution,
    OnlineRrfTrace,
    QueryResolution,
    RetrievalDocumentMetadata,
    compile_context_pack,
    fuse_online_rrf,
    retrieval_result_from_child,
    route_controlled_query,
)
from alphalens_core.temporal import (
    TemporalAsOfConfig,
    TemporalAsOfError,
    TemporalAsOfIntegrityError,
    TemporalAsOfNoDocumentError,
    TemporalAsOfResolution,
    resolve_temporal_as_of,
)

from alphalens_api.rerankers.schemas import RerankerSelectionFoundationDetail
from alphalens_api.rerankers.service import RerankerSelectionAuditError
from alphalens_api.retrieval.online_corpus import (
    OnlineCorpusError,
    OnlineCorpusProvider,
    OnlineCorpusSnapshot,
)
from alphalens_api.retrieval.online_runtime import (
    OnlineEmbeddingError,
    OnlineEmbeddingIntegrityError,
    OnlineEmbeddingUnavailableError,
    QueryEmbedder,
    QueryEmbedding,
)
from alphalens_api.retrieval.online_schemas import (
    ContextBudgetDetail,
    ContextCoverageDetail,
    ContextEvidenceDetail,
    ContextEvidenceGroupDetail,
    ContextPackDetail,
    ControlledCapabilityBoundaryDetail,
    ControlledFilterDetail,
    ControlledQueryDetail,
    ControlledQueryRequest,
    ControlledRetrievalResponse,
    ControlledRuntimeDetail,
    ControlledTemporalDetail,
    ControlledTimingDetail,
    ControlledTraceStepDetail,
    OnlineContributionDetail,
    OnlineLaneDetail,
    OnlineRectDetail,
    OnlineResultDetail,
    OnlineSourceSpanDetail,
    TemporalAsOfResolutionDetail,
    TemporalDocumentStateDetail,
    TemporalProgressionEdgeDetail,
)
from alphalens_api.retrieval.schemas import HybridRetrievalFoundationDetail
from alphalens_api.retrieval.service import HybridRetrievalAuditError

_QUERY_RUNTIME_WARMUP_TEXT = (
    "AlphaLens controlled retrieval runtime readiness check."
)


class ControlledRetrievalApiError(RuntimeError):
    """Stable public API error for fail-closed M12 failures."""

    def __init__(
        self,
        *,
        code: str,
        public_message: str,
        status_code: int,
    ) -> None:
        super().__init__(public_message)
        self.code = code
        self.public_message = public_message
        self.status_code = status_code


class HybridAuditVerifier(Protocol):
    def get_foundation(self) -> HybridRetrievalFoundationDetail: ...


class RerankerAuditVerifier(Protocol):
    def get_foundation(self) -> RerankerSelectionFoundationDetail: ...


class ControlledOnlineRetrievalService:
    """Run queries that pass deterministic M12 and M13 artifact gates."""

    def __init__(
        self,
        *,
        config: ControlledRetrievalConfig,
        temporal_config: TemporalAsOfConfig,
        corpus_provider: OnlineCorpusProvider,
        embedder: QueryEmbedder,
        search_backend: SearchIndexBackend,
        hybrid_verifier: HybridAuditVerifier,
        reranker_verifier: RerankerAuditVerifier,
        clock: Callable[[], date] = date.today,
    ) -> None:
        self._config = config
        self._temporal_config = temporal_config
        self._corpus_provider = corpus_provider
        self._embedder = embedder
        self._search_backend = search_backend
        self._hybrid_verifier = hybrid_verifier
        self._reranker_verifier = reranker_verifier
        self._clock = clock

    def prewarm_query_runtime(self) -> None:
        """Load and execute the selected local embedder before Worker polling."""

        embedding = self._embedder.embed(_QUERY_RUNTIME_WARMUP_TEXT)
        if (
            embedding.runtime_fingerprint
            != self._config.upstream.embedding_runtime_fingerprint
        ):
            raise OnlineEmbeddingIntegrityError(
                "Prewarmed Qwen Runtime identity conflicts with M12 Config."
            )

    def query(
        self,
        request: ControlledQueryRequest,
    ) -> ControlledRetrievalResponse:
        total_started = perf_counter()
        router_started = perf_counter()
        reference_date = self._clock()
        resolution = route_controlled_query(
            ControlledQueryInput(
                raw_query=request.query,
                explicit_company_code=request.company_code,
                document_types=request.document_types,
                published_from=request.published_from,
                published_to=request.published_to,
                as_of=request.as_of,
                reference_date=reference_date,
            ),
            config=self._config,
        )
        router_ms = _elapsed_ms(router_started)
        if resolution.status != "EXECUTE":
            return self._stopped_response(
                resolution=resolution,
                router_ms=router_ms,
                total_started=total_started,
            )

        self._verify_upstream()
        corpus_started = perf_counter()
        try:
            corpus = self._corpus_provider.load()
        except OnlineCorpusError as error:
            raise ControlledRetrievalApiError(
                code="controlled_retrieval_corpus_integrity_error",
                public_message=(
                    "M12 无法验证 M7 Corpus、Batch Report、Manifest 或 ChunkSet。"
                ),
                status_code=500,
            ) from error
        corpus_ms = _elapsed_ms(corpus_started)
        temporal_started = perf_counter()
        temporal_resolution: TemporalAsOfResolution | None = None
        if resolution.route == "temporal_rag":
            try:
                self._verify_temporal_upstream(corpus)
                temporal_resolution = resolve_temporal_as_of(
                    query=resolution,
                    corpus=corpus.corpus,
                    documents=corpus.temporal_documents,
                    relation_evidence=corpus.relation_evidence,
                    config=self._temporal_config,
                    reference_date=reference_date,
                )
            except TemporalAsOfNoDocumentError:
                no_documents = _no_document_resolution(
                    resolution,
                    reason_code="NO_TEMPORAL_DOCUMENT_AT_CUTOFF",
                    user_message=(
                        "当前事件链在指定 As-Of 与文档筛选下没有可用 Filing。"
                    ),
                )
                return self._stopped_response(
                    resolution=no_documents,
                    router_ms=router_ms,
                    corpus_ms=corpus_ms,
                    temporal_ms=_elapsed_ms(temporal_started),
                    total_started=total_started,
                )
            except (
                TemporalAsOfIntegrityError,
                TemporalAsOfError,
            ) as error:
                raise ControlledRetrievalApiError(
                    code="controlled_retrieval_temporal_integrity_error",
                    public_message=(
                        "Temporal Event、As-Of、PROGRESSES 或关系 Evidence "
                        "身份不一致。"
                    ),
                    status_code=500,
                ) from error
            document_ids = temporal_resolution.retrieval_document_ids
        else:
            document_ids = corpus.eligible_document_ids(
                company_code=_required_company(resolution),
                document_types=resolution.document_types,
                published_from=resolution.temporal.published_from,
                published_to=resolution.temporal.published_to,
                latest_only=resolution.temporal.latest_only,
            )
        temporal_ms = _elapsed_ms(temporal_started)
        if not document_ids:
            no_documents = _no_document_resolution(
                resolution,
                reason_code="NO_APPLICABLE_DOCUMENT",
                user_message=(
                    "当前语料中没有满足公司、文档类型和时间边界的 Filing。"
                ),
            )
            return self._stopped_response(
                resolution=no_documents,
                router_ms=router_ms,
                corpus_ms=corpus_ms,
                temporal_ms=temporal_ms,
                total_started=total_started,
            )

        filters = SearchQueryFilters(
            company_codes=(_required_company(resolution),),
            document_ids=document_ids,
            document_types=resolution.document_types,
            published_from=(
                resolution.temporal.published_from.isoformat()
                if resolution.temporal.published_from is not None
                else None
            ),
            published_to=(
                resolution.temporal.published_to.isoformat()
                if resolution.temporal.published_to is not None
                else None
            ),
        )
        embedding_started = perf_counter()
        try:
            embedding = self._embedder.embed(resolution.normalized_query)
        except OnlineEmbeddingUnavailableError as error:
            raise ControlledRetrievalApiError(
                code="controlled_retrieval_embedding_unavailable",
                public_message=(
                    "受控在线检索需要的 Qwen 本地 Runtime 当前不可用。"
                ),
                status_code=503,
            ) from error
        except (OnlineEmbeddingIntegrityError, OnlineEmbeddingError) as error:
            raise ControlledRetrievalApiError(
                code="controlled_retrieval_embedding_integrity_error",
                public_message=(
                    "Qwen Runtime、模型修订、Tokenizer 或向量合同发生漂移。"
                ),
                status_code=503,
            ) from error
        embedding_ms = _elapsed_ms(embedding_started)
        if (
            embedding.runtime_fingerprint
            != self._config.upstream.embedding_runtime_fingerprint
        ):
            raise ControlledRetrievalApiError(
                code="controlled_retrieval_runtime_identity_drift",
                public_message="在线 Query Runtime 与 M12 Config 身份不一致。",
                status_code=503,
            )

        parameters = self._config.retrieval
        try:
            bm25_started = perf_counter()
            bm25_page = self._search_backend.search_bm25(
                index_name=self._config.upstream.index_alias,
                query=resolution.normalized_query,
                filters=filters,
                fields=parameters.bm25_fields,
                top_k=parameters.bm25_top_k,
            )
            bm25_ms = _elapsed_ms(bm25_started)
            bm25_results = self._rank_hits(
                bm25_page,
                filters=filters,
                corpus=corpus,
                score_precision_decimals=(
                    parameters.bm25_score_precision_decimals
                ),
            )

            dense_started = perf_counter()
            dense_page = self._search_backend.search_dense(
                index_name=self._config.upstream.index_alias,
                query_vector=embedding.vector,
                filters=filters,
                vector_field=parameters.dense_vector_field,
                top_k=parameters.dense_top_k,
                num_candidates=parameters.dense_num_candidates,
            )
            dense_ms = _elapsed_ms(dense_started)
            dense_results = self._rank_hits(
                dense_page,
                filters=filters,
                corpus=corpus,
                score_precision_decimals=(
                    parameters.dense_score_precision_decimals
                ),
            )
        except SearchIndexUnavailableError as error:
            raise ControlledRetrievalApiError(
                code="controlled_retrieval_search_unavailable",
                public_message="Elasticsearch 或 Foundation Alias 当前不可用。",
                status_code=503,
            ) from error
        except (SearchIndexIntegrityError, SearchIndexError) as error:
            raise ControlledRetrievalApiError(
                code="controlled_retrieval_search_integrity_error",
                public_message=(
                    "Elasticsearch 返回结果与不可变 Child/Index 身份不一致。"
                ),
                status_code=500,
            ) from error
        except ValueError as error:
            raise ControlledRetrievalApiError(
                code="controlled_retrieval_search_contract_error",
                public_message="在线检索参数或返回结果违反受控合同。",
                status_code=500,
            ) from error

        fusion_started = perf_counter()
        try:
            rrf_results, rrf_trace = fuse_online_rrf(
                bm25_results=bm25_results,
                dense_results=dense_results,
                parameters=parameters,
            )
        except ValueError as error:
            raise ControlledRetrievalApiError(
                code="controlled_retrieval_rrf_integrity_error",
                public_message="BM25 与 Dense 对同一 Child 的元数据不一致。",
                status_code=500,
            ) from error
        fusion_ms = _elapsed_ms(fusion_started)

        context_started = perf_counter()
        try:
            context_pack = compile_context_pack(
                query=resolution,
                ranked_results=rrf_results,
                children=corpus.children,
                parents=corpus.parents,
                documents=corpus.documents,
                config=self._config.context_compiler,
                temporal_relation_resolution_applied=(
                    temporal_resolution is not None
                ),
                additional_assumptions=(
                    temporal_resolution.assumptions
                    if temporal_resolution is not None
                    else ()
                ),
            )
        except ValueError as error:
            raise ControlledRetrievalApiError(
                code="controlled_retrieval_context_integrity_error",
                public_message=(
                    "Parent 扩展、Evidence 分组或 Context Budget 身份不一致。"
                ),
                status_code=500,
            ) from error
        context_ms = _elapsed_ms(context_started)
        timing = ControlledTimingDetail(
            router_milliseconds=router_ms,
            corpus_milliseconds=corpus_ms,
            temporal_resolution_milliseconds=temporal_ms,
            query_embedding_milliseconds=embedding_ms,
            bm25_wall_milliseconds=bm25_ms,
            bm25_engine_milliseconds=bm25_page.took_milliseconds,
            dense_wall_milliseconds=dense_ms,
            dense_engine_milliseconds=dense_page.took_milliseconds,
            fusion_milliseconds=fusion_ms,
            context_compiler_milliseconds=context_ms,
            total_milliseconds=_elapsed_ms(total_started),
        )
        trace_id = _build_trace_id(
            config=self._config,
            resolution=resolution,
            filters=filters,
            embedding=embedding,
            bm25=bm25_results,
            dense=dense_results,
            rrf=rrf_results,
            context_pack=context_pack,
            temporal_resolution=temporal_resolution,
        )
        return ControlledRetrievalResponse(
            status="ONLINE_RETRIEVAL_COMPLETED",
            trace_id=trace_id,
            config_version=self._config.config_version,
            config_fingerprint=self._config.fingerprint,
            temporal_config_version=self._temporal_config.config_version,
            temporal_config_fingerprint=self._temporal_config.fingerprint,
            index_alias=self._config.upstream.index_alias,
            query=_query_detail(resolution),
            filters=_filter_detail(
                resolution,
                document_ids=document_ids,
            ),
            temporal_resolution=(
                _temporal_resolution_detail(temporal_resolution)
                if temporal_resolution is not None
                else None
            ),
            runtime=ControlledRuntimeDetail(
                candidate_id=embedding.candidate_id,
                runtime_fingerprint=embedding.runtime_fingerprint,
                query_token_count=embedding.token_count,
                model_loaded_in_api=True,
                reranker_decision="NO_RERANKER_PASSED",
                reranker_fallback="rrf",
            ),
            lanes=(
                _lane_detail(
                    "bm25",
                    results=bm25_results,
                    top_k=parameters.bm25_top_k,
                    engine_milliseconds=bm25_page.took_milliseconds,
                    wall_milliseconds=bm25_ms,
                ),
                _lane_detail(
                    "dense",
                    results=dense_results,
                    top_k=parameters.dense_top_k,
                    engine_milliseconds=dense_page.took_milliseconds,
                    wall_milliseconds=dense_ms,
                ),
                _lane_detail(
                    "rrf",
                    results=rrf_results,
                    top_k=parameters.rrf_top_k,
                    engine_milliseconds=None,
                    wall_milliseconds=fusion_ms,
                    rrf_trace=rrf_trace,
                ),
            ),
            context_pack=_context_pack_detail(context_pack),
            timing=timing,
            trace=_completed_trace(
                resolution=resolution,
                filters=filters,
                embedding=embedding,
                context_pack=context_pack,
                temporal_resolution=temporal_resolution,
            ),
            capability_boundary=ControlledCapabilityBoundaryDetail(
                controlled_online_query_available=True,
                live_query_executed=True,
                query_router_executed=True,
                selected_embedding_loaded=True,
                bm25_executed=True,
                dense_executed=True,
                rrf_executed=True,
                reranker_executed=False,
                context_pack_compiled=True,
                temporal_relation_resolution_executed=(
                    temporal_resolution is not None
                ),
                agent_tools_executed=False,
                multimodal_model_executed=False,
                answer_generated=False,
                production_approved=False,
                retrieval_quality_claimable=False,
            ),
            limitations=_limitations(),
        )

    def _verify_upstream(self) -> None:
        try:
            hybrid = self._hybrid_verifier.get_foundation()
            reranker = self._reranker_verifier.get_foundation()
        except HybridRetrievalAuditError as error:
            raise ControlledRetrievalApiError(
                code="controlled_retrieval_hybrid_upstream_error",
                public_message="M12 无法复核 M10 或实时 Foundation Alias。",
                status_code=error.status_code,
            ) from error
        except RerankerSelectionAuditError as error:
            raise ControlledRetrievalApiError(
                code="controlled_retrieval_reranker_upstream_error",
                public_message="M12 无法复核 M11 的 RRF fallback 决策。",
                status_code=error.status_code,
            ) from error
        upstream = self._config.upstream
        if (
            hybrid.artifact.report_version
            != upstream.hybrid_report_version
            or hybrid.artifact.report_fingerprint
            != upstream.hybrid_report_fingerprint
            or hybrid.artifact.run_id != upstream.hybrid_run_id
            or hybrid.source.index_name != upstream.index_name
            or hybrid.source.alias_name != upstream.index_alias
            or hybrid.source.index_identity != upstream.index_identity
            or hybrid.decision.recommended_strategy != "rrf"
            or reranker.artifact.report_version
            != upstream.reranker_report_version
            or reranker.artifact.report_fingerprint
            != upstream.reranker_report_fingerprint
            or reranker.artifact.run_id != upstream.reranker_run_id
            or reranker.decision.status != upstream.reranker_decision
            or reranker.decision.selected_candidate_id is not None
            or reranker.decision.fallback_strategy != "rrf"
        ):
            raise ControlledRetrievalApiError(
                code="controlled_retrieval_upstream_identity_drift",
                public_message="M10/M11 报告、索引或 RRF fallback 身份发生漂移。",
                status_code=500,
            )

    def _verify_temporal_upstream(
        self,
        corpus: OnlineCorpusSnapshot,
    ) -> None:
        upstream = self._temporal_config.upstream
        if (
            upstream.corpus_id != corpus.corpus.corpus_id
            or upstream.corpus_version != corpus.corpus.corpus_version
            or upstream.corpus_fingerprint != corpus.corpus.fingerprint
            or upstream.batch_report_version
            != corpus.batch_report.report_version
            or upstream.batch_report_fingerprint
            != corpus.batch_report.fingerprint
            or upstream.controlled_retrieval_config_version
            != self._config.config_version
            or upstream.controlled_retrieval_config_fingerprint
            != self._config.fingerprint
        ):
            raise TemporalAsOfIntegrityError(
                "M13 Config conflicts with M7 or M12 identities"
            )

    def _rank_hits(
        self,
        page: SearchResultPage,
        *,
        filters: SearchQueryFilters,
        corpus: OnlineCorpusSnapshot,
        score_precision_decimals: int,
    ) -> tuple[OnlineRetrievalResult, ...]:
        results: list[OnlineRetrievalResult] = []
        for rank, hit in enumerate(page.hits, start=1):
            child = corpus.children.get(hit.chunk_id)
            document = corpus.documents.get(hit.document_id)
            if child is None or document is None:
                raise SearchIndexIntegrityError(
                    "Search hit is outside the immutable online corpus."
                )
            self._validate_hit(
                hit,
                child=child,
                document=document,
                chunk_set_hash=corpus.chunk_set_hashes[hit.document_id],
                filters=filters,
            )
            results.append(
                retrieval_result_from_child(
                    rank=rank,
                    score=round(hit.score, score_precision_decimals),
                    child=child,
                    document=document,
                )
            )
        return tuple(results)

    def _validate_hit(
        self,
        hit: SearchHit,
        *,
        child: ChildChunk,
        document: RetrievalDocumentMetadata,
        chunk_set_hash: str,
        filters: SearchQueryFilters,
    ) -> None:
        contextualized = f"{child.context_prefix}\n{child.content}"
        if (
            hit.parent_chunk_id != child.parent_chunk_id
            or hit.document_id != document.document_id
            or hit.company_code != document.company_code
            or hit.document_type != document.document_type
            or hit.published_date != document.published_date.isoformat()
            or hit.section_path != child.section_path
            or hit.page_number != child.page_number
            or hit.content != child.content
            or hit.contextualized_content != contextualized
            or hit.content_hash != child.content_hash
            or hit.contextualized_content_hash
            != child.contextualized_content_hash
            or hit.source_block_ids != child.source_block_ids
            or hit.chunk_set_hash != chunk_set_hash
            or hit.embedding_config_fingerprint
            != self._config.upstream.embedding_config_fingerprint
            or hit.index_config_fingerprint
            != self._config.upstream.index_config_fingerprint
            or hit.company_code not in filters.company_codes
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
            raise SearchIndexIntegrityError(
                f"Search hit identity drifted for {hit.chunk_id!r}."
            )

    def _stopped_response(
        self,
        *,
        resolution: QueryResolution,
        router_ms: float,
        total_started: float,
        corpus_ms: float = 0,
        temporal_ms: float = 0,
    ) -> ControlledRetrievalResponse:
        response_status = cast(
            Literal[
                "CLARIFICATION_REQUIRED",
                "REFUSED",
                "ROUTE_DEFERRED",
            ],
            resolution.status,
        )
        trace_id = _build_stopped_trace_id(
            config=self._config,
            temporal_config=self._temporal_config,
            resolution=resolution,
        )
        return ControlledRetrievalResponse(
            status=response_status,
            trace_id=trace_id,
            config_version=self._config.config_version,
            config_fingerprint=self._config.fingerprint,
            temporal_config_version=self._temporal_config.config_version,
            temporal_config_fingerprint=self._temporal_config.fingerprint,
            index_alias=self._config.upstream.index_alias,
            query=_query_detail(resolution),
            filters=_filter_detail(resolution, document_ids=()),
            temporal_resolution=None,
            runtime=ControlledRuntimeDetail(
                candidate_id=None,
                runtime_fingerprint=None,
                query_token_count=None,
                model_loaded_in_api=self._embedder.model_loaded,
                reranker_decision="NO_RERANKER_PASSED",
                reranker_fallback="rrf",
            ),
            lanes=(),
            context_pack=None,
            timing=ControlledTimingDetail(
                router_milliseconds=router_ms,
                corpus_milliseconds=corpus_ms,
                temporal_resolution_milliseconds=temporal_ms,
                query_embedding_milliseconds=0,
                bm25_wall_milliseconds=0,
                bm25_engine_milliseconds=None,
                dense_wall_milliseconds=0,
                dense_engine_milliseconds=None,
                fusion_milliseconds=0,
                context_compiler_milliseconds=0,
                total_milliseconds=_elapsed_ms(total_started),
            ),
            trace=(
                ControlledTraceStepDetail(
                    sequence=1,
                    code="QUERY_ROUTED",
                    label="Deterministic Query Router",
                    detail=(
                        f"{resolution.route} / "
                        f"{', '.join(resolution.reason_codes)}"
                    ),
                    status="COMPLETED",
                ),
                ControlledTraceStepDetail(
                    sequence=2,
                    code="EXECUTION_STOPPED",
                    label="Controlled boundary",
                    detail=resolution.user_message,
                    status="STOPPED",
                ),
            ),
            capability_boundary=ControlledCapabilityBoundaryDetail(
                controlled_online_query_available=True,
                live_query_executed=False,
                query_router_executed=True,
                selected_embedding_loaded=self._embedder.model_loaded,
                bm25_executed=False,
                dense_executed=False,
                rrf_executed=False,
                reranker_executed=False,
                context_pack_compiled=False,
                temporal_relation_resolution_executed=False,
                agent_tools_executed=False,
                multimodal_model_executed=False,
                answer_generated=False,
                production_approved=False,
                retrieval_quality_claimable=False,
            ),
            limitations=_limitations(),
        )


def _required_company(resolution: QueryResolution) -> str:
    if resolution.company_code is None:
        raise ValueError("executable query lacks a company")
    return resolution.company_code


def _no_document_resolution(
    resolution: QueryResolution,
    *,
    reason_code: str,
    user_message: str,
) -> QueryResolution:
    return QueryResolution.model_validate(
        {
            **resolution.model_dump(mode="python"),
            "status": "CLARIFICATION_REQUIRED",
            "reason_codes": (
                *resolution.reason_codes,
                reason_code,
            ),
            "user_message": user_message,
        }
    )


def _query_detail(resolution: QueryResolution) -> ControlledQueryDetail:
    return ControlledQueryDetail(
        execution_status=resolution.status,
        raw_query=resolution.raw_query,
        normalized_query=resolution.normalized_query,
        language=resolution.language,
        route=resolution.route,
        company_code=resolution.company_code,
        detected_company_codes=resolution.detected_company_codes,
        document_types=resolution.document_types,
        event_type=resolution.event_type,
        temporal=ControlledTemporalDetail(
            as_of=resolution.temporal.as_of,
            published_from=resolution.temporal.published_from,
            published_to=resolution.temporal.published_to,
            report_year=resolution.temporal.report_year,
            latest_only=resolution.temporal.latest_only,
            date_mentions=resolution.temporal.date_mentions,
            sort_constraint=resolution.temporal.sort_constraint,
        ),
        reason_codes=resolution.reason_codes,
        user_message=resolution.user_message,
    )


def _filter_detail(
    resolution: QueryResolution,
    *,
    document_ids: tuple[str, ...],
) -> ControlledFilterDetail:
    return ControlledFilterDetail(
        company_codes=(
            (resolution.company_code,)
            if resolution.company_code is not None
            else ()
        ),
        document_ids=document_ids,
        document_types=resolution.document_types,
        published_from=resolution.temporal.published_from,
        published_to=resolution.temporal.published_to,
        as_of=resolution.temporal.as_of,
        latest_document_only=resolution.temporal.latest_only,
        hard_filter_applied=bool(
            resolution.company_code
            or document_ids
            or resolution.document_types
            or resolution.temporal.published_from
            or resolution.temporal.published_to
        ),
    )


def _lane_detail(
    strategy: Literal["bm25", "dense", "rrf"],
    *,
    results: tuple[OnlineRetrievalResult, ...],
    top_k: int,
    engine_milliseconds: int | None,
    wall_milliseconds: float,
    rrf_trace: tuple[OnlineRrfTrace, ...] = (),
) -> OnlineLaneDetail:
    traces = {trace.chunk_id: trace for trace in rrf_trace}
    return OnlineLaneDetail(
        strategy=strategy,
        top_k=top_k,
        engine_milliseconds=engine_milliseconds,
        wall_milliseconds=wall_milliseconds,
        results=tuple(
            _result_detail(
                result,
                contributions=(
                    traces[result.chunk_id].contributions
                    if result.chunk_id in traces
                    else ()
                ),
            )
            for result in results
        ),
    )


def _result_detail(
    result: OnlineRetrievalResult,
    *,
    contributions: tuple[OnlineRrfContribution, ...] = (),
) -> OnlineResultDetail:
    return OnlineResultDetail(
        rank=result.rank,
        score=result.score,
        chunk_id=result.chunk_id,
        parent_chunk_id=result.parent_chunk_id,
        document_id=result.document_id,
        company_code=result.company_code,
        document_type=result.document_type,
        published_date=result.published_date,
        page_number=result.page_number,
        section_path=result.section_path,
        content_hash=result.content_hash,
        content_excerpt=result.content_excerpt,
        source_spans=tuple(
            _source_span_detail(span) for span in result.source_spans
        ),
        contributions=tuple(
            OnlineContributionDetail(
                source=item.source,
                source_rank=item.source_rank,
                source_score=item.source_score,
                weight=item.weight,
                contribution=item.contribution,
            )
            for item in contributions
        ),
    )


def _source_span_detail(span: ChunkSourceSpan) -> OnlineSourceSpanDetail:
    return OnlineSourceSpanDetail(
        block_id=span.block_id,
        page_index=span.page_index,
        page_number=span.page_number,
        start_char=span.start_char,
        end_char=span.end_char,
        bbox=OnlineRectDetail(
            x0=span.bbox.x0,
            y0=span.bbox.y0,
            x1=span.bbox.x1,
            y1=span.bbox.y1,
        ),
        overlap_from_previous=span.overlap_from_previous,
    )


def _context_pack_detail(context: ContextPack) -> ContextPackDetail:
    return ContextPackDetail(
        schema_version=context.schema_version,
        fingerprint=context.fingerprint,
        query=context.query,
        route=context.route,
        company_code=context.company_code,
        coverage=tuple(
            ContextCoverageDetail(
                requirement=item.requirement,
                status=item.status,
                evidence_ids=item.evidence_ids,
                note=item.note,
            )
            for item in context.coverage
        ),
        evidence_groups=tuple(
            ContextEvidenceGroupDetail(
                group_id=group.group_id,
                parent_chunk_id=group.parent_chunk_id,
                document_id=group.document_id,
                company_code=group.company_code,
                title=group.title,
                document_type=group.document_type,
                report_period=group.report_period,
                published_date=group.published_date,
                section_path=group.section_path,
                page_start=group.page_start,
                page_end=group.page_end,
                context_mode=group.context_mode,
                context_text=group.context_text,
                context_units=group.context_units,
                neighbor_child_ids=group.neighbor_child_ids,
                evidence=tuple(
                    ContextEvidenceDetail(
                        evidence_id=evidence.evidence_id,
                        retrieval_rank=evidence.retrieval_rank,
                        retrieval_score=evidence.retrieval_score,
                        chunk_id=evidence.chunk_id,
                        parent_chunk_id=evidence.parent_chunk_id,
                        document_id=evidence.document_id,
                        company_code=evidence.company_code,
                        title=evidence.title,
                        document_type=evidence.document_type,
                        report_period=evidence.report_period,
                        published_date=evidence.published_date,
                        page_number=evidence.page_number,
                        section_path=evidence.section_path,
                        quote=evidence.quote,
                        source_spans=tuple(
                            _source_span_detail(span)
                            for span in evidence.source_spans
                        ),
                    )
                    for evidence in group.evidence
                ),
            )
            for group in context.evidence_groups
        ),
        assumptions=context.assumptions,
        allowed_citation_ids=context.allowed_citation_ids,
        budget=ContextBudgetDetail(
            unit_name=context.budget.unit_name,
            unit_version=context.budget.unit_version,
            maximum_units=context.budget.maximum_units,
            used_units=context.budget.used_units,
            remaining_units=context.budget.remaining_units,
            exact_model_tokens=False,
        ),
        reranker_applied=False,
        temporal_relation_resolution_applied=(
            context.temporal_relation_resolution_applied
        ),
        answer_generation_allowed=False,
    )


def _temporal_resolution_detail(
    resolution: TemporalAsOfResolution,
) -> TemporalAsOfResolutionDetail:
    return TemporalAsOfResolutionDetail(
        schema_version=resolution.schema_version,
        fingerprint=resolution.fingerprint,
        config_version=resolution.config_version,
        config_fingerprint=resolution.config_fingerprint,
        mode=resolution.mode,
        company_code=resolution.company_code,
        event_id=resolution.event_id,
        event_status=resolution.event_status,
        requested_as_of=resolution.requested_as_of,
        effective_as_of=resolution.effective_as_of,
        as_of_source=resolution.as_of_source,
        available_document_ids=resolution.available_document_ids,
        eligible_document_ids=resolution.eligible_document_ids,
        excluded_future_document_ids=(
            resolution.excluded_future_document_ids
        ),
        current_document_id=resolution.current_document_id,
        prior_document_id=resolution.prior_document_id,
        retrieval_document_ids=resolution.retrieval_document_ids,
        document_states=tuple(
            TemporalDocumentStateDetail(
                document_id=state.document_id,
                document_type=state.document_type,
                report_period=state.report_period,
                published_date=state.published_date,
                availability=state.availability,
                role=state.role,
                eligible_for_query=state.eligible_for_query,
                selected_for_retrieval=state.selected_for_retrieval,
            )
            for state in resolution.document_states
        ),
        progression_edges=tuple(
            TemporalProgressionEdgeDetail(
                relation_id=edge.relation_id,
                relation_type=edge.relation_type,
                source_document_id=edge.source_document_id,
                target_document_id=edge.target_document_id,
                source_published_date=edge.source_published_date,
                target_published_date=edge.target_published_date,
                effective_at=edge.effective_at,
                evidence_block_id=edge.evidence_block_id,
                evidence_page_number=edge.evidence_page_number,
                evidence_chunk_ids=edge.evidence_chunk_ids,
                rationale=edge.rationale,
            )
            for edge in resolution.progression_edges
        ),
        relation_types_applied=resolution.relation_types_applied,
        correction_resolution_applied=False,
        supersession_resolution_applied=False,
        cancellation_resolution_applied=False,
        conflict_resolution_applied=False,
        assumptions=resolution.assumptions,
    )


def _completed_trace(
    *,
    resolution: QueryResolution,
    filters: SearchQueryFilters,
    embedding: QueryEmbedding,
    context_pack: ContextPack,
    temporal_resolution: TemporalAsOfResolution | None,
) -> tuple[ControlledTraceStepDetail, ...]:
    steps: list[ControlledTraceStepDetail] = [
        ControlledTraceStepDetail(
            sequence=1,
            code="QUERY_ROUTED",
            label="Deterministic Query Router",
            detail=(
                f"{resolution.route}; company={resolution.company_code}; "
                f"reasons={','.join(resolution.reason_codes)}"
            ),
            status="COMPLETED",
        ),
    ]
    if temporal_resolution is not None:
        steps.append(
            ControlledTraceStepDetail(
                sequence=len(steps) + 1,
                code="TEMPORAL_AS_OF_RESOLVED",
                label="Temporal / As-Of resolver",
                detail=(
                    f"{temporal_resolution.mode}; "
                    f"as_of={temporal_resolution.effective_as_of}; "
                    f"current={temporal_resolution.current_document_id}; "
                    f"prior={temporal_resolution.prior_document_id or 'none'}"
                ),
                status="COMPLETED",
            )
        )
    steps.extend(
        (
        ControlledTraceStepDetail(
            sequence=len(steps) + 1,
            code="HARD_FILTERS_RESOLVED",
            label="Metadata filters",
            detail=(
                f"{len(filters.document_ids)} immutable filings; "
                f"published_to={filters.published_to or 'none'}"
            ),
            status="COMPLETED",
        ),
        ControlledTraceStepDetail(
            sequence=len(steps) + 2,
            code="QUERY_EMBEDDED",
            label="Selected Qwen embedding",
            detail=(
                f"{embedding.token_count} tokens; "
                f"runtime={embedding.runtime_fingerprint[:12]}"
            ),
            status="COMPLETED",
        ),
        ControlledTraceStepDetail(
            sequence=len(steps) + 3,
            code="HYBRID_RETRIEVAL_EXECUTED",
            label="BM25 + Dense + RRF",
            detail="Identical hard filters; application RRF k=60.",
            status="COMPLETED",
        ),
        ControlledTraceStepDetail(
            sequence=len(steps) + 4,
            code="RERANKER_SKIPPED",
            label="M11 decision",
            detail="NO_RERANKER_PASSED; RRF order retained.",
            status="SKIPPED",
        ),
        ControlledTraceStepDetail(
            sequence=len(steps) + 5,
            code="CONTEXT_PACK_COMPILED",
            label="Parent/neighbor Context Compiler",
            detail=(
                f"{len(context_pack.allowed_citation_ids)} Evidence IDs; "
                f"{context_pack.budget.used_units}/"
                f"{context_pack.budget.maximum_units} budget units."
            ),
            status="COMPLETED",
        ),
        )
    )
    return tuple(steps)


def _build_stopped_trace_id(
    *,
    config: ControlledRetrievalConfig,
    temporal_config: TemporalAsOfConfig,
    resolution: QueryResolution,
) -> str:
    return _sha256_payload(
        {
            "config_fingerprint": config.fingerprint,
            "temporal_config_fingerprint": temporal_config.fingerprint,
            "query": resolution.model_dump(mode="json"),
            "status": resolution.status,
        }
    )


def _build_trace_id(
    *,
    config: ControlledRetrievalConfig,
    resolution: QueryResolution,
    filters: SearchQueryFilters,
    embedding: QueryEmbedding,
    bm25: tuple[OnlineRetrievalResult, ...],
    dense: tuple[OnlineRetrievalResult, ...],
    rrf: tuple[OnlineRetrievalResult, ...],
    context_pack: ContextPack,
    temporal_resolution: TemporalAsOfResolution | None,
) -> str:
    return _sha256_payload(
        {
            "config_fingerprint": config.fingerprint,
            "context_pack_fingerprint": context_pack.fingerprint,
            "embedding_runtime_fingerprint": embedding.runtime_fingerprint,
            "filters": filters.model_dump(mode="json"),
            "query": resolution.model_dump(mode="json"),
            "temporal_resolution_fingerprint": (
                temporal_resolution.fingerprint
                if temporal_resolution is not None
                else None
            ),
            "rankings": {
                "bm25": _ranking_identity(bm25),
                "dense": _ranking_identity(dense),
                "rrf": _ranking_identity(rrf),
            },
        }
    )


def _ranking_identity(
    results: tuple[OnlineRetrievalResult, ...],
) -> list[Mapping[str, object]]:
    return [
        {
            "chunk_id": result.chunk_id,
            "rank": result.rank,
            "score": result.score,
        }
        for result in results
    ]


def _sha256_payload(payload: Mapping[str, object]) -> str:
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def _elapsed_ms(started: float) -> float:
    return round((perf_counter() - started) * 1_000, 6)


def _limitations() -> tuple[str, ...]:
    return (
        "The controlled corpus contains only AAPL and NVDA public filings.",
        "Online timings are single-request observations, not p95/p99 or SLA evidence.",
        "Temporal resolution applies only source-backed PROGRESSES relations; "
        "correction, supersession, cancellation, and conflict resolution are "
        "unavailable.",
        "M13 does not generate an answer, execute Agent tools, or run a "
        "multimodal model.",
        "No reranker is executed because both M11 candidates failed the frozen gate.",
        "Production approval and unbiased final-test claims remain unavailable.",
    )
