"""Application settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from ALPHALENS_* environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="ALPHALENS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AlphaLens API"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    manifest_directory: Path = Path("data/manifests")
    parser_config_path: Path = Path("configs/parser/pymupdf-v1.json")
    chunk_config_path: Path = Path("configs/chunking/parent-child-v1.json")
    embedding_candidate_registry_path: Path = Path("configs/embedding/candidates-v1.json")
    embedding_config_path: Path = Path("configs/embedding/deterministic-fixture-v1.json")
    index_config_path: Path = Path("configs/indexing/elasticsearch-v1.json")
    retrieval_eval_dataset_path: Path = Path(
        "data/eval/gold/finance-hard-negative-foundation-v1.json"
    )
    retrieval_eval_report_path: Path = Path("data/eval/runs/lexical-bm25-smoke-v1.json")
    temporal_corpus_path: Path = Path("data/corpora/temporal-repurchase-foundation-v1.json")
    temporal_batch_report_path: Path = Path(
        "data/corpora/reports/temporal-repurchase-foundation-v1.batch.json"
    )
    temporal_eval_dataset_path: Path = Path(
        "data/eval/gold/temporal-repurchase-heldout-foundation-v1.json"
    )
    final_corpus_path: Path = Path("data/corpora/alphalens-final-corpus-v1.json")
    final_eval_dataset_path: Path = Path("data/eval/gold/alphalens-final-gold-v1.json")
    final_holdback_path: Path = Path("data/eval/gold/alphalens-final-holdback-v1.json")
    unified_eval_report_path: Path = Path("data/eval/runs/unified-eval-v1.json")
    performance_acceptance_report_path: Path = Path(
        "data/eval/runs/m22-performance-acceptance-v1.json"
    )
    security_acceptance_report_path: Path = Path(
        "data/eval/runs/m22-security-acceptance-v1.json"
    )
    document_operations_vector_cache_root: Path = Path(
        "data/raw/model-vectors/final-corpus-v1"
    )
    document_operations_enabled: bool = True
    final_market_config_path: Path = Path("configs/market/alphalens-final-market-v1.json")
    final_market_manifest_path: Path = Path(
        "data/market/alphalens-final-market-calculations-v1.json"
    )
    embedding_selection_config_path: Path = Path(
        "configs/eval/embedding-model-selection-onnx-int8-v1.json"
    )
    embedding_selection_report_path: Path = Path(
        "data/eval/runs/embedding-model-selection-foundation-v1.json"
    )
    embedding_selection_lexical_reference_path: Path = Path(
        "data/eval/runs/temporal-repurchase-lexical-reference-v1.json"
    )
    foundation_embedding_config_path: Path = Path(
        "configs/embedding/qwen3-embedding-0.6b-foundation-v1.json"
    )
    foundation_embedding_manifest_path: Path = Path(
        "data/corpora/reports/qwen-embedding-corpus-foundation-v1.json"
    )
    final_embedding_config_path: Path = Path(
        "configs/embedding/qwen3-embedding-0.6b-final-corpus-v1.json"
    )
    final_embedding_manifest_path: Path = Path(
        "data/corpora/reports/qwen-embedding-final-corpus-v1.json"
    )
    foundation_index_config_path: Path = Path(
        "configs/indexing/elasticsearch-filings-foundation-v1.json"
    )
    foundation_index_report_path: Path = Path(
        "data/corpora/reports/qwen-corpus-index-foundation-v1.json"
    )
    final_index_config_path: Path = Path("configs/indexing/elasticsearch-final-corpus-v1.json")
    final_index_report_path: Path = Path(
        "data/corpora/reports/qwen-final-corpus-index-v1.json"
    )
    hybrid_retrieval_config_path: Path = Path(
        "configs/retrieval/hybrid-retrieval-foundation-v1.json"
    )
    hybrid_retrieval_report_path: Path = Path("data/eval/runs/hybrid-retrieval-foundation-v1.json")
    controlled_retrieval_config_path: Path = Path(
        "configs/retrieval/controlled-online-retrieval-v1.json"
    )
    temporal_as_of_config_path: Path = Path("configs/temporal/temporal-as-of-resolution-v1.json")
    correction_corpus_path: Path = Path("data/corpora/transunion-correction-foundation-v1.json")
    correction_config_path: Path = Path("configs/temporal/correction-aware-temporal-v1.json")
    correction_eval_dataset_path: Path = Path(
        "data/eval/gold/correction-temporal-foundation-v1.json"
    )
    correction_eval_report_path: Path = Path(
        "data/eval/runs/correction-temporal-foundation-v1.json"
    )
    correction_chunk_config_path: Path = Path("configs/chunking/parent-child-corrections-v1.json")
    multimodal_config_path: Path = Path("configs/multimodal/selective-multimodal-evidence-v1.json")
    multimodal_artifact_set_path: Path = Path(
        "data/corpora/apple-stock-performance-multimodal-v1.json"
    )
    multimodal_eval_dataset_path: Path = Path(
        "data/eval/gold/multimodal-evidence-foundation-v1.json"
    )
    multimodal_eval_report_path: Path = Path(
        "data/eval/runs/multimodal-evidence-foundation-v1.json"
    )
    single_agent_config_path: Path = Path("configs/agent/single-agent-tools-v1.json")
    research_controls_config_path: Path = Path("configs/agent/research-controls-sql-market-v1.json")
    structured_answer_config_path: Path = Path(
        "configs/answer/structured-answer-validation-v1.json"
    )
    structured_answer_v2_config_path: Path = Path(
        "configs/answer/structured-answer-validation-v2.json"
    )
    database_url: str = "postgresql+psycopg://alphalens:change-me@127.0.0.1:5432/alphalens"
    agent_job_max_attempts: int = 3
    local_admin_password: SecretStr = SecretStr("")
    session_signing_key: SecretStr = SecretStr("")
    session_ttl_seconds: int = 3600
    request_body_max_bytes: int = 131072
    rate_limit_window_seconds: int = 60
    guest_read_rate_limit: int = 120
    admin_read_rate_limit: int = 600
    guest_mutation_rate_limit: int = 20
    admin_mutation_rate_limit: int = 120
    guest_task_rate_limit: int = 6
    admin_task_rate_limit: int = 30
    market_data_snapshot_path: Path = Path("data/market/filing-event-market-snapshot-v1.json")
    market_sql_seed_path: Path = Path("data/market/market-daily-sql-foundation-v1.json")
    market_database_url: str = (
        "postgresql+psycopg://alphalens_market_reader:change-me-readonly@127.0.0.1:5432/alphalens"
    )
    market_reader_password: str = "change-me-readonly"
    reranker_selection_config_path: Path = Path("configs/eval/reranker-selection-onnx-int8-v1.json")
    reranker_selection_report_path: Path = Path(
        "data/eval/runs/reranker-selection-foundation-v1.json"
    )
    elasticsearch_url: str = "http://127.0.0.1:9200"
    object_store_backend: Literal["local", "minio"] = "local"
    local_object_store_root: Path = Path("data/raw")
    model_runtime_root: Path = Path("data/raw/model-runtime")
    minio_endpoint: str = "127.0.0.1:9000"
    minio_access_key: str = "alphalens"
    minio_secret_key: str = "change-me-now"
    minio_document_bucket: str = "alphalens-documents"
    minio_secure: bool = False


@lru_cache
def get_settings() -> Settings:
    """Return a process-local immutable settings instance."""

    return Settings()
