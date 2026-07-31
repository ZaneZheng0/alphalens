"""CLI entry point for explicit, manifest-owned source acquisition."""

import argparse
import json
import sys
from collections.abc import Sequence

from alphalens_core.documents import (
    DocumentManifestCatalog,
    DocumentObjectStore,
    LocalDocumentObjectStore,
    ManifestCatalogError,
    ManifestNotFoundError,
    MinioDocumentObjectStore,
)
from alphalens_core.documents.storage import DocumentObjectStoreError

from alphalens_worker.ingestion.service import DocumentIngestionService
from alphalens_worker.ingestion.source import (
    ControlledDocumentDownloader,
    SourceAcquisitionError,
    SourcePolicy,
)
from alphalens_worker.settings import WorkerSettings, get_worker_settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Acquire one allowlisted public PDF from a versioned manifest."
    )
    parser.add_argument(
        "--manifest",
        required=True,
        help="Safe filename inside ALPHALENS_MANIFEST_DIRECTORY.",
    )
    return parser


def build_object_store(settings: WorkerSettings) -> DocumentObjectStore:
    if settings.object_store_backend == "local":
        return LocalDocumentObjectStore(settings.local_object_store_root)
    return MinioDocumentObjectStore(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_document_bucket,
        secure=settings.minio_secure,
    )


def run_cli(
    arguments: Sequence[str] | None = None,
    *,
    settings: WorkerSettings | None = None,
) -> int:
    parser = build_parser()
    parsed = parser.parse_args(arguments)
    resolved_settings = settings or get_worker_settings()
    service = DocumentIngestionService(
        catalog=DocumentManifestCatalog(resolved_settings.manifest_directory),
        object_store=build_object_store(resolved_settings),
        downloader=ControlledDocumentDownloader(
            SourcePolicy(
                allowed_hosts=resolved_settings.source_allowed_host_set,
                max_bytes=resolved_settings.document_source_max_bytes,
                timeout_seconds=resolved_settings.document_source_timeout_seconds,
                max_attempts=resolved_settings.document_source_max_attempts,
            )
        ),
        staging_directory=resolved_settings.document_staging_directory,
    )

    try:
        result = service.acquire(parsed.manifest)
    except (
        DocumentObjectStoreError,
        ManifestCatalogError,
        ManifestNotFoundError,
        SourceAcquisitionError,
    ) as error:
        payload = {
            "status": "FAILED",
            "error": type(error).__name__,
            "message": str(error),
        }
        if isinstance(error, SourceAcquisitionError):
            payload["code"] = error.code
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
        return 1

    print(result.model_dump_json(indent=2))
    return 0


def main() -> None:
    raise SystemExit(run_cli())
