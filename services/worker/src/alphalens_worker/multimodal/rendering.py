"""Render only selected PDF pages or regions into immutable PNG assets."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

import pymupdf
from alphalens_core.documents import NormalizedRect
from alphalens_core.multimodal import (
    ArtifactType,
    SelectiveMultimodalConfig,
    VisualArtifact,
    VisualAssetStore,
    build_visual_artifact_id,
    build_visual_asset_object_key,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator


class _RectLike(Protocol):
    width: float
    height: float
    is_empty: bool

    def contains(self, other: object) -> bool: ...


class _PixmapLike(Protocol):
    width: int
    height: int

    def tobytes(self, output: str) -> bytes: ...


class _PageLike(Protocol):
    rect: _RectLike

    def get_pixmap(
        self,
        *,
        matrix: object,
        clip: object,
        alpha: bool,
        colorspace: object,
        annots: bool,
    ) -> _PixmapLike: ...


class _DocumentLike(Protocol):
    page_count: int

    def load_page(self, page_index: int) -> _PageLike: ...

    def close(self) -> None: ...


class VisualRenderingError(RuntimeError):
    """Raised when a targeted render cannot preserve immutable identity."""


class TargetedRenderSpec(BaseModel):
    """One server-owned region selected before any visual provider call."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    artifact_type: ArtifactType
    page_index: int = Field(ge=0)
    ordinal: int = Field(ge=0)
    title: str = Field(min_length=3, max_length=500)
    section_path: tuple[str, ...] = Field(min_length=1)
    bbox: NormalizedRect
    source_block_ids: tuple[str, ...] = Field(min_length=1)
    parse_quality: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_source_blocks(self) -> TargetedRenderSpec:
        if len(self.source_block_ids) != len(set(self.source_block_ids)):
            raise ValueError("targeted render source Block IDs must be unique")
        return self


@dataclass(frozen=True)
class RenderedVisualArtifact:
    """Rendered metadata plus whether immutable storage created the object."""

    artifact: VisualArtifact
    created: bool


class TargetedVisualRenderer:
    """PyMuPDF renderer that never scans or renders unselected pages."""

    def __init__(
        self,
        *,
        config: SelectiveMultimodalConfig,
        store: VisualAssetStore,
    ) -> None:
        self._config = config
        self._store = store

    def render(
        self,
        *,
        pdf_path: Path,
        document_id: str,
        source_sha256: str,
        document_ir_sha256: str,
        spec: TargetedRenderSpec,
    ) -> RenderedVisualArtifact:
        """Render exactly one normalized page region and persist its PNG bytes."""

        self._validate_runtime()
        resolved_pdf = pdf_path.expanduser().resolve()
        if not resolved_pdf.is_file():
            raise VisualRenderingError("targeted source PDF does not exist")
        actual_source_sha256 = _sha256_file(resolved_pdf)
        if actual_source_sha256 != source_sha256:
            raise VisualRenderingError("targeted source PDF conflicts with source SHA-256")

        try:
            document = cast(_DocumentLike, pymupdf.open(resolved_pdf))
        except Exception as error:
            raise VisualRenderingError("PyMuPDF could not open the source PDF") from error
        try:
            if spec.page_index >= document.page_count:
                raise VisualRenderingError("targeted page index exceeds the source PDF")
            page = document.load_page(spec.page_index)
            clip = cast(
                _RectLike,
                pymupdf.Rect(
                    spec.bbox.x0 * page.rect.width,
                    spec.bbox.y0 * page.rect.height,
                    spec.bbox.x1 * page.rect.width,
                    spec.bbox.y1 * page.rect.height,
                ),
            )
            if clip.is_empty or not page.rect.contains(clip):
                raise VisualRenderingError("targeted region is outside the PDF page")
            scale = self._config.renderer.dpi / 72
            pixmap = page.get_pixmap(
                matrix=pymupdf.Matrix(scale, scale),
                clip=clip,
                alpha=self._config.renderer.alpha,
                colorspace=pymupdf.csRGB,
                annots=False,
            )
            payload = pixmap.tobytes("png")
            width_px = pixmap.width
            height_px = pixmap.height
        except VisualRenderingError:
            raise
        except Exception as error:
            raise VisualRenderingError("targeted PDF region could not be rendered") from error
        finally:
            document.close()

        artifact_id = build_visual_artifact_id(
            document_id=document_id,
            page_index=spec.page_index,
            artifact_type=spec.artifact_type,
            ordinal=spec.ordinal,
        )
        asset_sha256 = hashlib.sha256(payload).hexdigest()
        object_key = build_visual_asset_object_key(
            document_id=document_id,
            source_sha256=source_sha256,
            document_ir_sha256=document_ir_sha256,
            renderer_fingerprint=self._config.renderer.fingerprint,
            artifact_id=artifact_id,
            asset_sha256=asset_sha256,
        )
        write = self._store.put_bytes(
            object_key=object_key,
            payload=payload,
            artifact_id=artifact_id,
            document_id=document_id,
            source_sha256=source_sha256,
            document_ir_sha256=document_ir_sha256,
            renderer_fingerprint=self._config.renderer.fingerprint,
            width_px=width_px,
            height_px=height_px,
        )
        artifact = VisualArtifact(
            artifact_id=artifact_id,
            artifact_type=spec.artifact_type,
            document_id=document_id,
            source_sha256=source_sha256,
            document_ir_sha256=document_ir_sha256,
            renderer_fingerprint=self._config.renderer.fingerprint,
            page_index=spec.page_index,
            page_number=spec.page_index + 1,
            title=spec.title,
            section_path=spec.section_path,
            bbox=spec.bbox,
            source_block_ids=spec.source_block_ids,
            media_type="image/png",
            object_key=object_key,
            asset_sha256=asset_sha256,
            asset_size_bytes=len(payload),
            width_px=width_px,
            height_px=height_px,
            parse_quality=spec.parse_quality,
            verification_status="VERIFIED",
        )
        return RenderedVisualArtifact(artifact=artifact, created=write.created)

    def _validate_runtime(self) -> None:
        if pymupdf.VersionBind != self._config.renderer.renderer_version:
            raise VisualRenderingError(
                "PyMuPDF runtime version conflicts with visual renderer config"
            )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()
