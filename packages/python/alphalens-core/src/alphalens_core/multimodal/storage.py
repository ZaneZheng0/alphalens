"""Immutable local and MinIO storage for rendered visual assets."""

from __future__ import annotations

import hashlib
import io
import json
import os
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import IO, Literal, Protocol, cast
from uuid import uuid4

from minio import Minio
from minio.error import S3Error
from pydantic import BaseModel, ConfigDict, Field, model_validator

from alphalens_core.documents.ir import ARTIFACT_ID_PATTERN
from alphalens_core.documents.models import DOCUMENT_ID_PATTERN, SHA256_PATTERN

VISUAL_ASSET_CONTENT_TYPE = "image/png"
VISUAL_ASSET_STREAM_CHUNK_SIZE = 1024 * 1024


def build_visual_asset_object_key(
    *,
    document_id: str,
    source_sha256: str,
    document_ir_sha256: str,
    renderer_fingerprint: str,
    artifact_id: str,
    asset_sha256: str,
) -> str:
    """Build the only supported content-addressed PNG object key."""

    return (
        f"documents/{document_id}/derived/visual-artifacts/"
        f"{source_sha256}/{document_ir_sha256}/{renderer_fingerprint}/"
        f"{artifact_id}/{asset_sha256}.png"
    )


class VisualAssetStoreError(RuntimeError):
    """Base class for visual-asset storage failures."""


class VisualAssetStoreIntegrityError(VisualAssetStoreError):
    """Raised when bytes or metadata violate immutable identity."""


class VisualAssetNotFoundError(VisualAssetStoreError):
    """Raised when a previously resolved visual asset disappears."""


class StoredVisualAsset(BaseModel):
    """Trusted metadata attached to one immutable rendered PNG."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    object_key: str
    artifact_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    source_sha256: str = Field(pattern=SHA256_PATTERN)
    document_ir_sha256: str = Field(pattern=SHA256_PATTERN)
    renderer_fingerprint: str = Field(pattern=SHA256_PATTERN)
    asset_sha256: str = Field(pattern=SHA256_PATTERN)
    size_bytes: int = Field(ge=1)
    width_px: int = Field(ge=1)
    height_px: int = Field(ge=1)
    content_type: Literal["image/png"]
    stored_at: datetime
    etag: str | None = None

    @model_validator(mode="after")
    def validate_identity(self) -> StoredVisualAsset:
        expected = build_visual_asset_object_key(
            document_id=self.document_id,
            source_sha256=self.source_sha256,
            document_ir_sha256=self.document_ir_sha256,
            renderer_fingerprint=self.renderer_fingerprint,
            artifact_id=self.artifact_id,
            asset_sha256=self.asset_sha256,
        )
        if self.object_key != expected:
            raise ValueError("visual asset object key does not match identity")
        if self.stored_at.tzinfo is None or self.stored_at.utcoffset() is None:
            raise ValueError("visual asset stored_at requires a timezone")
        return self


class VisualAssetWriteResult(BaseModel):
    """Result of one idempotent visual-asset write."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    stored_asset: StoredVisualAsset
    created: bool


class VisualAssetStore(Protocol):
    """Shared behavior for rendering Worker and asset-content API."""

    def ensure_ready(self) -> None: ...

    def stat(self, object_key: str) -> StoredVisualAsset | None: ...

    def put_bytes(
        self,
        *,
        object_key: str,
        payload: bytes,
        artifact_id: str,
        document_id: str,
        source_sha256: str,
        document_ir_sha256: str,
        renderer_fingerprint: str,
        width_px: int,
        height_px: int,
    ) -> VisualAssetWriteResult: ...

    def iter_bytes(
        self,
        object_key: str,
        *,
        offset: int = 0,
        length: int | None = None,
        chunk_size: int = VISUAL_ASSET_STREAM_CHUNK_SIZE,
    ) -> Iterator[bytes]: ...


def _validate_write(
    *,
    object_key: str,
    payload: bytes,
    artifact_id: str,
    document_id: str,
    source_sha256: str,
    document_ir_sha256: str,
    renderer_fingerprint: str,
    width_px: int,
    height_px: int,
) -> str:
    if not payload.startswith(b"\x89PNG\r\n\x1a\n"):
        raise VisualAssetStoreIntegrityError("visual asset is not a PNG payload")
    if width_px < 1 or height_px < 1:
        raise VisualAssetStoreIntegrityError("visual asset dimensions must be positive")
    asset_sha256 = hashlib.sha256(payload).hexdigest()
    expected = build_visual_asset_object_key(
        document_id=document_id,
        source_sha256=source_sha256,
        document_ir_sha256=document_ir_sha256,
        renderer_fingerprint=renderer_fingerprint,
        artifact_id=artifact_id,
        asset_sha256=asset_sha256,
    )
    if object_key != expected:
        raise VisualAssetStoreIntegrityError(
            "visual asset object key conflicts with rendered bytes"
        )
    return asset_sha256


def _validate_existing(
    stored: StoredVisualAsset,
    *,
    object_key: str,
    artifact_id: str,
    document_id: str,
    source_sha256: str,
    document_ir_sha256: str,
    renderer_fingerprint: str,
    asset_sha256: str,
    size_bytes: int,
    width_px: int,
    height_px: int,
) -> None:
    expected = {
        "object_key": object_key,
        "artifact_id": artifact_id,
        "document_id": document_id,
        "source_sha256": source_sha256,
        "document_ir_sha256": document_ir_sha256,
        "renderer_fingerprint": renderer_fingerprint,
        "asset_sha256": asset_sha256,
        "size_bytes": size_bytes,
        "width_px": width_px,
        "height_px": height_px,
        "content_type": VISUAL_ASSET_CONTENT_TYPE,
    }
    actual = stored.model_dump(exclude={"stored_at", "etag"})
    if actual != expected:
        raise VisualAssetStoreIntegrityError(
            "existing visual asset conflicts with requested identity"
        )


class LocalVisualAssetStore:
    """Filesystem adapter with safe keys and atomic immutable writes."""

    def __init__(self, root: Path) -> None:
        self._root = root.expanduser().resolve()

    @property
    def root(self) -> Path:
        return self._root

    def ensure_ready(self) -> None:
        self._root.mkdir(parents=True, exist_ok=True)

    def stat(self, object_key: str) -> StoredVisualAsset | None:
        target = self._resolve(object_key)
        if not target.exists():
            return None
        if not target.is_file():
            raise VisualAssetStoreIntegrityError("visual asset path is not a file")
        metadata_path = self._metadata_path(target)
        if not metadata_path.is_file():
            raise VisualAssetStoreIntegrityError("visual asset metadata is missing")
        try:
            stored = StoredVisualAsset.model_validate_json(
                metadata_path.read_text(encoding="utf-8")
            )
            payload = target.read_bytes()
        except (OSError, ValueError) as error:
            raise VisualAssetStoreIntegrityError(
                "visual asset metadata or bytes are unreadable"
            ) from error
        if (
            stored.object_key != object_key
            or stored.asset_sha256 != hashlib.sha256(payload).hexdigest()
            or stored.size_bytes != len(payload)
            or stored.content_type != VISUAL_ASSET_CONTENT_TYPE
            or not payload.startswith(b"\x89PNG\r\n\x1a\n")
        ):
            raise VisualAssetStoreIntegrityError(
                "visual asset bytes do not match immutable metadata"
            )
        return stored

    def put_bytes(
        self,
        *,
        object_key: str,
        payload: bytes,
        artifact_id: str,
        document_id: str,
        source_sha256: str,
        document_ir_sha256: str,
        renderer_fingerprint: str,
        width_px: int,
        height_px: int,
    ) -> VisualAssetWriteResult:
        asset_sha256 = _validate_write(
            object_key=object_key,
            payload=payload,
            artifact_id=artifact_id,
            document_id=document_id,
            source_sha256=source_sha256,
            document_ir_sha256=document_ir_sha256,
            renderer_fingerprint=renderer_fingerprint,
            width_px=width_px,
            height_px=height_px,
        )
        self.ensure_ready()
        existing = self.stat(object_key)
        if existing is not None:
            _validate_existing(
                existing,
                object_key=object_key,
                artifact_id=artifact_id,
                document_id=document_id,
                source_sha256=source_sha256,
                document_ir_sha256=document_ir_sha256,
                renderer_fingerprint=renderer_fingerprint,
                asset_sha256=asset_sha256,
                size_bytes=len(payload),
                width_px=width_px,
                height_px=height_px,
            )
            return VisualAssetWriteResult(stored_asset=existing, created=False)

        target = self._resolve(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
        created = False
        try:
            with temporary.open("xb") as output:
                output.write(payload)
                output.flush()
                os.fsync(output.fileno())
            try:
                os.link(temporary, target)
                created = True
            except FileExistsError:
                created = False
        finally:
            temporary.unlink(missing_ok=True)
        if not created:
            raced = self.stat(object_key)
            if raced is None:
                raise VisualAssetStoreIntegrityError(
                    "visual asset write raced without a readable object"
                )
            _validate_existing(
                raced,
                object_key=object_key,
                artifact_id=artifact_id,
                document_id=document_id,
                source_sha256=source_sha256,
                document_ir_sha256=document_ir_sha256,
                renderer_fingerprint=renderer_fingerprint,
                asset_sha256=asset_sha256,
                size_bytes=len(payload),
                width_px=width_px,
                height_px=height_px,
            )
            return VisualAssetWriteResult(stored_asset=raced, created=False)

        stored = StoredVisualAsset(
            object_key=object_key,
            artifact_id=artifact_id,
            document_id=document_id,
            source_sha256=source_sha256,
            document_ir_sha256=document_ir_sha256,
            renderer_fingerprint=renderer_fingerprint,
            asset_sha256=asset_sha256,
            size_bytes=len(payload),
            width_px=width_px,
            height_px=height_px,
            content_type=VISUAL_ASSET_CONTENT_TYPE,
            stored_at=datetime.now(UTC),
        )
        self._write_metadata(target, stored)
        verified = self.stat(object_key)
        if verified is None:
            raise VisualAssetStoreIntegrityError("visual asset disappeared after write")
        return VisualAssetWriteResult(stored_asset=verified, created=True)

    def iter_bytes(
        self,
        object_key: str,
        *,
        offset: int = 0,
        length: int | None = None,
        chunk_size: int = VISUAL_ASSET_STREAM_CHUNK_SIZE,
    ) -> Iterator[bytes]:
        _validate_range(offset, length, chunk_size)
        target = self._resolve(object_key)
        if not target.is_file():
            raise VisualAssetNotFoundError(f"visual asset {object_key!r} does not exist")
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

    def _resolve(self, object_key: str) -> Path:
        pure = PurePosixPath(object_key)
        if (
            pure.is_absolute()
            or not pure.parts
            or any(part in {"", ".", ".."} for part in pure.parts)
            or "\\" in object_key
        ):
            raise VisualAssetStoreIntegrityError("unsafe visual asset object key")
        candidate = (self._root / Path(*pure.parts)).resolve()
        try:
            candidate.relative_to(self._root)
        except ValueError as error:
            raise VisualAssetStoreIntegrityError(
                "visual asset object key escapes configured root"
            ) from error
        return candidate

    @staticmethod
    def _metadata_path(target: Path) -> Path:
        return target.with_name(f"{target.name}.metadata.json")

    def _write_metadata(self, target: Path, stored: StoredVisualAsset) -> None:
        metadata_path = self._metadata_path(target)
        temporary = metadata_path.with_name(f".{metadata_path.name}.{uuid4().hex}.tmp")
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
            with temporary.open("x", encoding="utf-8", newline="\n") as output:
                output.write(payload)
                output.flush()
                os.fsync(output.fileno())
            try:
                os.link(temporary, metadata_path)
            except FileExistsError:
                existing = self.stat(stored.object_key)
                if existing is None:
                    raise VisualAssetStoreIntegrityError(
                        "visual metadata raced without a readable asset"
                    ) from None
        finally:
            temporary.unlink(missing_ok=True)


class _MinioStat(Protocol):
    size: int
    content_type: str | None
    etag: str
    metadata: Mapping[str, str]


class _MinioResponse(Protocol):
    def stream(self, amt: int) -> Iterator[bytes]: ...

    def close(self) -> None: ...

    def release_conn(self) -> None: ...


class _MinioVisualClient(Protocol):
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


class MinioVisualAssetStore:
    """MinIO adapter using verified custom metadata and content-addressed keys."""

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
            _MinioVisualClient,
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

    def stat(self, object_key: str) -> StoredVisualAsset | None:
        try:
            result = self._client.stat_object(self._bucket_name, object_key)
        except S3Error as error:
            if error.code in {"NoSuchBucket", "NoSuchKey", "NoSuchObject", "NotFound"}:
                return None
            raise VisualAssetStoreError(
                f"MinIO could not inspect visual asset {object_key!r}"
            ) from error
        if result.content_type != VISUAL_ASSET_CONTENT_TYPE:
            raise VisualAssetStoreIntegrityError("MinIO visual asset is not image/png")
        metadata = {key.lower(): value for key, value in result.metadata.items()}
        try:
            stored = StoredVisualAsset(
                object_key=object_key,
                artifact_id=_required_metadata(metadata, "artifact-id"),
                document_id=_required_metadata(metadata, "document-id"),
                source_sha256=_required_metadata(metadata, "source-sha256"),
                document_ir_sha256=_required_metadata(metadata, "document-ir-sha256"),
                renderer_fingerprint=_required_metadata(metadata, "renderer-fingerprint"),
                asset_sha256=_required_metadata(metadata, "asset-sha256"),
                size_bytes=result.size,
                width_px=int(_required_metadata(metadata, "width-px")),
                height_px=int(_required_metadata(metadata, "height-px")),
                content_type="image/png",
                stored_at=datetime.fromisoformat(_required_metadata(metadata, "stored-at")),
                etag=result.etag,
            )
        except (ValueError, TypeError) as error:
            raise VisualAssetStoreIntegrityError(
                "MinIO visual asset metadata is incomplete or invalid"
            ) from error
        return stored

    def put_bytes(
        self,
        *,
        object_key: str,
        payload: bytes,
        artifact_id: str,
        document_id: str,
        source_sha256: str,
        document_ir_sha256: str,
        renderer_fingerprint: str,
        width_px: int,
        height_px: int,
    ) -> VisualAssetWriteResult:
        asset_sha256 = _validate_write(
            object_key=object_key,
            payload=payload,
            artifact_id=artifact_id,
            document_id=document_id,
            source_sha256=source_sha256,
            document_ir_sha256=document_ir_sha256,
            renderer_fingerprint=renderer_fingerprint,
            width_px=width_px,
            height_px=height_px,
        )
        self.ensure_ready()
        existing = self.stat(object_key)
        if existing is not None:
            _validate_existing(
                existing,
                object_key=object_key,
                artifact_id=artifact_id,
                document_id=document_id,
                source_sha256=source_sha256,
                document_ir_sha256=document_ir_sha256,
                renderer_fingerprint=renderer_fingerprint,
                asset_sha256=asset_sha256,
                size_bytes=len(payload),
                width_px=width_px,
                height_px=height_px,
            )
            return VisualAssetWriteResult(stored_asset=existing, created=False)
        now = datetime.now(UTC)
        metadata = {
            "artifact-id": artifact_id,
            "document-id": document_id,
            "source-sha256": source_sha256,
            "document-ir-sha256": document_ir_sha256,
            "renderer-fingerprint": renderer_fingerprint,
            "asset-sha256": asset_sha256,
            "width-px": str(width_px),
            "height-px": str(height_px),
            "stored-at": now.isoformat(),
        }
        try:
            self._client.put_object(
                self._bucket_name,
                object_key,
                io.BytesIO(payload),
                len(payload),
                content_type=VISUAL_ASSET_CONTENT_TYPE,
                metadata=metadata,
            )
        except S3Error as error:
            raise VisualAssetStoreError(
                f"MinIO could not write visual asset {object_key!r}"
            ) from error
        stored = self.stat(object_key)
        if stored is None:
            raise VisualAssetStoreIntegrityError("MinIO visual asset disappeared after write")
        _validate_existing(
            stored,
            object_key=object_key,
            artifact_id=artifact_id,
            document_id=document_id,
            source_sha256=source_sha256,
            document_ir_sha256=document_ir_sha256,
            renderer_fingerprint=renderer_fingerprint,
            asset_sha256=asset_sha256,
            size_bytes=len(payload),
            width_px=width_px,
            height_px=height_px,
        )
        return VisualAssetWriteResult(stored_asset=stored, created=True)

    def iter_bytes(
        self,
        object_key: str,
        *,
        offset: int = 0,
        length: int | None = None,
        chunk_size: int = VISUAL_ASSET_STREAM_CHUNK_SIZE,
    ) -> Iterator[bytes]:
        _validate_range(offset, length, chunk_size)
        stored = self.stat(object_key)
        if stored is None:
            raise VisualAssetNotFoundError(f"visual asset {object_key!r} does not exist")
        resolved_length = stored.size_bytes - offset if length is None else length
        if offset > stored.size_bytes or resolved_length < 0:
            raise ValueError("visual asset byte range is outside the object")
        response = self._client.get_object(
            self._bucket_name,
            object_key,
            offset=offset,
            length=resolved_length,
        )
        try:
            yield from response.stream(chunk_size)
        finally:
            response.close()
            response.release_conn()


def _required_metadata(metadata: Mapping[str, str], key: str) -> str:
    value = metadata.get(key) or metadata.get(f"x-amz-meta-{key}")
    if not value:
        raise ValueError(f"missing MinIO metadata {key}")
    return value


def _validate_range(offset: int, length: int | None, chunk_size: int) -> None:
    if offset < 0 or (length is not None and length < 0) or chunk_size < 1:
        raise ValueError("invalid visual asset byte range")
