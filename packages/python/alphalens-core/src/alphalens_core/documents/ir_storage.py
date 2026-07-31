"""Immutable local and MinIO stores for canonical DocumentIR artifacts."""

import hashlib
import io
import json
import os
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import IO, Protocol, cast
from uuid import uuid4

from minio import Minio
from minio.error import S3Error
from pydantic import BaseModel, ConfigDict, Field, model_validator

from alphalens_core.documents.ir import (
    document_ir_sha256,
    parse_document_ir_bytes,
)
from alphalens_core.documents.models import DOCUMENT_ID_PATTERN, SHA256_PATTERN

DOCUMENT_IR_CONTENT_TYPE = "application/json"
DOCUMENT_IR_STREAM_CHUNK_SIZE = 1024 * 1024


def build_document_ir_object_key(
    document_id: str,
    source_sha256: str,
    parser_fingerprint: str,
) -> str:
    """Build the only supported object key for canonical DocumentIR."""

    return (
        f"documents/{document_id}/derived/document-ir/"
        f"{source_sha256}/{parser_fingerprint}.json"
    )


class DocumentIRStoreError(RuntimeError):
    """Base class for derived-artifact storage failures."""


class DocumentIRStoreIntegrityError(DocumentIRStoreError):
    """Raised when derived bytes or metadata violate immutable identity."""


class DocumentIRNotFoundError(DocumentIRStoreError):
    """Raised when a resolved derived artifact disappears."""


class StoredDocumentIR(BaseModel):
    """Trusted metadata attached to one canonical DocumentIR object."""

    model_config = ConfigDict(frozen=True)

    object_key: str
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    source_sha256: str = Field(pattern=SHA256_PATTERN)
    parser_fingerprint: str = Field(pattern=SHA256_PATTERN)
    document_ir_sha256: str = Field(pattern=SHA256_PATTERN)
    size_bytes: int = Field(ge=1)
    content_type: str
    stored_at: datetime
    etag: str | None = None

    @model_validator(mode="after")
    def validate_object_identity(self) -> "StoredDocumentIR":
        expected_key = build_document_ir_object_key(
            self.document_id,
            self.source_sha256,
            self.parser_fingerprint,
        )
        if self.object_key != expected_key:
            raise ValueError("object_key does not match DocumentIR identity")
        if self.content_type != DOCUMENT_IR_CONTENT_TYPE:
            raise ValueError("DocumentIR content_type must be application/json")
        if self.stored_at.tzinfo is None or self.stored_at.utcoffset() is None:
            raise ValueError("stored_at must include a timezone")
        return self


class DocumentIRWriteResult(BaseModel):
    """Result of one idempotent immutable DocumentIR write."""

    model_config = ConfigDict(frozen=True)

    stored_document_ir: StoredDocumentIR
    created: bool


class DocumentIRStore(Protocol):
    """Storage behavior shared by the parser Worker and parse metadata API."""

    def ensure_ready(self) -> None:
        """Create or verify storage resources required for writes."""

    def stat(self, object_key: str) -> StoredDocumentIR | None:
        """Return trusted metadata, or `None` when the artifact is absent."""

    def put_bytes(
        self,
        *,
        object_key: str,
        payload: bytes,
        document_id: str,
        source_sha256: str,
        parser_fingerprint: str,
    ) -> DocumentIRWriteResult:
        """Write one canonical immutable artifact or return the matching object."""

        ...

    def read_bytes(self, object_key: str) -> bytes:
        """Read and integrity-check one complete canonical DocumentIR artifact."""

        ...


def _validate_payload_identity(
    *,
    object_key: str,
    payload: bytes,
    document_id: str,
    source_sha256: str,
    parser_fingerprint: str,
) -> str:
    expected_key = build_document_ir_object_key(
        document_id,
        source_sha256,
        parser_fingerprint,
    )
    if object_key != expected_key:
        raise DocumentIRStoreIntegrityError(
            "DocumentIR object key does not match server-owned identity."
        )
    document_ir = parse_document_ir_bytes(payload)
    if (
        document_ir.document_id != document_id
        or document_ir.source_hash != source_sha256
        or document_ir.parser_fingerprint != parser_fingerprint
    ):
        raise DocumentIRStoreIntegrityError(
            "DocumentIR payload conflicts with its derived object identity."
        )
    return document_ir_sha256(payload)


def _validate_existing(
    stored: StoredDocumentIR,
    *,
    object_key: str,
    document_id: str,
    source_sha256: str,
    parser_fingerprint: str,
    payload_sha256: str | None = None,
    size_bytes: int | None = None,
) -> None:
    expected = {
        "object_key": object_key,
        "document_id": document_id,
        "source_sha256": source_sha256,
        "parser_fingerprint": parser_fingerprint,
    }
    actual = {
        "object_key": stored.object_key,
        "document_id": stored.document_id,
        "source_sha256": stored.source_sha256,
        "parser_fingerprint": stored.parser_fingerprint,
    }
    if actual != expected:
        raise DocumentIRStoreIntegrityError(
            "Existing DocumentIR metadata conflicts with requested identity."
        )
    if payload_sha256 is not None and stored.document_ir_sha256 != payload_sha256:
        raise DocumentIRStoreIntegrityError(
            "Existing DocumentIR bytes conflict at an immutable object key."
        )
    if size_bytes is not None and stored.size_bytes != size_bytes:
        raise DocumentIRStoreIntegrityError(
            "Existing DocumentIR size conflicts at an immutable object key."
        )


class LocalDocumentIRStore:
    """Filesystem adapter with canonical verification and atomic writes."""

    def __init__(self, root: Path) -> None:
        self._root = root.expanduser().resolve()

    @property
    def root(self) -> Path:
        return self._root

    def ensure_ready(self) -> None:
        self._root.mkdir(parents=True, exist_ok=True)

    def stat(self, object_key: str) -> StoredDocumentIR | None:
        target = self._resolve_object_path(object_key)
        if not target.exists():
            return None
        if not target.is_file():
            raise DocumentIRStoreIntegrityError(
                "DocumentIR object path is not a regular file."
            )

        metadata_path = self._metadata_path(target)
        if not metadata_path.is_file():
            raise DocumentIRStoreIntegrityError(
                "DocumentIR object is missing its immutable metadata sidecar."
            )
        try:
            stored = StoredDocumentIR.model_validate_json(
                metadata_path.read_text(encoding="utf-8")
            )
        except (OSError, ValueError) as error:
            raise DocumentIRStoreIntegrityError(
                "DocumentIR metadata is unreadable or invalid."
            ) from error

        try:
            payload = target.read_bytes()
        except OSError as error:
            raise DocumentIRStoreError(
                f"DocumentIR object {object_key!r} cannot be read."
            ) from error
        actual_sha256 = hashlib.sha256(payload).hexdigest()
        if (
            stored.object_key != object_key
            or stored.document_ir_sha256 != actual_sha256
            or stored.size_bytes != len(payload)
            or stored.content_type != DOCUMENT_IR_CONTENT_TYPE
        ):
            raise DocumentIRStoreIntegrityError(
                "DocumentIR bytes do not match immutable metadata."
            )
        return stored

    def put_bytes(
        self,
        *,
        object_key: str,
        payload: bytes,
        document_id: str,
        source_sha256: str,
        parser_fingerprint: str,
    ) -> DocumentIRWriteResult:
        payload_sha256 = _validate_payload_identity(
            object_key=object_key,
            payload=payload,
            document_id=document_id,
            source_sha256=source_sha256,
            parser_fingerprint=parser_fingerprint,
        )
        self.ensure_ready()

        existing = self.stat(object_key)
        if existing is not None:
            _validate_existing(
                existing,
                object_key=object_key,
                document_id=document_id,
                source_sha256=source_sha256,
                parser_fingerprint=parser_fingerprint,
                payload_sha256=payload_sha256,
                size_bytes=len(payload),
            )
            return DocumentIRWriteResult(
                stored_document_ir=existing,
                created=False,
            )

        target = self._resolve_object_path(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary_target = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
        created = False
        try:
            with temporary_target.open("xb") as output:
                output.write(payload)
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
                raise DocumentIRStoreIntegrityError(
                    "DocumentIR write raced but no immutable object is available."
                )
            _validate_existing(
                raced_existing,
                object_key=object_key,
                document_id=document_id,
                source_sha256=source_sha256,
                parser_fingerprint=parser_fingerprint,
                payload_sha256=payload_sha256,
                size_bytes=len(payload),
            )
            return DocumentIRWriteResult(
                stored_document_ir=raced_existing,
                created=False,
            )

        stored = StoredDocumentIR(
            object_key=object_key,
            document_id=document_id,
            source_sha256=source_sha256,
            parser_fingerprint=parser_fingerprint,
            document_ir_sha256=payload_sha256,
            size_bytes=len(payload),
            content_type=DOCUMENT_IR_CONTENT_TYPE,
            stored_at=datetime.now(UTC),
        )
        self._write_metadata_once(target, stored)
        verified = self.stat(object_key)
        if verified is None:
            raise DocumentIRStoreIntegrityError(
                "DocumentIR disappeared after a successful write."
            )
        return DocumentIRWriteResult(stored_document_ir=verified, created=True)

    def read_bytes(self, object_key: str) -> bytes:
        stored = self.stat(object_key)
        if stored is None:
            raise DocumentIRNotFoundError(
                f"DocumentIR object {object_key!r} does not exist."
            )
        target = self._resolve_object_path(object_key)
        payload = target.read_bytes()
        if hashlib.sha256(payload).hexdigest() != stored.document_ir_sha256:
            raise DocumentIRStoreIntegrityError(
                "DocumentIR changed after metadata validation."
            )
        return payload

    def _resolve_object_path(self, object_key: str) -> Path:
        pure_key = PurePosixPath(object_key)
        if (
            pure_key.is_absolute()
            or not pure_key.parts
            or any(part in {"", ".", ".."} for part in pure_key.parts)
            or "\\" in object_key
        ):
            raise DocumentIRStoreIntegrityError("Unsafe DocumentIR object key.")

        candidate = (self._root / Path(*pure_key.parts)).resolve()
        try:
            candidate.relative_to(self._root)
        except ValueError as error:
            raise DocumentIRStoreIntegrityError(
                "DocumentIR object key escapes the configured root."
            ) from error
        return candidate

    @staticmethod
    def _metadata_path(target: Path) -> Path:
        return target.with_name(f"{target.name}.metadata.json")

    def _write_metadata_once(
        self,
        target: Path,
        stored: StoredDocumentIR,
    ) -> None:
        metadata_path = self._metadata_path(target)
        temporary_metadata = metadata_path.with_name(
            f".{metadata_path.name}.{uuid4().hex}.tmp"
        )
        payload = (
            json.dumps(
                stored.model_dump(mode="json"),
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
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
                    raise DocumentIRStoreIntegrityError(
                        "Metadata write raced without a readable DocumentIR."
                    ) from None
                _validate_existing(
                    existing,
                    object_key=stored.object_key,
                    document_id=stored.document_id,
                    source_sha256=stored.source_sha256,
                    parser_fingerprint=stored.parser_fingerprint,
                    payload_sha256=stored.document_ir_sha256,
                    size_bytes=stored.size_bytes,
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


class _MinioIRClient(Protocol):
    def bucket_exists(self, bucket_name: str) -> bool: ...

    def make_bucket(self, bucket_name: str) -> None: ...

    def stat_object(self, bucket_name: str, object_name: str) -> _MinioStat: ...

    def put_object(
        self,
        bucket_name: str,
        object_name: str,
        data: IO[bytes],
        length: int,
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


class MinioDocumentIRStore:
    """MinIO adapter using derived identity and verified custom metadata."""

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
            _MinioIRClient,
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

    def stat(self, object_key: str) -> StoredDocumentIR | None:
        try:
            result = self._client.stat_object(self._bucket_name, object_key)
        except S3Error as error:
            if error.code in {"NoSuchBucket", "NoSuchKey", "NoSuchObject", "NotFound"}:
                return None
            raise DocumentIRStoreError(
                f"MinIO could not inspect DocumentIR {object_key!r}."
            ) from error

        metadata = {key.lower(): value for key, value in result.metadata.items()}
        document_id = _metadata_value(metadata, "document-id")
        source_sha256 = _metadata_value(metadata, "source-sha256")
        parser_fingerprint = _metadata_value(metadata, "parser-fingerprint")
        ir_sha256 = _metadata_value(metadata, "document-ir-sha256")
        stored_at_raw = _metadata_value(metadata, "stored-at")
        if None in {
            document_id,
            source_sha256,
            parser_fingerprint,
            ir_sha256,
            stored_at_raw,
        }:
            raise DocumentIRStoreIntegrityError(
                "MinIO DocumentIR is missing immutable AlphaLens metadata."
            )
        if result.content_type != DOCUMENT_IR_CONTENT_TYPE:
            raise DocumentIRStoreIntegrityError(
                "MinIO DocumentIR has an invalid content type."
            )

        try:
            stored = StoredDocumentIR(
                object_key=object_key,
                document_id=cast(str, document_id),
                source_sha256=cast(str, source_sha256),
                parser_fingerprint=cast(str, parser_fingerprint),
                document_ir_sha256=cast(str, ir_sha256),
                size_bytes=result.size,
                content_type=DOCUMENT_IR_CONTENT_TYPE,
                stored_at=datetime.fromisoformat(cast(str, stored_at_raw)),
                etag=result.etag,
            )
        except ValueError as error:
            raise DocumentIRStoreIntegrityError(
                "MinIO DocumentIR metadata is invalid."
            ) from error
        return stored

    def put_bytes(
        self,
        *,
        object_key: str,
        payload: bytes,
        document_id: str,
        source_sha256: str,
        parser_fingerprint: str,
    ) -> DocumentIRWriteResult:
        payload_sha256 = _validate_payload_identity(
            object_key=object_key,
            payload=payload,
            document_id=document_id,
            source_sha256=source_sha256,
            parser_fingerprint=parser_fingerprint,
        )
        self.ensure_ready()

        existing = self.stat(object_key)
        if existing is not None:
            _validate_existing(
                existing,
                object_key=object_key,
                document_id=document_id,
                source_sha256=source_sha256,
                parser_fingerprint=parser_fingerprint,
                payload_sha256=payload_sha256,
                size_bytes=len(payload),
            )
            return DocumentIRWriteResult(
                stored_document_ir=existing,
                created=False,
            )

        stored_at = datetime.now(UTC)
        try:
            self._client.put_object(
                self._bucket_name,
                object_key,
                io.BytesIO(payload),
                len(payload),
                content_type=DOCUMENT_IR_CONTENT_TYPE,
                metadata={
                    "document-id": document_id,
                    "source-sha256": source_sha256,
                    "parser-fingerprint": parser_fingerprint,
                    "document-ir-sha256": payload_sha256,
                    "stored-at": stored_at.isoformat(),
                },
            )
        except S3Error as error:
            raise DocumentIRStoreError(
                f"MinIO could not store DocumentIR {object_key!r}."
            ) from error

        stored = self.stat(object_key)
        if stored is None:
            raise DocumentIRStoreIntegrityError(
                "MinIO DocumentIR is unavailable immediately after upload."
            )
        _validate_existing(
            stored,
            object_key=object_key,
            document_id=document_id,
            source_sha256=source_sha256,
            parser_fingerprint=parser_fingerprint,
            payload_sha256=payload_sha256,
            size_bytes=len(payload),
        )
        return DocumentIRWriteResult(stored_document_ir=stored, created=True)

    def read_bytes(self, object_key: str) -> bytes:
        stored = self.stat(object_key)
        if stored is None:
            raise DocumentIRNotFoundError(
                f"DocumentIR object {object_key!r} does not exist."
            )
        try:
            response = self._client.get_object(
                self._bucket_name,
                object_key,
                offset=0,
                length=0,
            )
        except S3Error as error:
            if error.code in {"NoSuchBucket", "NoSuchKey", "NoSuchObject", "NotFound"}:
                raise DocumentIRNotFoundError(
                    f"DocumentIR object {object_key!r} does not exist."
                ) from error
            raise DocumentIRStoreError(
                f"MinIO could not read DocumentIR {object_key!r}."
            ) from error

        try:
            payload = b"".join(response.stream(DOCUMENT_IR_STREAM_CHUNK_SIZE))
        finally:
            response.close()
            response.release_conn()
        if (
            len(payload) != stored.size_bytes
            or hashlib.sha256(payload).hexdigest() != stored.document_ir_sha256
        ):
            raise DocumentIRStoreIntegrityError(
                "MinIO DocumentIR bytes do not match immutable metadata."
            )
        return payload


def _metadata_value(metadata: Mapping[str, str], name: str) -> str | None:
    return metadata.get(name) or metadata.get(f"x-amz-meta-{name}")
