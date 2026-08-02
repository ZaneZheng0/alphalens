"""Worker storage adapter construction from one trusted settings object."""

from alphalens_core.chunks import (
    ChunkSetStore,
    LocalChunkSetStore,
    MinioChunkSetStore,
)
from alphalens_core.documents import (
    DocumentIRStore,
    DocumentObjectStore,
    LocalDocumentIRStore,
    LocalDocumentObjectStore,
    MinioDocumentIRStore,
    MinioDocumentObjectStore,
)
from alphalens_core.embeddings import (
    EmbeddingSetStore,
    LocalEmbeddingSetStore,
    MinioEmbeddingSetStore,
)

from alphalens_worker.settings import WorkerSettings


def build_document_object_store(settings: WorkerSettings) -> DocumentObjectStore:
    """Build the immutable source-PDF store."""

    if settings.object_store_backend == "local":
        return LocalDocumentObjectStore(settings.local_object_store_root)
    return MinioDocumentObjectStore(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_document_bucket,
        secure=settings.minio_secure,
    )


def build_document_ir_store(settings: WorkerSettings) -> DocumentIRStore:
    """Build the canonical derived-DocumentIR store."""

    if settings.object_store_backend == "local":
        return LocalDocumentIRStore(settings.local_object_store_root)
    return MinioDocumentIRStore(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_document_bucket,
        secure=settings.minio_secure,
    )


def build_chunk_set_store(settings: WorkerSettings) -> ChunkSetStore:
    """Build the canonical derived-ChunkSet store."""

    if settings.object_store_backend == "local":
        return LocalChunkSetStore(settings.local_object_store_root)
    return MinioChunkSetStore(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_document_bucket,
        secure=settings.minio_secure,
    )


def build_embedding_set_store(settings: WorkerSettings) -> EmbeddingSetStore:
    """Build the canonical derived-EmbeddingSet store."""

    if settings.object_store_backend == "local":
        return LocalEmbeddingSetStore(settings.local_object_store_root)
    return MinioEmbeddingSetStore(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_document_bucket,
        secure=settings.minio_secure,
    )
