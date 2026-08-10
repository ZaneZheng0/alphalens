"""Worker settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    """Runtime settings loaded from ALPHALENS_* environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="ALPHALENS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    worker_id: str = "worker-main"
    worker_poll_interval_seconds: float = 0.25
    worker_lease_seconds: int = 30
    worker_heartbeat_seconds: float = 5.0
    worker_retry_delay_seconds: int = 2
    database_url: str = (
        "postgresql+psycopg://alphalens:change-me@127.0.0.1:5432/alphalens"
    )
    manifest_directory: Path = Path("data/manifests")
    object_store_backend: Literal["local", "minio"] = "local"
    local_object_store_root: Path = Path("data/raw")
    document_staging_directory: Path = Path("data/raw/.staging")
    document_parse_staging_directory: Path = Path("data/raw/.parse-staging")
    parser_config_path: Path = Path("configs/parser/pymupdf-v1.json")
    chunk_config_path: Path = Path("configs/chunking/parent-child-v1.json")
    temporal_corpus_directory: Path = Path("data/corpora")
    temporal_chunk_config_path: Path = Path(
        "configs/chunking/parent-child-filings-v2.json"
    )
    temporal_batch_report_path: Path = Path(
        "data/corpora/reports/temporal-repurchase-foundation-v1.batch.json"
    )
    embedding_selection_config_directory: Path = Path("configs/eval")
    embedding_selection_config_file_name: str = (
        "embedding-model-selection-onnx-int8-v1.json"
    )
    embedding_selection_runtime_root: Path = Path(
        "data/raw/model-runtime"
    )
    embedding_selection_vector_cache_root: Path = Path(
        "data/raw/model-vectors"
    )
    embedding_selection_dataset_path: Path = Path(
        "data/eval/gold/temporal-repurchase-heldout-foundation-v1.json"
    )
    embedding_selection_corpus_file_name: str = (
        "temporal-repurchase-foundation-v1.json"
    )
    embedding_selection_lexical_config_path: Path = Path(
        "configs/eval/lexical-bm25-smoke-v1.json"
    )
    embedding_selection_lexical_report_path: Path = Path(
        "data/eval/runs/temporal-repurchase-lexical-reference-v1.json"
    )
    embedding_selection_report_path: Path = Path(
        "data/eval/runs/embedding-model-selection-foundation-v1.json"
    )
    embedding_selection_repository_root: Path = Path(".")
    foundation_embedding_config_path: Path = Path(
        "configs/embedding/qwen3-embedding-0.6b-foundation-v1.json"
    )
    foundation_embedding_manifest_path: Path = Path(
        "data/corpora/reports/qwen-embedding-corpus-foundation-v1.json"
    )
    foundation_index_config_path: Path = Path(
        "configs/indexing/elasticsearch-filings-foundation-v1.json"
    )
    foundation_index_report_path: Path = Path(
        "data/corpora/reports/qwen-corpus-index-foundation-v1.json"
    )
    hybrid_retrieval_config_path: Path = Path(
        "configs/retrieval/hybrid-retrieval-foundation-v1.json"
    )
    hybrid_retrieval_report_path: Path = Path(
        "data/eval/runs/hybrid-retrieval-foundation-v1.json"
    )
    reranker_selection_config_path: Path = Path(
        "configs/eval/reranker-selection-onnx-int8-v1.json"
    )
    reranker_selection_report_path: Path = Path(
        "data/eval/runs/reranker-selection-foundation-v1.json"
    )
    reranker_selection_runtime_root: Path = Path(
        "data/raw/model-runtime"
    )
    embedding_candidate_registry_path: Path = Path(
        "configs/embedding/candidates-v1.json"
    )
    embedding_config_path: Path = Path(
        "configs/embedding/deterministic-fixture-v1.json"
    )
    index_config_path: Path = Path("configs/indexing/elasticsearch-v1.json")
    elasticsearch_url: str = "http://127.0.0.1:9200"
    document_source_allowed_hosts: str = (
        "s2.q4cdn.com,d18rn0p25nwr6d.cloudfront.net,"
        "investors.transunion.com"
    )
    document_source_max_bytes: int = 64 * 1024 * 1024
    document_source_timeout_seconds: float = 45.0
    document_source_max_attempts: int = 2
    minio_endpoint: str = "127.0.0.1:9000"
    minio_access_key: str = "alphalens"
    minio_secret_key: str = "change-me-now"
    minio_document_bucket: str = "alphalens-documents"
    minio_secure: bool = False

    @property
    def source_allowed_host_set(self) -> frozenset[str]:
        return frozenset(
            host.strip().lower()
            for host in self.document_source_allowed_hosts.split(",")
            if host.strip()
        )


@lru_cache
def get_worker_settings() -> WorkerSettings:
    return WorkerSettings()
