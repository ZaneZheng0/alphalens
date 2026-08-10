"""Immutable source-document object stores."""

import hashlib
import os
import shutil
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Protocol, cast
from uuid import uuid4

from minio import Minio
from minio.error import S3Error

from alphalens_core.documents.models import (
    StoredDocumentObject,
    StoredObjectWriteResult,
    build_source_object_key,
)

DEFAULT_STREAM_CHUNK_SIZE = 1024 * 1024


class DocumentObjectStoreError(RuntimeError):
    """Base class for document object-store failures."""


class DocumentObjectIntegrityError(DocumentObjectStoreError):
    """Raised when stored bytes or metadata violate immutable identity."""


class DocumentObjectNotFoundError(DocumentObjectStoreError):
    """Raised when content disappears after it was resolved."""


class DocumentObjectStore(Protocol):
    """Storage behavior shared by ingestion and content delivery."""

    def ensure_ready(self) -> None:
        """Create or verify storage resources required for writes."""

    def stat(self, object_key: str) -> StoredDocumentObject | None:
        """Return trusted metadata, or `None` when the object is absent."""

    def put_file(
        self,
        *,
        object_key: str,
        source_path: Path,
        document_id: str,
        sha256: str,
        size_bytes: int,
        content_type: str,
    ) -> StoredObjectWriteResult:
        """Write one immutable object or return the matching existing object."""

        ...

    def iter_bytes(
        self,
        object_key: str,
        *,
        offset: int = 0,
        length: int | None = None,
        chunk_size: int = DEFAULT_STREAM_CHUNK_SIZE,
    ) -> Iterator[bytes]:
        """Stream all or a bounded range of an object."""

        ...


def sha256_file(path: Path) -> tuple[str, int]:
    """Return the byte-level SHA-256 and size of one local file."""

    digest = hashlib.sha256()
    size_bytes = 0
    with path.open("rb") as source:
        while chunk := source.read(DEFAULT_STREAM_CHUNK_SIZE):
            digest.update(chunk)
            size_bytes += len(chunk)
    return digest.hexdigest(), size_bytes


def _validate_write_identity(
    *,
    object_key: str,
    source_path: Path,
    document_id: str,
    sha256: str,
    size_bytes: int,
    content_type: str,
) -> None:
    expected_key = build_source_object_key(document_id, sha256)
    if object_key != expected_key:
        raise DocumentObjectIntegrityError(
            "Object key does not match the server-owned document identity."
        )
    if content_type != "application/pdf":
        raise DocumentObjectIntegrityError("Only validated PDF objects are supported.")
    if not source_path.is_file():
        raise DocumentObjectIntegrityError("Source file does not exist.")

    actual_sha256, actual_size = sha256_file(source_path)
    if actual_sha256 != sha256 or actual_size != size_bytes:
        raise DocumentObjectIntegrityError(
            "Source bytes do not match the declared SHA-256 and size."
        )


def _validate_existing(
    stored: StoredDocumentObject,
    *,
    object_key: str,
    document_id: str,
    sha256: str,
    size_bytes: int,
    content_type: str,
) -> None:
    if stored.model_dump(exclude={"stored_at", "etag"}) != {
        "object_key": object_key,
        "document_id": document_id,
        "sha256": sha256,
        "size_bytes": size_bytes,
        "content_type": content_type,
    }:
        raise DocumentObjectIntegrityError(
            "An existing immutable object conflicts with the requested identity."
        )


def _validate_stream_range(offset: int, length: int | None, chunk_size: int) -> None:
    if offset < 0:
        raise ValueError("offset must be non-negative")
    if length is not None and length < 0:
        raise ValueError("length must be non-negative")
    if chunk_size < 1:
        raise ValueError("chunk_size must be positive")


class LocalDocumentObjectStore:
    """Filesystem adapter with content verification and atomic, immutable writes."""

    def __init__(self, root: Path) -> None:
        self._root = root.expanduser().resolve()

    @property
    def root(self) -> Path:
        return self._root

    def ensure_ready(self) -> None:
        self._root.mkdir(parents=True, exist_ok=True)

    def stat(self, object_key: str) -> StoredDocumentObject | None:
        target = self._resolve_object_path(object_key)
        if not target.exists():
            return None
        if not target.is_file():
            raise DocumentObjectIntegrityError("Object path is not a regular file.")

        metadata_path = self._metadata_path(target)
        if not metadata_path.is_file():
            raise DocumentObjectIntegrityError(
                "Stored object is missing its immutable metadata sidecar."
            )

        try:
            stored = StoredDocumentObject.model_validate_json(
                metadata_path.read_text(encoding="utf-8")
            )
        except (OSError, ValueError) as error:
            raise DocumentObjectIntegrityError(
                "Stored object metadata is unreadable or invalid."
            ) from error

        actual_sha256, actual_size = sha256_file(target)
        if (
            stored.object_key != object_key
            or stored.sha256 != actual_sha256
            or stored.size_bytes != actual_size
            or stored.content_type != "application/pdf"
        ):
            raise DocumentObjectIntegrityError(
                "Stored object bytes do not match immutable metadata."
            )
        return stored

    def put_file(
        self,
        *,
        object_key: str,
        source_path: Path,
        document_id: str,
        sha256: str,
        size_bytes: int,
        content_type: str,
    ) -> StoredObjectWriteResult:
        _validate_write_identity(
            object_key=object_key,
            source_path=source_path,
            document_id=document_id,
            sha256=sha256,
            size_bytes=size_bytes,
            content_type=content_type,
        )
        self.ensure_ready()

        existing = self.stat(object_key)
        if existing is not None:
            _validate_existing(
                existing,
                object_key=object_key,
                document_id=document_id,
                sha256=sha256,
                size_bytes=size_bytes,
                content_type=content_type,
            )
            return StoredObjectWriteResult(stored_object=existing, created=False)

        target = self._resolve_object_path(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary_target = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
        created = False

        try:
            with source_path.open("rb") as source, temporary_target.open("xb") as output:
                shutil.copyfileobj(source, output, length=DEFAULT_STREAM_CHUNK_SIZE)
                output.flush()
                os.fsync(output.fileno())

            try:
                os.link(temporary_target, target)
                created = True
            except FileExistsError:
                created = False
        finally:
            temporary_target.unlink(missing_ok=True)

        if not created:
            raced_existing = self.stat(object_key)
            if raced_existing is None:
                raise DocumentObjectIntegrityError(
                    "Object write raced but no immutable object is available."
                )
            _validate_existing(
                raced_existing,
                object_key=object_key,
                document_id=document_id,
                sha256=sha256,
                size_bytes=size_bytes,
                content_type=content_type,
            )
            return StoredObjectWriteResult(
                stored_object=raced_existing,
                created=False,
            )

        stored = StoredDocumentObject(
            object_key=object_key,
            document_id=document_id,
            sha256=sha256,
            size_bytes=size_bytes,
            content_type="application/pdf",
            stored_at=datetime.now(UTC),
        )
        self._write_metadata_once(target, stored)
        verified = self.stat(object_key)
        if verified is None:
            raise DocumentObjectIntegrityError(
                "Immutable object disappeared after a successful write."
            )
        return StoredObjectWriteResult(stored_object=verified, created=True)

    def iter_bytes(
        self,
        object_key: str,
        *,
        offset: int = 0,
        length: int | None = None,
        chunk_size: int = DEFAULT_STREAM_CHUNK_SIZE,
    ) -> Iterator[bytes]:
        _validate_stream_range(offset, length, chunk_size)
        target = self._resolve_object_path(object_key)
        if not target.is_file():
            raise DocumentObjectNotFoundError(f"Object {object_key!r} does not exist.")

        with target.open("rb") as source:
            source.seek(offset)
            remaining = length
            while remaining is None or remaining > 0:
                read_size = chunk_size if remaining is None else min(chunk_size, remaining)
                chunk = source.read(read_size)
                if not chunk:
                    break
                yield chunk
                if remaining is not None:
                    remaining -= len(chunk)

    def _resolve_object_path(self, object_key: str) -> Path:
        pure_key = PurePosixPath(object_key)
        if (
            pure_key.is_absolute()
            or not pure_key.parts
            or any(part in {"", ".", ".."} for part in pure_key.parts)
            or "\\" in object_key
        ):
            raise DocumentObjectIntegrityError("Unsafe document object key.")

        candidate = (self._root / Path(*pure_key.parts)).resolve()
        try:
            candidate.relative_to(self._root)
        except ValueError as error:
            raise DocumentObjectIntegrityError(
                "Document object key escapes the configured root."
            ) from error
        return candidate

    @staticmethod
    def _metadata_path(target: Path) -> Path:
        return target.with_name(f"{target.name}.metadata.json")

    def _write_metadata_once(
        self,
        target: Path,
        stored: StoredDocumentObject,
    ) -> None:
        metadata_path = self._metadata_path(target)
        temporary_metadata = metadata_path.with_name(
            f".{metadata_path.name}.{uuid4().hex}.tmp"
        )
        payload = stored.model_dump_json(indent=2) + "\n"

        try:
            with temporary_metadata.open("x", encoding="utf-8", newline="\n") as output:
                output.write(payload)
                output.flush()
                os.fsync(output.fileno())
            try:
                os.link(temporary_metadata, metadata_path)
            except FileExistsError:
                existing = self.stat(stored.object_key)
                if existing is None:
                    raise DocumentObjectIntegrityError(
                        "Metadata write raced without a readable object."
                    ) from None
                _validate_existing(
                    existing,
                    object_key=stored.object_key,
                    document_id=stored.document_id,
                    sha256=stored.sha256,
                    size_bytes=stored.size_bytes,
                    content_type=stored.content_type,
                )
        finally:
            temporary_metadata.unlink(missing_ok=True)


class _MinioStat(Protocol):
    size: int
    content_type: str | None
    etag: str
    metadata: Mapping[str, str]


class _MinioResponse(Protocol):
    def stream(self, amt: int) -> Iterator[bytes]: ...

    def close(self) -> None: ...

    def release_conn(self) -> None: ...


class _MinioClient(Protocol):
    def bucket_exists(self, bucket_name: str) -> bool: ...

    def make_bucket(self, bucket_name: str) -> None: ...

    def stat_object(self, bucket_name: str, object_name: str) -> _MinioStat: ...

    def fput_object(
        self,
        bucket_name: str,
        object_name: str,
        file_path: str,
        *,
        content_type: str,
        metadata: Mapping[str, str],
    ) -> object: ...

    def get_object(
        self,
        bucket_name: str,
        object_name: str,
        *,
        offset: int,
        length: int,
    ) -> _MinioResponse: ...


class MinioDocumentObjectStore:
    """MinIO adapter using content-addressed keys and verified custom metadata."""

    def __init__(
        self,
        *,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket_name: str,
        secure: bool,
    ) -> None:
        self._bucket_name = bucket_name
        self._client = cast(
            _MinioClient,
            Minio(
                endpoint,
                access_key=access_key,
                secret_key=secret_key,
                secure=secure,
            ),
        )

    def ensure_ready(self) -> None:
        if not self._client.bucket_exists(self._bucket_name):
            self._client.make_bucket(self._bucket_name)

    def stat(self, object_key: str) -> StoredDocumentObject | None:
        try:
            result = self._client.stat_object(self._bucket_name, object_key)
        except S3Error as error:
            if error.code in {"NoSuchBucket", "NoSuchKey", "NoSuchObject", "NotFound"}:
                return None
            raise DocumentObjectStoreError(
                f"MinIO could not inspect object {object_key!r}."
            ) from error

        metadata = {key.lower(): value for key, value in result.metadata.items()}
        document_id = _metadata_value(metadata, "document-id")
        sha256 = _metadata_value(metadata, "sha256")
        stored_at_raw = _metadata_value(metadata, "stored-at")
        if document_id is None or sha256 is None or stored_at_raw is None:
            raise DocumentObjectIntegrityError(
                "MinIO object is missing AlphaLens immutable metadata."
            )

        if result.content_type != "application/pdf":
            raise DocumentObjectIntegrityError(
                "MinIO object has an invalid content type."
            )

        try:
            stored_at = datetime.fromisoformat(stored_at_raw)
            stored = StoredDocumentObject(
                object_key=object_key,
                document_id=document_id,
                sha256=sha256,
                size_bytes=result.size,
                content_type="application/pdf",
                stored_at=stored_at,
                etag=result.etag,
            )
        except ValueError as error:
            raise DocumentObjectIntegrityError(
                "MinIO object metadata is invalid."
            ) from error
        return stored

    def put_file(
        self,
        *,
        object_key: str,
        source_path: Path,
        document_id: str,
        sha256: str,
        size_bytes: int,
        content_type: str,
    ) -> StoredObjectWriteResult:
        _validate_write_identity(
            object_key=object_key,
            source_path=source_path,
            document_id=document_id,
            sha256=sha256,
            size_bytes=size_bytes,
            content_type=content_type,
        )
        self.ensure_ready()

        existing = self.stat(object_key)
        if existing is not None:
            _validate_existing(
                existing,
                object_key=object_key,
                document_id=document_id,
                sha256=sha256,
                size_bytes=size_bytes,
                content_type=content_type,
            )
            return StoredObjectWriteResult(stored_object=existing, created=False)

        stored_at = datetime.now(UTC)
        try:
            self._client.fput_object(
                self._bucket_name,
                object_key,
                str(source_path),
                content_type=content_type,
                metadata={
                    "document-id": document_id,
                    "sha256": sha256,
                    "stored-at": stored_at.isoformat(),
                },
            )
        except S3Error as error:
            raise DocumentObjectStoreError(
                f"MinIO could not store object {object_key!r}."
            ) from error

        stored = self.stat(object_key)
        if stored is None:
            raise DocumentObjectIntegrityError(
                "MinIO object is unavailable immediately after upload."
            )
        _validate_existing(
            stored,
            object_key=object_key,
            document_id=document_id,
            sha256=sha256,
            size_bytes=size_bytes,
            content_type=content_type,
        )
        return StoredObjectWriteResult(stored_object=stored, created=True)

    def iter_bytes(
        self,
        object_key: str,
        *,
        offset: int = 0,
        length: int | None = None,
        chunk_size: int = DEFAULT_STREAM_CHUNK_SIZE,
    ) -> Iterator[bytes]:
        _validate_stream_range(offset, length, chunk_size)
        try:
            response = self._client.get_object(
                self._bucket_name,
                object_key,
                offset=offset,
                length=0 if length is None else length,
            )
        except S3Error as error:
            if error.code in {"NoSuchBucket", "NoSuchKey", "NoSuchObject", "NotFound"}:
                raise DocumentObjectNotFoundError(
                    f"Object {object_key!r} does not exist."
                ) from error
            raise DocumentObjectStoreError(
                f"MinIO could not read object {object_key!r}."
            ) from error

        try:
            yield from response.stream(chunk_size)
        finally:
            response.close()
            response.release_conn()


def _metadata_value(metadata: Mapping[str, str], name: str) -> str | None:
    return metadata.get(name) or metadata.get(f"x-amz-meta-{name}")
