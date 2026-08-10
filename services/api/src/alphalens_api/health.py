"""Bounded runtime dependency probes for the API readiness endpoint."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from elasticsearch import Elasticsearch
from minio import Minio
from sqlalchemy import Engine, text

from alphalens_api.database import create_database_engine
from alphalens_api.settings import Settings


class RuntimeReadinessProbe:
    """Check only the dependencies required to serve the local API."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._database_engine: Engine = create_database_engine(settings.database_url)
        self._search = Elasticsearch(
            settings.elasticsearch_url,
            request_timeout=1.0,
            retry_on_timeout=False,
            max_retries=0,
        )
        self._object_store = (
            Minio(
                settings.minio_endpoint,
                access_key=settings.minio_access_key,
                secret_key=settings.minio_secret_key,
                secure=settings.minio_secure,
            )
            if settings.object_store_backend == "minio"
            else None
        )

    def __call__(self) -> bool:
        try:
            with self._database_engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            if not self._search.ping():
                return False
            if self._object_store is not None:
                return self._object_store.bucket_exists(
                    self._settings.minio_document_bucket
                )
            return _local_store_ready(self._settings.local_object_store_root)
        except Exception:
            # Readiness fails closed without exposing connection details.
            return False


def build_runtime_readiness_probe(settings: Settings) -> Callable[[], bool]:
    return RuntimeReadinessProbe(settings)


def _local_store_ready(root: Path) -> bool:
    return root.exists() and root.is_dir()
