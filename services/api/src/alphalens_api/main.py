"""FastAPI application factory."""

from alphalens_core.agent import (
    TypedToolRegistry,
    load_market_data_snapshot,
    load_single_agent_config,
)
from alphalens_core.answer import (
    AnswerPipeline,
    DeterministicOfflineAnswerProvider,
    load_structured_answer_config,
)
from alphalens_core.chunks import (
    ChunkSetStore,
    LocalChunkSetStore,
    MinioChunkSetStore,
    load_chunk_config,
)
from alphalens_core.documents import (
    DocumentIRStore,
    DocumentManifestCatalog,
    DocumentObjectStore,
    LocalDocumentIRStore,
    LocalDocumentObjectStore,
    MinioDocumentIRStore,
    MinioDocumentObjectStore,
    load_pdf_parser_config,
)
from alphalens_core.embeddings import (
    EmbeddingSetStore,
    LocalEmbeddingSetStore,
    MinioEmbeddingSetStore,
    load_embedding_candidate_registry,
    load_embedding_config,
)
from alphalens_core.indexing import (
    ElasticsearchSearchIndexBackend,
    load_index_config,
)
from alphalens_core.retrieval import load_controlled_retrieval_config
from alphalens_core.temporal import load_temporal_as_of_config
from fastapi import APIRouter, FastAPI

from alphalens_api.agent.service import AgentTaskService
from alphalens_api.agent.tools import (
    CalculateEventReturnToolAdapter,
    InspectDocumentArtifactToolAdapter,
    QueryMarketDataToolAdapter,
    SearchDocumentsToolAdapter,
)
from alphalens_api.corpora.router import create_corpus_router
from alphalens_api.corpora.service import TemporalCorpusFoundationService
from alphalens_api.documents.chunking import DocumentChunkService
from alphalens_api.documents.indexing import DocumentIndexService
from alphalens_api.documents.parsing import (
    DocumentParseService,
)
from alphalens_api.documents.router import create_document_router
from alphalens_api.documents.service import DocumentService
from alphalens_api.evaluations.router import (
    create_embedding_selection_router,
    create_evaluation_router,
)
from alphalens_api.evaluations.service import (
    EmbeddingSelectionFoundationService,
    RetrievalEvalFoundationService,
)
from alphalens_api.indexes.router import create_index_foundation_router
from alphalens_api.indexes.service import IndexFoundationAuditService
from alphalens_api.rerankers.router import (
    create_reranker_selection_router,
)
from alphalens_api.rerankers.service import (
    RerankerSelectionAuditService,
)
from alphalens_api.research.fixture import FixtureResearchService
from alphalens_api.research.router import create_research_router
from alphalens_api.retrieval.online_corpus import (
    ArtifactOnlineCorpusProvider,
)
from alphalens_api.retrieval.online_runtime import LazyQwenQueryEmbedder
from alphalens_api.retrieval.online_service import (
    ControlledOnlineRetrievalService,
)
from alphalens_api.retrieval.router import (
    create_controlled_retrieval_router,
    create_hybrid_retrieval_router,
)
from alphalens_api.retrieval.service import HybridRetrievalAuditService
from alphalens_api.schemas import HealthResponse
from alphalens_api.settings import Settings, get_settings


def build_document_object_store(settings: Settings) -> DocumentObjectStore:
    if settings.object_store_backend == "local":
        return LocalDocumentObjectStore(settings.local_object_store_root)
    return MinioDocumentObjectStore(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_document_bucket,
        secure=settings.minio_secure,
    )


def build_document_service(settings: Settings) -> DocumentService:
    return DocumentService(
        catalog=DocumentManifestCatalog(settings.manifest_directory),
        object_store=build_document_object_store(settings),
        api_prefix=settings.api_prefix,
    )


def build_document_ir_store(settings: Settings) -> DocumentIRStore:
    if settings.object_store_backend == "local":
        return LocalDocumentIRStore(settings.local_object_store_root)
    return MinioDocumentIRStore(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_document_bucket,
        secure=settings.minio_secure,
    )


def build_document_parse_service(
    settings: Settings,
    document_service: DocumentService,
) -> DocumentParseService:
    return DocumentParseService(
        document_service=document_service,
        document_ir_store=build_document_ir_store(settings),
        parser_config=load_pdf_parser_config(settings.parser_config_path),
    )


def build_chunk_set_store(settings: Settings) -> ChunkSetStore:
    if settings.object_store_backend == "local":
        return LocalChunkSetStore(settings.local_object_store_root)
    return MinioChunkSetStore(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_document_bucket,
        secure=settings.minio_secure,
    )


def build_document_chunk_service(
    settings: Settings,
    document_service: DocumentService,
) -> DocumentChunkService:
    return DocumentChunkService(
        document_service=document_service,
        document_ir_store=build_document_ir_store(settings),
        chunk_set_store=build_chunk_set_store(settings),
        parser_config=load_pdf_parser_config(settings.parser_config_path),
        chunk_config=load_chunk_config(settings.chunk_config_path),
    )


def build_embedding_set_store(settings: Settings) -> EmbeddingSetStore:
    if settings.object_store_backend == "local":
        return LocalEmbeddingSetStore(settings.local_object_store_root)
    return MinioEmbeddingSetStore(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_document_bucket,
        secure=settings.minio_secure,
    )


def build_document_index_service(
    settings: Settings,
    document_service: DocumentService,
    document_chunk_service: DocumentChunkService,
) -> DocumentIndexService:
    index_config = load_index_config(settings.index_config_path)
    return DocumentIndexService(
        document_service=document_service,
        document_chunk_service=document_chunk_service,
        chunk_set_store=build_chunk_set_store(settings),
        embedding_set_store=build_embedding_set_store(settings),
        chunk_config=load_chunk_config(settings.chunk_config_path),
        embedding_candidate_registry=load_embedding_candidate_registry(
            settings.embedding_candidate_registry_path
        ),
        embedding_config=load_embedding_config(settings.embedding_config_path),
        index_config=index_config,
        search_backend=ElasticsearchSearchIndexBackend(
            url=settings.elasticsearch_url,
            request_timeout_seconds=index_config.request_timeout_seconds,
        ),
    )


def build_retrieval_eval_service(
    settings: Settings,
) -> RetrievalEvalFoundationService:
    return RetrievalEvalFoundationService(
        dataset_path=settings.retrieval_eval_dataset_path,
        report_path=settings.retrieval_eval_report_path,
        candidate_registry=load_embedding_candidate_registry(
            settings.embedding_candidate_registry_path
        ),
    )


def build_embedding_selection_service(
    settings: Settings,
) -> EmbeddingSelectionFoundationService:
    return EmbeddingSelectionFoundationService(
        config_path=settings.embedding_selection_config_path,
        report_path=settings.embedding_selection_report_path,
        lexical_reference_path=(
            settings.embedding_selection_lexical_reference_path
        ),
        dataset_path=settings.temporal_eval_dataset_path,
        corpus_path=settings.temporal_corpus_path,
    )


def build_temporal_corpus_service(
    settings: Settings,
) -> TemporalCorpusFoundationService:
    return TemporalCorpusFoundationService(
        corpus_path=settings.temporal_corpus_path,
        batch_report_path=settings.temporal_batch_report_path,
        dataset_path=settings.temporal_eval_dataset_path,
        manifest_catalog=DocumentManifestCatalog(
            settings.manifest_directory
        ),
    )


def build_index_foundation_service(
    settings: Settings,
) -> IndexFoundationAuditService:
    index_config = load_index_config(settings.foundation_index_config_path)
    return IndexFoundationAuditService(
        selection_config_path=settings.embedding_selection_config_path,
        selection_report_path=settings.embedding_selection_report_path,
        foundation_embedding_config_path=(
            settings.foundation_embedding_config_path
        ),
        embedding_manifest_path=settings.foundation_embedding_manifest_path,
        index_config=index_config,
        index_report_path=settings.foundation_index_report_path,
        corpus_path=settings.temporal_corpus_path,
        batch_report_path=settings.temporal_batch_report_path,
        search_backend=ElasticsearchSearchIndexBackend(
            url=settings.elasticsearch_url,
            request_timeout_seconds=index_config.request_timeout_seconds,
        ),
    )


def build_hybrid_retrieval_service(
    settings: Settings,
) -> HybridRetrievalAuditService:
    index_config = load_index_config(settings.foundation_index_config_path)
    return HybridRetrievalAuditService(
        retrieval_config_path=settings.hybrid_retrieval_config_path,
        retrieval_report_path=settings.hybrid_retrieval_report_path,
        selection_config_path=settings.embedding_selection_config_path,
        selection_report_path=settings.embedding_selection_report_path,
        foundation_embedding_config_path=(
            settings.foundation_embedding_config_path
        ),
        foundation_embedding_manifest_path=(
            settings.foundation_embedding_manifest_path
        ),
        foundation_index_report_path=(
            settings.foundation_index_report_path
        ),
        corpus_path=settings.temporal_corpus_path,
        batch_report_path=settings.temporal_batch_report_path,
        dataset_path=settings.temporal_eval_dataset_path,
        index_config=index_config,
        search_backend=ElasticsearchSearchIndexBackend(
            url=settings.elasticsearch_url,
            request_timeout_seconds=index_config.request_timeout_seconds,
        ),
    )


def build_reranker_selection_service(
    settings: Settings,
    hybrid_verifier: HybridRetrievalAuditService,
) -> RerankerSelectionAuditService:
    return RerankerSelectionAuditService(
        config_path=settings.reranker_selection_config_path,
        report_path=settings.reranker_selection_report_path,
        hybrid_config_path=settings.hybrid_retrieval_config_path,
        hybrid_report_path=settings.hybrid_retrieval_report_path,
        dataset_path=settings.temporal_eval_dataset_path,
        hybrid_verifier=hybrid_verifier,
    )


def build_controlled_online_retrieval_service(
    settings: Settings,
    *,
    hybrid_verifier: HybridRetrievalAuditService,
    reranker_verifier: RerankerSelectionAuditService,
) -> ControlledOnlineRetrievalService:
    config = load_controlled_retrieval_config(
        settings.controlled_retrieval_config_path
    )
    temporal_config = load_temporal_as_of_config(
        settings.temporal_as_of_config_path
    )
    index_config = load_index_config(settings.foundation_index_config_path)
    return ControlledOnlineRetrievalService(
        config=config,
        temporal_config=temporal_config,
        corpus_provider=ArtifactOnlineCorpusProvider(
            config=config,
            corpus_path=settings.temporal_corpus_path,
            batch_report_path=settings.temporal_batch_report_path,
            manifest_catalog=DocumentManifestCatalog(
                settings.manifest_directory
            ),
            chunk_set_store=build_chunk_set_store(settings),
        ),
        embedder=LazyQwenQueryEmbedder(
            selection_config_path=settings.embedding_selection_config_path,
            selection_report_path=settings.embedding_selection_report_path,
            foundation_config_path=(
                settings.foundation_embedding_config_path
            ),
            runtime_root=settings.model_runtime_root,
        ),
        search_backend=ElasticsearchSearchIndexBackend(
            url=settings.elasticsearch_url,
            request_timeout_seconds=index_config.request_timeout_seconds,
        ),
        hybrid_verifier=hybrid_verifier,
        reranker_verifier=reranker_verifier,
    )


def build_agent_task_service(
    settings: Settings,
    *,
    controlled_retrieval_service: ControlledOnlineRetrievalService,
) -> AgentTaskService:
    config = load_single_agent_config(settings.single_agent_config_path)
    retrieval_config = load_controlled_retrieval_config(
        settings.controlled_retrieval_config_path
    )
    temporal_config = load_temporal_as_of_config(
        settings.temporal_as_of_config_path
    )
    snapshot = load_market_data_snapshot(settings.market_data_snapshot_path)
    answer_config = load_structured_answer_config(
        settings.structured_answer_config_path
    )
    if (
        config.upstream.temporal_as_of_config_version
        != temporal_config.config_version
        or config.upstream.temporal_as_of_config_fingerprint
        != temporal_config.fingerprint
        or config.upstream.corpus_id != retrieval_config.upstream.corpus_id
        or config.upstream.corpus_version
        != retrieval_config.upstream.corpus_version
        or config.upstream.corpus_fingerprint
        != retrieval_config.upstream.corpus_fingerprint
        or config.market_data.dataset_id != snapshot.dataset_id
        or config.market_data.dataset_version != snapshot.dataset_version
        or answer_config.upstream.agent_config_version
        != config.config_version
        or answer_config.upstream.agent_config_fingerprint
        != config.fingerprint
        or answer_config.upstream.market_data_dataset_version
        != snapshot.dataset_version
        or answer_config.upstream.market_data_fingerprint
        != snapshot.fingerprint
    ):
        raise ValueError(
            "M14/M15 Config, M12/M13 identities, or market snapshot drifted"
        )
    registry = TypedToolRegistry(
        config=config,
        adapters=(
            SearchDocumentsToolAdapter(
                controlled_retrieval_service,
                evidence_selection=config.evidence_selection,
            ),
            InspectDocumentArtifactToolAdapter(),
            QueryMarketDataToolAdapter(
                snapshot=snapshot,
                maximum_calendar_span_days=(
                    config.market_data.maximum_calendar_span_days
                ),
            ),
            CalculateEventReturnToolAdapter(),
        ),
    )
    return AgentTaskService(
        config=config,
        retrieval_config=retrieval_config,
        tool_registry=registry,
        answer_pipeline=AnswerPipeline(
            config=answer_config,
            provider=DeterministicOfflineAnswerProvider(),
        ),
    )


def create_health_router(settings: Settings) -> APIRouter:
    router = APIRouter()

    def liveness() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="api",
            environment=settings.environment,
        )

    def readiness() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="api",
            environment=settings.environment,
        )

    router.add_api_route(
        "/health/live",
        liveness,
        methods=["GET"],
        response_model=HealthResponse,
        tags=["health"],
    )
    router.add_api_route(
        "/health/ready",
        readiness,
        methods=["GET"],
        response_model=HealthResponse,
        tags=["health"],
    )
    return router


def create_app(
    *,
    settings: Settings | None = None,
    document_service: DocumentService | None = None,
    document_parse_service: DocumentParseService | None = None,
    document_chunk_service: DocumentChunkService | None = None,
    document_index_service: DocumentIndexService | None = None,
    retrieval_eval_service: RetrievalEvalFoundationService | None = None,
    embedding_selection_service: (
        EmbeddingSelectionFoundationService | None
    ) = None,
    temporal_corpus_service: TemporalCorpusFoundationService | None = None,
    index_foundation_service: IndexFoundationAuditService | None = None,
    hybrid_retrieval_service: HybridRetrievalAuditService | None = None,
    reranker_selection_service: (
        RerankerSelectionAuditService | None
    ) = None,
    controlled_online_retrieval_service: (
        ControlledOnlineRetrievalService | None
    ) = None,
    agent_task_service: AgentTaskService | None = None,
) -> FastAPI:
    """Create the AlphaLens API application."""

    resolved_settings = settings or get_settings()
    resolved_document_service = document_service or build_document_service(resolved_settings)
    resolved_document_parse_service = document_parse_service or build_document_parse_service(
        resolved_settings,
        resolved_document_service,
    )
    resolved_document_chunk_service = document_chunk_service or build_document_chunk_service(
        resolved_settings,
        resolved_document_service,
    )
    resolved_document_index_service = document_index_service or build_document_index_service(
        resolved_settings,
        resolved_document_service,
        resolved_document_chunk_service,
    )
    resolved_retrieval_eval_service = (
        retrieval_eval_service
        or build_retrieval_eval_service(resolved_settings)
    )
    resolved_embedding_selection_service = (
        embedding_selection_service
        or build_embedding_selection_service(resolved_settings)
    )
    resolved_temporal_corpus_service = (
        temporal_corpus_service
        or build_temporal_corpus_service(resolved_settings)
    )
    resolved_index_foundation_service = (
        index_foundation_service
        or build_index_foundation_service(resolved_settings)
    )
    resolved_hybrid_retrieval_service = (
        hybrid_retrieval_service
        or build_hybrid_retrieval_service(resolved_settings)
    )
    resolved_reranker_selection_service = (
        reranker_selection_service
        or build_reranker_selection_service(
            resolved_settings,
            resolved_hybrid_retrieval_service,
        )
    )
    resolved_controlled_online_retrieval_service = (
        controlled_online_retrieval_service
        or build_controlled_online_retrieval_service(
            resolved_settings,
            hybrid_verifier=resolved_hybrid_retrieval_service,
            reranker_verifier=resolved_reranker_selection_service,
        )
    )
    resolved_agent_task_service = (
        agent_task_service
        or build_agent_task_service(
            resolved_settings,
            controlled_retrieval_service=(
                resolved_controlled_online_retrieval_service
            ),
        )
    )
    application = FastAPI(
        title=resolved_settings.app_name,
        version="0.1.0",
        docs_url=f"{resolved_settings.api_prefix}/docs",
        openapi_url=f"{resolved_settings.api_prefix}/openapi.json",
    )
    application.include_router(
        create_health_router(resolved_settings),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_document_router(
            resolved_document_service,
            resolved_document_parse_service,
            resolved_document_chunk_service,
            resolved_document_index_service,
        ),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_research_router(
            FixtureResearchService(resolved_document_service),
            resolved_agent_task_service,
        ),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_evaluation_router(resolved_retrieval_eval_service),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_embedding_selection_router(
            resolved_embedding_selection_service
        ),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_corpus_router(resolved_temporal_corpus_service),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_index_foundation_router(
            resolved_index_foundation_service
        ),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_hybrid_retrieval_router(
            resolved_hybrid_retrieval_service
        ),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_reranker_selection_router(
            resolved_reranker_selection_service
        ),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_controlled_retrieval_router(
            resolved_controlled_online_retrieval_service
        ),
        prefix=resolved_settings.api_prefix,
    )
    application.router.add_event_handler(
        "shutdown",
        resolved_agent_task_service.close,
    )
    return application


app = create_app()
