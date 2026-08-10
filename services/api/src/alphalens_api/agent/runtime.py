"""Shared construction of the durable Agent runtime for API and Worker."""

from alphalens_core.agent import (
    TypedToolRegistry,
    load_research_controls_config,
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
)
from alphalens_core.documents import DocumentManifestCatalog
from alphalens_core.indexing import (
    ElasticsearchSearchIndexBackend,
    load_index_config,
)
from alphalens_core.market import load_market_sql_seed
from alphalens_core.retrieval import load_controlled_retrieval_config
from alphalens_core.temporal import load_temporal_as_of_config

from alphalens_api.agent.persistence import AgentPersistenceStore
from alphalens_api.agent.service import (
    AgentTaskService,
    PostgresAgentTaskRepository,
)
from alphalens_api.agent.tools import (
    CalculateEventReturnToolAdapter,
    InspectDocumentArtifactToolAdapter,
    SearchDocumentsToolAdapter,
    SqlQueryMarketDataToolAdapter,
)
from alphalens_api.database import (
    create_database_engine,
    create_session_factory,
)
from alphalens_api.market import SqlMarketQueryRepository
from alphalens_api.rerankers.service import RerankerSelectionAuditService
from alphalens_api.retrieval.online_corpus import ArtifactOnlineCorpusProvider
from alphalens_api.retrieval.online_runtime import LazyQwenQueryEmbedder
from alphalens_api.retrieval.online_service import (
    ControlledOnlineRetrievalService,
)
from alphalens_api.retrieval.service import HybridRetrievalAuditService
from alphalens_api.settings import Settings


def build_agent_task_service(
    settings: Settings,
    *,
    controlled_retrieval_service: ControlledOnlineRetrievalService,
) -> AgentTaskService:
    """Build one externally executed Agent service over PostgreSQL."""

    config = load_single_agent_config(settings.single_agent_config_path)
    retrieval_config = load_controlled_retrieval_config(
        settings.controlled_retrieval_config_path
    )
    temporal_config = load_temporal_as_of_config(
        settings.temporal_as_of_config_path
    )
    research_controls = load_research_controls_config(
        settings.research_controls_config_path
    )
    market_seed = load_market_sql_seed(settings.market_sql_seed_path)
    answer_config = load_structured_answer_config(
        settings.structured_answer_v2_config_path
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
        or research_controls.upstream.agent_config_version
        != config.config_version
        or research_controls.upstream.agent_config_fingerprint
        != config.fingerprint
        or research_controls.upstream.controlled_retrieval_config_version
        != retrieval_config.config_version
        or research_controls.upstream.controlled_retrieval_config_fingerprint
        != retrieval_config.fingerprint
        or research_controls.market_sql.dataset_id != market_seed.dataset_id
        or research_controls.market_sql.dataset_version
        != market_seed.dataset_version
        or research_controls.market_sql.dataset_fingerprint
        != market_seed.fingerprint
        or answer_config.upstream.agent_config_version
        != config.config_version
        or answer_config.upstream.agent_config_fingerprint
        != config.fingerprint
        or answer_config.upstream.market_data_dataset_version
        != market_seed.dataset_version
        or answer_config.upstream.market_data_fingerprint
        != market_seed.fingerprint
    ):
        raise ValueError(
            "M12-M18 Config or SQL market dataset identity drifted"
        )
    engine = create_database_engine(settings.database_url)
    market_reader_engine = create_database_engine(settings.market_database_url)
    writer_session_factory = create_session_factory(engine)
    market_repository = SqlMarketQueryRepository(
        reader_session_factory=create_session_factory(market_reader_engine),
        writer_session_factory=writer_session_factory,
        policy=research_controls.market_sql,
        seed=market_seed,
    )
    registry = TypedToolRegistry(
        config=config,
        adapters=(
            SearchDocumentsToolAdapter(
                controlled_retrieval_service,
                evidence_selection=config.evidence_selection,
            ),
            InspectDocumentArtifactToolAdapter(),
            SqlQueryMarketDataToolAdapter(market_repository),
            CalculateEventReturnToolAdapter(),
        ),
    )

    def close_engines() -> None:
        market_reader_engine.dispose()
        engine.dispose()

    return AgentTaskService(
        config=config,
        retrieval_config=retrieval_config,
        tool_registry=registry,
        answer_pipeline=AnswerPipeline(
            config=answer_config,
            provider=DeterministicOfflineAnswerProvider(),
        ),
        research_controls=research_controls,
        market_query_audits=market_repository,
        repository=PostgresAgentTaskRepository(
            AgentPersistenceStore(writer_session_factory),
            config_version=config.config_version,
            config_fingerprint=config.fingerprint,
            maximum_job_attempts=settings.agent_job_max_attempts,
            close_callback=close_engines,
        ),
        external_execution=True,
    )


def build_worker_agent_task_service(settings: Settings) -> AgentTaskService:
    """Build the full retrieval and Agent runtime inside the Worker process."""

    hybrid = _build_hybrid_retrieval_service(settings)
    reranker = RerankerSelectionAuditService(
        config_path=settings.reranker_selection_config_path,
        report_path=settings.reranker_selection_report_path,
        hybrid_config_path=settings.hybrid_retrieval_config_path,
        hybrid_report_path=settings.hybrid_retrieval_report_path,
        dataset_path=settings.temporal_eval_dataset_path,
        hybrid_verifier=hybrid,
    )
    controlled = _build_controlled_retrieval_service(
        settings,
        hybrid_verifier=hybrid,
        reranker_verifier=reranker,
    )
    # The per-tool 30-second deadline remains frozen. Load the local Qwen
    # session and execute one bounded readiness embedding before the Worker
    # starts claiming Jobs so first-request initialization is not charged to
    # a user Tool call.
    controlled.prewarm_query_runtime()
    return build_agent_task_service(
        settings,
        controlled_retrieval_service=controlled,
    )


def _build_chunk_set_store(settings: Settings) -> ChunkSetStore:
    if settings.object_store_backend == "local":
        return LocalChunkSetStore(settings.local_object_store_root)
    return MinioChunkSetStore(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_document_bucket,
        secure=settings.minio_secure,
    )


def _build_hybrid_retrieval_service(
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
        foundation_index_report_path=settings.foundation_index_report_path,
        corpus_path=settings.temporal_corpus_path,
        batch_report_path=settings.temporal_batch_report_path,
        dataset_path=settings.temporal_eval_dataset_path,
        index_config=index_config,
        search_backend=ElasticsearchSearchIndexBackend(
            url=settings.elasticsearch_url,
            request_timeout_seconds=index_config.request_timeout_seconds,
        ),
    )


def _build_controlled_retrieval_service(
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
            chunk_set_store=_build_chunk_set_store(settings),
        ),
        embedder=LazyQwenQueryEmbedder(
            selection_config_path=settings.embedding_selection_config_path,
            selection_report_path=settings.embedding_selection_report_path,
            foundation_config_path=settings.foundation_embedding_config_path,
            runtime_root=settings.model_runtime_root,
        ),
        search_backend=ElasticsearchSearchIndexBackend(
            url=settings.elasticsearch_url,
            request_timeout_seconds=index_config.request_timeout_seconds,
        ),
        hybrid_verifier=hybrid_verifier,
        reranker_verifier=reranker_verifier,
    )


__all__ = ["build_agent_task_service", "build_worker_agent_task_service"]
