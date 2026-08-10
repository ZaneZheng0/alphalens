"""FastAPI application factory."""

import logging
from collections.abc import Callable
from pathlib import Path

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
from alphalens_core.multimodal import (
    LocalVisualAssetStore,
    MinioVisualAssetStore,
    VisualAssetStore,
)
from alphalens_core.retrieval import load_controlled_retrieval_config
from alphalens_core.temporal import load_temporal_as_of_config
from fastapi import APIRouter, Depends, FastAPI, Request, Response

from alphalens_api.agent.runtime import build_agent_task_service
from alphalens_api.agent.service import AgentTaskService
from alphalens_api.corpora.router import create_corpus_router
from alphalens_api.corpora.service import TemporalCorpusFoundationService
from alphalens_api.corrections.router import create_correction_router
from alphalens_api.corrections.service import CorrectionTemporalService
from alphalens_api.database import create_database_engine, create_session_factory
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
from alphalens_api.final_foundation.router import create_final_foundation_router
from alphalens_api.final_foundation.service import (
    FinalFoundationPaths,
    FinalFoundationService,
)
from alphalens_api.health import build_runtime_readiness_probe
from alphalens_api.indexes.router import create_index_foundation_router
from alphalens_api.indexes.service import IndexFoundationAuditService
from alphalens_api.multimodal.router import create_multimodal_router
from alphalens_api.multimodal.service import SelectiveMultimodalService
from alphalens_api.operations.persistence import DocumentOperationRepository
from alphalens_api.operations.router import create_operations_router
from alphalens_api.operations.service import (
    DocumentOperationsPaths,
    DocumentOperationsService,
)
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
from alphalens_api.security import (
    LocalSessionService,
    create_security_router,
    install_redacting_log_filter,
)
from alphalens_api.security.middleware import (
    InMemoryRequestGuardMiddleware,
    RequestGuardConfig,
)
from alphalens_api.security.router import require_admin_session
from alphalens_api.settings import Settings, get_settings
from alphalens_api.unified_eval.notes import EvalBadCaseNoteRepository
from alphalens_api.unified_eval.router import create_unified_eval_router
from alphalens_api.unified_eval.service import UnifiedEvalService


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
        lexical_reference_path=(settings.embedding_selection_lexical_reference_path),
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
        manifest_catalog=DocumentManifestCatalog(settings.manifest_directory),
    )


def build_index_foundation_service(
    settings: Settings,
) -> IndexFoundationAuditService:
    index_config = load_index_config(settings.foundation_index_config_path)
    return IndexFoundationAuditService(
        selection_config_path=settings.embedding_selection_config_path,
        selection_report_path=settings.embedding_selection_report_path,
        foundation_embedding_config_path=(settings.foundation_embedding_config_path),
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


def build_final_foundation_service(settings: Settings) -> FinalFoundationService:
    index_config = load_index_config(settings.final_index_config_path)
    return FinalFoundationService(
        paths=FinalFoundationPaths(
            repository_root=Path.cwd(),
            corpus_path=settings.final_corpus_path,
            dataset_path=settings.final_eval_dataset_path,
            holdback_path=settings.final_holdback_path,
            market_config_path=settings.final_market_config_path,
            market_manifest_path=settings.final_market_manifest_path,
            foundation_embedding_config_path=settings.foundation_embedding_config_path,
            final_embedding_config_path=settings.final_embedding_config_path,
            final_embedding_manifest_path=settings.final_embedding_manifest_path,
            final_index_report_path=settings.final_index_report_path,
        ),
        final_index_config=index_config,
        search_backend=ElasticsearchSearchIndexBackend(
            url=settings.elasticsearch_url,
            request_timeout_seconds=index_config.request_timeout_seconds,
        ),
    )


def build_unified_eval_service(settings: Settings) -> UnifiedEvalService:
    engine = create_database_engine(settings.database_url)
    return UnifiedEvalService(
        report_path=settings.unified_eval_report_path,
        performance_report_path=settings.performance_acceptance_report_path,
        security_report_path=settings.security_acceptance_report_path,
        note_repository=EvalBadCaseNoteRepository(create_session_factory(engine)),
        close_callback=engine.dispose,
    )


def build_document_operations_service(
    settings: Settings,
) -> DocumentOperationsService:
    engine = create_database_engine(settings.database_url)
    return DocumentOperationsService(
        paths=DocumentOperationsPaths(
            repository_root=Path.cwd(),
            final_corpus_path=settings.final_corpus_path,
            final_embedding_manifest_path=settings.final_embedding_manifest_path,
            final_index_report_path=settings.final_index_report_path,
            vector_cache_root=settings.document_operations_vector_cache_root,
        ),
        repository=DocumentOperationRepository(create_session_factory(engine)),
        environment=settings.environment,
        close_callback=engine.dispose,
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
        foundation_embedding_config_path=(settings.foundation_embedding_config_path),
        foundation_embedding_manifest_path=(settings.foundation_embedding_manifest_path),
        foundation_index_report_path=(settings.foundation_index_report_path),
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
    config = load_controlled_retrieval_config(settings.controlled_retrieval_config_path)
    temporal_config = load_temporal_as_of_config(settings.temporal_as_of_config_path)
    index_config = load_index_config(settings.foundation_index_config_path)
    return ControlledOnlineRetrievalService(
        config=config,
        temporal_config=temporal_config,
        corpus_provider=ArtifactOnlineCorpusProvider(
            config=config,
            corpus_path=settings.temporal_corpus_path,
            batch_report_path=settings.temporal_batch_report_path,
            manifest_catalog=DocumentManifestCatalog(settings.manifest_directory),
            chunk_set_store=build_chunk_set_store(settings),
        ),
        embedder=LazyQwenQueryEmbedder(
            selection_config_path=settings.embedding_selection_config_path,
            selection_report_path=settings.embedding_selection_report_path,
            foundation_config_path=(settings.foundation_embedding_config_path),
            runtime_root=settings.model_runtime_root,
        ),
        search_backend=ElasticsearchSearchIndexBackend(
            url=settings.elasticsearch_url,
            request_timeout_seconds=index_config.request_timeout_seconds,
        ),
        hybrid_verifier=hybrid_verifier,
        reranker_verifier=reranker_verifier,
    )


def build_correction_temporal_service(
    settings: Settings,
    document_service: DocumentService,
) -> CorrectionTemporalService:
    return CorrectionTemporalService(
        corpus_path=settings.correction_corpus_path,
        config_path=settings.correction_config_path,
        eval_dataset_path=settings.correction_eval_dataset_path,
        eval_report_path=settings.correction_eval_report_path,
        document_service=document_service,
    )


def build_visual_asset_store(settings: Settings) -> VisualAssetStore:
    if settings.object_store_backend == "local":
        return LocalVisualAssetStore(settings.local_object_store_root)
    return MinioVisualAssetStore(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_document_bucket,
        secure=settings.minio_secure,
    )


def build_selective_multimodal_service(
    settings: Settings,
    document_service: DocumentService,
) -> SelectiveMultimodalService:
    return SelectiveMultimodalService(
        artifact_set_path=settings.multimodal_artifact_set_path,
        config_path=settings.multimodal_config_path,
        eval_dataset_path=settings.multimodal_eval_dataset_path,
        eval_report_path=settings.multimodal_eval_report_path,
        visual_asset_store=build_visual_asset_store(settings),
        document_service=document_service,
        api_prefix=settings.api_prefix,
    )


def create_health_router(
    settings: Settings,
    readiness_probe: Callable[[], bool] | None = None,
) -> APIRouter:
    router = APIRouter()
    probe = readiness_probe or build_runtime_readiness_probe(settings)

    def liveness() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="api",
            environment=settings.environment,
        )

    def readiness(response: Response) -> HealthResponse:
        ready = probe()
        if not ready:
            response.status_code = 503
        return HealthResponse(
            status="ok" if ready else "not_ready",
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


def build_local_session_service(settings: Settings) -> LocalSessionService:
    return LocalSessionService(
        admin_password=settings.local_admin_password.get_secret_value(),
        signing_key=settings.session_signing_key.get_secret_value(),
        ttl_seconds=settings.session_ttl_seconds,
        environment=settings.environment,
    )


def create_app(
    *,
    settings: Settings | None = None,
    document_service: DocumentService | None = None,
    document_parse_service: DocumentParseService | None = None,
    document_chunk_service: DocumentChunkService | None = None,
    document_index_service: DocumentIndexService | None = None,
    retrieval_eval_service: RetrievalEvalFoundationService | None = None,
    embedding_selection_service: (EmbeddingSelectionFoundationService | None) = None,
    temporal_corpus_service: TemporalCorpusFoundationService | None = None,
    final_foundation_service: FinalFoundationService | None = None,
    unified_eval_service: UnifiedEvalService | None = None,
    index_foundation_service: IndexFoundationAuditService | None = None,
    hybrid_retrieval_service: HybridRetrievalAuditService | None = None,
    reranker_selection_service: (RerankerSelectionAuditService | None) = None,
    controlled_online_retrieval_service: (ControlledOnlineRetrievalService | None) = None,
    correction_temporal_service: CorrectionTemporalService | None = None,
    selective_multimodal_service: SelectiveMultimodalService | None = None,
    agent_task_service: AgentTaskService | None = None,
    local_session_service: LocalSessionService | None = None,
    document_operations_service: DocumentOperationsService | None = None,
    readiness_probe: Callable[[], bool] | None = None,
) -> FastAPI:
    """Create the AlphaLens API application."""

    install_redacting_log_filter(logging.getLogger())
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
    resolved_retrieval_eval_service = retrieval_eval_service or build_retrieval_eval_service(
        resolved_settings
    )
    resolved_embedding_selection_service = (
        embedding_selection_service or build_embedding_selection_service(resolved_settings)
    )
    resolved_temporal_corpus_service = temporal_corpus_service or build_temporal_corpus_service(
        resolved_settings
    )
    resolved_final_foundation_service = final_foundation_service or build_final_foundation_service(
        resolved_settings
    )
    resolved_unified_eval_service = unified_eval_service or build_unified_eval_service(
        resolved_settings
    )
    resolved_index_foundation_service = index_foundation_service or build_index_foundation_service(
        resolved_settings
    )
    resolved_hybrid_retrieval_service = hybrid_retrieval_service or build_hybrid_retrieval_service(
        resolved_settings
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
    resolved_correction_temporal_service = (
        correction_temporal_service
        or build_correction_temporal_service(
            resolved_settings,
            resolved_document_service,
        )
    )
    resolved_selective_multimodal_service = (
        selective_multimodal_service
        or build_selective_multimodal_service(
            resolved_settings,
            resolved_document_service,
        )
    )
    resolved_agent_task_service = agent_task_service or build_agent_task_service(
        resolved_settings,
        controlled_retrieval_service=(resolved_controlled_online_retrieval_service),
    )
    resolved_local_session_service = local_session_service or build_local_session_service(
        resolved_settings
    )
    resolved_document_operations_service = (
        document_operations_service
        or build_document_operations_service(resolved_settings)
    )
    application = FastAPI(
        title=resolved_settings.app_name,
        version="0.1.0",
        docs_url=f"{resolved_settings.api_prefix}/docs",
        openapi_url=f"{resolved_settings.api_prefix}/openapi.json",
    )
    application.add_middleware(
        InMemoryRequestGuardMiddleware,
        service=resolved_local_session_service,
        config=RequestGuardConfig(
            body_max_bytes=resolved_settings.request_body_max_bytes,
            window_seconds=resolved_settings.rate_limit_window_seconds,
            guest_read_limit=resolved_settings.guest_read_rate_limit,
            admin_read_limit=resolved_settings.admin_read_rate_limit,
            guest_mutation_limit=resolved_settings.guest_mutation_rate_limit,
            admin_mutation_limit=resolved_settings.admin_mutation_rate_limit,
            guest_task_limit=resolved_settings.guest_task_rate_limit,
            admin_task_limit=resolved_settings.admin_task_rate_limit,
        ),
    )
    application.include_router(
        create_health_router(resolved_settings, readiness_probe),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_security_router(
            resolved_local_session_service,
            secure_cookies=resolved_settings.environment == "production",
            cookie_path="/",
        ),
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
    def require_local_admin(request: Request) -> object:
        return require_admin_session(request, resolved_local_session_service)

    admin_dependencies = [Depends(require_local_admin)]
    application.include_router(
        create_evaluation_router(resolved_retrieval_eval_service),
        prefix=resolved_settings.api_prefix,
        dependencies=admin_dependencies,
    )
    application.include_router(
        create_embedding_selection_router(resolved_embedding_selection_service),
        prefix=resolved_settings.api_prefix,
        dependencies=admin_dependencies,
    )
    application.include_router(
        create_corpus_router(resolved_temporal_corpus_service),
        prefix=resolved_settings.api_prefix,
        dependencies=admin_dependencies,
    )
    application.include_router(
        create_final_foundation_router(resolved_final_foundation_service),
        prefix=resolved_settings.api_prefix,
        dependencies=admin_dependencies,
    )
    application.include_router(
        create_unified_eval_router(
            resolved_unified_eval_service,
            session_service=resolved_local_session_service,
        ),
        prefix=resolved_settings.api_prefix,
        dependencies=admin_dependencies,
    )
    if resolved_settings.document_operations_enabled:
        application.include_router(
            create_operations_router(
                resolved_document_operations_service,
                session_service=resolved_local_session_service,
            ),
            prefix=resolved_settings.api_prefix,
            dependencies=admin_dependencies,
        )
    application.include_router(
        create_index_foundation_router(resolved_index_foundation_service),
        prefix=resolved_settings.api_prefix,
        dependencies=admin_dependencies,
    )
    application.include_router(
        create_hybrid_retrieval_router(resolved_hybrid_retrieval_service),
        prefix=resolved_settings.api_prefix,
        dependencies=admin_dependencies,
    )
    application.include_router(
        create_reranker_selection_router(resolved_reranker_selection_service),
        prefix=resolved_settings.api_prefix,
        dependencies=admin_dependencies,
    )
    application.include_router(
        create_controlled_retrieval_router(resolved_controlled_online_retrieval_service),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_correction_router(resolved_correction_temporal_service),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_multimodal_router(resolved_selective_multimodal_service),
        prefix=resolved_settings.api_prefix,
    )
    application.router.add_event_handler(
        "shutdown",
        resolved_agent_task_service.close,
    )
    application.router.add_event_handler(
        "shutdown",
        resolved_unified_eval_service.close,
    )
    application.router.add_event_handler(
        "shutdown",
        resolved_document_operations_service.close,
    )
    return application


app = create_app()
