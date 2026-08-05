"""Tests for bounded, deterministic visual artifact rendering."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pymupdf
import pytest
from alphalens_core.documents import NormalizedRect
from alphalens_core.multimodal import (
    ArtifactType,
    LocalVisualAssetStore,
    load_multimodal_config,
)
from alphalens_worker.multimodal import (
    TargetedRenderSpec,
    TargetedVisualRenderer,
    VisualRenderingError,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = (
    REPOSITORY_ROOT
    / "configs"
    / "multimodal"
    / "selective-multimodal-evidence-v1.json"
)
DOCUMENT_ID = "document_visual_render_fixture"
DOCUMENT_IR_SHA256 = "2" * 64
SOURCE_BLOCK_ID = "block_document_visual_render_fixture_p0002_b0000"


def test_renderer_loads_only_target_page_and_is_content_addressed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    pdf_path = tmp_path / "two-pages.pdf"
    _write_pdf(pdf_path)
    source_sha256 = _sha256(pdf_path)
    loaded_page_indexes: list[int] = []
    real_open = pymupdf.open

    class RecordingDocument:
        def __init__(self, document: Any) -> None:
            self._document = document
            self.page_count = document.page_count

        def load_page(self, page_index: int) -> Any:
            loaded_page_indexes.append(page_index)
            return self._document.load_page(page_index)

        def close(self) -> None:
            self._document.close()

    def recording_open(path: Path) -> RecordingDocument:
        return RecordingDocument(real_open(path))

    monkeypatch.setattr(pymupdf, "open", recording_open)
    renderer = _renderer(tmp_path)
    spec = _spec(
        artifact_type="page_image",
        bbox=NormalizedRect(x0=0, y0=0, x1=1, y1=1),
    )

    first = renderer.render(
        pdf_path=pdf_path,
        document_id=DOCUMENT_ID,
        source_sha256=source_sha256,
        document_ir_sha256=DOCUMENT_IR_SHA256,
        spec=spec,
    )
    second = renderer.render(
        pdf_path=pdf_path,
        document_id=DOCUMENT_ID,
        source_sha256=source_sha256,
        document_ir_sha256=DOCUMENT_IR_SHA256,
        spec=spec,
    )

    assert loaded_page_indexes == [1, 1]
    assert first.created is True
    assert second.created is False
    assert first.artifact == second.artifact
    assert first.artifact.page_index == 1
    assert first.artifact.page_number == 2
    assert first.artifact.width_px == 400
    assert first.artifact.height_px == 200
    assert first.artifact.object_key.endswith(
        f"/{first.artifact.artifact_id}/{first.artifact.asset_sha256}.png"
    )


def test_renderer_preserves_normalized_clip_dimensions(tmp_path: Path) -> None:
    pdf_path = tmp_path / "two-pages.pdf"
    _write_pdf(pdf_path)
    result = _renderer(tmp_path).render(
        pdf_path=pdf_path,
        document_id=DOCUMENT_ID,
        source_sha256=_sha256(pdf_path),
        document_ir_sha256=DOCUMENT_IR_SHA256,
        spec=_spec(
            artifact_type="chart",
            bbox=NormalizedRect(x0=0.25, y0=0.2, x1=0.75, y1=0.8),
        ),
    )

    assert result.artifact.width_px == 200
    assert result.artifact.height_px == 120
    assert result.artifact.bbox == NormalizedRect(
        x0=0.25,
        y0=0.2,
        x1=0.75,
        y1=0.8,
    )


def test_renderer_rejects_identity_page_and_region_drift(tmp_path: Path) -> None:
    pdf_path = tmp_path / "two-pages.pdf"
    _write_pdf(pdf_path)
    renderer = _renderer(tmp_path)
    source_sha256 = _sha256(pdf_path)

    with pytest.raises(VisualRenderingError, match="source SHA-256"):
        renderer.render(
            pdf_path=pdf_path,
            document_id=DOCUMENT_ID,
            source_sha256="0" * 64,
            document_ir_sha256=DOCUMENT_IR_SHA256,
            spec=_spec(),
        )

    with pytest.raises(VisualRenderingError, match="page index"):
        renderer.render(
            pdf_path=pdf_path,
            document_id=DOCUMENT_ID,
            source_sha256=source_sha256,
            document_ir_sha256=DOCUMENT_IR_SHA256,
            spec=_spec(page_index=2),
        )

    unsafe_spec = TargetedRenderSpec.model_construct(
        artifact_type="chart",
        page_index=1,
        ordinal=0,
        title="Outside page region",
        section_path=("Fixture",),
        bbox=NormalizedRect.model_construct(x0=-0.1, y0=0, x1=0.5, y1=0.5),
        source_block_ids=(SOURCE_BLOCK_ID,),
        parse_quality=1,
    )
    with pytest.raises(VisualRenderingError, match="outside the PDF page"):
        renderer.render(
            pdf_path=pdf_path,
            document_id=DOCUMENT_ID,
            source_sha256=source_sha256,
            document_ir_sha256=DOCUMENT_IR_SHA256,
            spec=unsafe_spec,
        )


def test_renderer_fails_closed_on_runtime_version_mismatch(tmp_path: Path) -> None:
    config = load_multimodal_config(CONFIG_PATH)
    mismatched = config.model_copy(
        update={
            "renderer": config.renderer.model_copy(
                update={"renderer_version": "9.9.9"}
            )
        }
    )
    renderer = TargetedVisualRenderer(
        config=mismatched,
        store=LocalVisualAssetStore(tmp_path / "visual-assets"),
    )

    with pytest.raises(VisualRenderingError, match="runtime version"):
        renderer.render(
            pdf_path=tmp_path / "not-opened.pdf",
            document_id=DOCUMENT_ID,
            source_sha256="1" * 64,
            document_ir_sha256=DOCUMENT_IR_SHA256,
            spec=_spec(),
        )


def _renderer(tmp_path: Path) -> TargetedVisualRenderer:
    return TargetedVisualRenderer(
        config=load_multimodal_config(CONFIG_PATH),
        store=LocalVisualAssetStore(tmp_path / "visual-assets"),
    )


def _spec(
    *,
    artifact_type: ArtifactType = "chart",
    page_index: int = 1,
    bbox: NormalizedRect | None = None,
) -> TargetedRenderSpec:
    resolved_bbox = bbox or NormalizedRect(x0=0, y0=0, x1=1, y1=1)
    return TargetedRenderSpec(
        artifact_type=artifact_type,
        page_index=page_index,
        ordinal=0,
        title="Targeted visual fixture",
        section_path=("Fixture", "Visual"),
        bbox=resolved_bbox,
        source_block_ids=(SOURCE_BLOCK_ID,),
        parse_quality=1,
    )


def _write_pdf(path: Path) -> None:
    document = pymupdf.open()
    try:
        for index, color in enumerate(((1, 0.9, 0.9), (0.9, 1, 0.9))):
            page = document.new_page(width=200, height=100)
            page.draw_rect(  # pyright: ignore[reportUnknownMemberType]
                page.rect,
                color=color,
                fill=color,
            )
            page.insert_text(  # pyright: ignore[reportUnknownMemberType]
                (18, 52),
                f"AlphaLens visual page {index + 1}",
            )
        document.save(path)  # pyright: ignore[reportUnknownMemberType]
    finally:
        document.close()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
