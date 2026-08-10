"""Exact-version PyMuPDF adapter producing parser-independent DocumentIR."""

import math
import re
import unicodedata
from pathlib import Path
from typing import Literal, Protocol, cast

import pymupdf
from alphalens_core.documents import (
    BlockIR,
    DocumentIR,
    DocumentPreflight,
    NormalizedRect,
    PageIR,
    PageQuality,
    ParseQualityMetrics,
    PdfParserConfig,
    build_block_id,
)

type RawBlock = tuple[float, float, float, float, str, int, int]
type TerminalParseStatus = Literal["FAILED", "QUARANTINED"]
type PageRotation = Literal[0, 90, 180, 270]


class _RectLike(Protocol):
    x0: float
    y0: float
    x1: float
    y1: float
    width: float
    height: float
    is_valid: bool
    is_empty: bool

    def __mul__(self, matrix: object) -> "_RectLike": ...


class _PageLike(Protocol):
    rect: _RectLike
    rotation: int
    rotation_matrix: object

    def get_label(self) -> str: ...

    def get_text(
        self,
        option: str,
        *,
        sort: bool,
    ) -> object: ...

    def search_for(self, text: str) -> list[_RectLike]: ...


class _DocumentLike(Protocol):
    needs_pass: bool
    page_count: int

    def get_page_labels(self) -> list[dict[str, object]]: ...

    def load_page(self, page_index: int) -> _PageLike: ...

    def close(self) -> None: ...


class PdfParsingError(RuntimeError):
    """Finite, machine-readable parser failure."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        parse_status: TerminalParseStatus = "FAILED",
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.parse_status = parse_status


class PyMuPDFDocumentParser:
    """Normalize one trusted local PDF into deterministic DocumentIR."""

    def __init__(self, config: PdfParserConfig) -> None:
        self._config = config
        if pymupdf.__version__ != config.parser_version:
            raise PdfParsingError(
                "parser_version_mismatch",
                (
                    f"Configured PyMuPDF {config.parser_version}, "
                    f"but runtime is {pymupdf.__version__}."
                ),
            )

    @property
    def config(self) -> PdfParserConfig:
        return self._config

    def parse(
        self,
        source_path: Path,
        *,
        document_id: str,
        source_sha256: str,
    ) -> DocumentIR:
        """Parse one already verified local source file."""

        try:
            document = cast(_DocumentLike, pymupdf.open(source_path))
        except Exception as error:
            raise PdfParsingError(
                "pdf_open_failed",
                "PyMuPDF could not open the validated source PDF.",
            ) from error

        try:
            if document.needs_pass:
                raise PdfParsingError(
                    "pdf_password_required",
                    "The source PDF requires authentication and was quarantined.",
                    parse_status="QUARANTINED",
                )
            if document.page_count < 1:
                raise PdfParsingError(
                    "pdf_has_no_pages",
                    "The source PDF does not contain any pages.",
                )

            try:
                raw_page_labels = document.get_page_labels()
            except Exception as error:
                raise PdfParsingError(
                    "pdf_page_labels_failed",
                    "PyMuPDF could not read the PDF page-label rules.",
                ) from error

            pages = tuple(
                self._extract_page(
                    document,
                    page_index=page_index,
                    document_id=document_id,
                )
                for page_index in range(document.page_count)
            )
        finally:
            document.close()

        metrics = self._build_quality_metrics(pages)
        if metrics.failed_page_count == len(pages):
            raise PdfParsingError(
                "pdf_all_pages_failed",
                "No page produced usable deterministic parser output.",
            )

        low_text_ratio = metrics.low_text_page_count / len(pages)
        invalid_bbox_ratio = 1 - metrics.bbox_validity_ratio
        thresholds = self._config.quality_thresholds
        parse_status: Literal["PARSED", "PARTIALLY_PARSED"] = (
            "PARTIALLY_PARSED"
            if (
                metrics.failed_page_count > 0
                or low_text_ratio > thresholds.maximum_low_text_page_ratio
                or invalid_bbox_ratio > thresholds.maximum_invalid_bbox_ratio
            )
            else "PARSED"
        )
        weights = self._config.quality_weights
        parse_quality = round(
            weights.page_success * metrics.page_success_ratio
            + weights.text_coverage * metrics.text_coverage_ratio
            + weights.bbox_validity * metrics.bbox_validity_ratio,
            6,
        )

        return DocumentIR(
            schema_version="1.0",
            document_id=document_id,
            source_hash=source_sha256,
            parser_name=self._config.parser_name,
            parser_version=self._config.parser_version,
            parser_config_version=self._config.config_version,
            parser_fingerprint=self._config.fingerprint,
            coordinate_system=self._config.coordinate_system,
            parse_status=parse_status,
            preflight=DocumentPreflight(
                page_count=len(pages),
                needs_password=False,
                pdf_page_label_rule_count=len(raw_page_labels),
                has_pdf_page_labels=bool(raw_page_labels),
            ),
            pages=pages,
            artifacts=(),
            parse_quality=parse_quality,
            quality_weights=weights,
            quality_metrics=metrics,
        )

    def _extract_page(
        self,
        document: _DocumentLike,
        *,
        page_index: int,
        document_id: str,
    ) -> PageIR:
        try:
            page = document.load_page(page_index)
        except Exception as error:
            raise PdfParsingError(
                "pdf_page_load_failed",
                f"PyMuPDF could not load page index {page_index}.",
            ) from error

        try:
            page_rect = page.rect
            if (
                not math.isfinite(page_rect.width)
                or not math.isfinite(page_rect.height)
                or page_rect.width <= 0
                or page_rect.height <= 0
            ):
                raise PdfParsingError(
                    "pdf_page_dimensions_invalid",
                    f"Page index {page_index} has invalid rendered dimensions.",
                )

            source_rotation_value = int(page.rotation) % 360
            if source_rotation_value not in {0, 90, 180, 270}:
                raise PdfParsingError(
                    "pdf_page_rotation_invalid",
                    f"Page index {page_index} has an unsupported rotation.",
                )
            source_rotation = cast(PageRotation, source_rotation_value)
            page_label_value = page.get_label().strip()
            page_label = page_label_value or None
        except PdfParsingError:
            raise
        except Exception as error:
            raise PdfParsingError(
                "pdf_page_preflight_failed",
                f"PyMuPDF could not preflight page index {page_index}.",
            ) from error

        try:
            raw_blocks = cast(
                list[RawBlock],
                page.get_text(
                    self._config.extraction_mode,
                    sort=self._config.sort_reading_order,
                ),
            )
        except Exception:
            return PageIR(
                page_index=page_index,
                page_number=page_index + 1,
                page_label=page_label,
                width=page_rect.width,
                height=page_rect.height,
                source_rotation=source_rotation,
                blocks=(),
                quality=PageQuality(
                    extraction_succeeded=False,
                    failure_code="page_block_extraction_failed",
                    text_character_count=0,
                    text_block_count=0,
                    image_block_count=0,
                    invalid_bbox_count=0,
                    unsupported_block_count=0,
                    low_text=True,
                ),
            )

        blocks: list[BlockIR] = []
        invalid_bbox_count = 0
        unsupported_block_count = 0

        for raw_block in raw_blocks:
            if len(raw_block) != 7:
                unsupported_block_count += 1
                continue
            x0, y0, x1, y1, raw_text, source_block_number, raw_block_type = raw_block
            try:
                normalized_bbox = _normalize_rect(
                    cast(_RectLike, pymupdf.Rect(x0, y0, x1, y1)),
                    page=page,
                    precision=self._config.coordinate_precision,
                )
            except Exception:
                normalized_bbox = None
            if normalized_bbox is None:
                invalid_bbox_count += 1
                continue

            if raw_block_type == 0:
                text = _normalize_block_text(raw_text)
                if not text:
                    continue
                block_type: Literal["text", "image"] = "text"
            elif raw_block_type == 1:
                text = None
                block_type = "image"
            else:
                unsupported_block_count += 1
                continue

            blocks.append(
                BlockIR(
                    block_id=build_block_id(
                        document_id=document_id,
                        page_index=page_index,
                        source_block_number=source_block_number,
                    ),
                    block_type=block_type,
                    text=text,
                    section_path=(),
                    bbox=normalized_bbox,
                    reading_order=len(blocks),
                    source_block_number=source_block_number,
                )
            )

        text_blocks = [block for block in blocks if block.block_type == "text"]
        image_block_count = sum(
            block.block_type == "image" for block in blocks
        )
        text_character_count = sum(
            _non_whitespace_character_count(block.text or "")
            for block in text_blocks
        )

        return PageIR(
            page_index=page_index,
            page_number=page_index + 1,
            page_label=page_label,
            width=page_rect.width,
            height=page_rect.height,
            source_rotation=source_rotation,
            blocks=tuple(blocks),
            quality=PageQuality(
                extraction_succeeded=True,
                failure_code=None,
                text_character_count=text_character_count,
                text_block_count=len(text_blocks),
                image_block_count=image_block_count,
                invalid_bbox_count=invalid_bbox_count,
                unsupported_block_count=unsupported_block_count,
                low_text=(
                    text_character_count
                    < self._config.quality_thresholds.minimum_text_characters_per_page
                ),
            ),
        )

    @staticmethod
    def _build_quality_metrics(
        pages: tuple[PageIR, ...],
    ) -> ParseQualityMetrics:
        page_count = len(pages)
        failed_page_count = sum(
            not page.quality.extraction_succeeded for page in pages
        )
        low_text_page_count = sum(page.quality.low_text for page in pages)
        text_block_count = sum(page.quality.text_block_count for page in pages)
        image_block_count = sum(page.quality.image_block_count for page in pages)
        invalid_bbox_count = sum(page.quality.invalid_bbox_count for page in pages)
        valid_bbox_count = text_block_count + image_block_count
        bbox_candidate_count = valid_bbox_count + invalid_bbox_count

        return ParseQualityMetrics(
            semantic_accuracy_evaluated=False,
            page_success_ratio=round(
                (page_count - failed_page_count) / page_count,
                6,
            ),
            text_coverage_ratio=round(
                (page_count - low_text_page_count) / page_count,
                6,
            ),
            bbox_validity_ratio=round(
                (
                    valid_bbox_count / bbox_candidate_count
                    if bbox_candidate_count
                    else 1.0
                ),
                6,
            ),
            failed_page_count=failed_page_count,
            low_text_page_count=low_text_page_count,
            total_text_characters=sum(
                page.quality.text_character_count for page in pages
            ),
            text_block_count=text_block_count,
            image_block_count=image_block_count,
            invalid_bbox_count=invalid_bbox_count,
            unsupported_block_count=sum(
                page.quality.unsupported_block_count for page in pages
            ),
        )


def locate_quote_rects(
    page: _PageLike,
    quote: str,
    *,
    precision: int,
) -> tuple[NormalizedRect, ...]:
    """Locate an exact quote and normalize every cross-line rectangle."""

    normalized_quote = _normalize_block_text(quote).replace("\n", " ")
    if not normalized_quote:
        return ()
    try:
        raw_rects = page.search_for(normalized_quote)
    except Exception as error:
        raise PdfParsingError(
            "citation_quote_search_failed",
            "PyMuPDF could not search the requested page for the exact quote.",
        ) from error

    try:
        normalized_rects = [
            normalized
            for raw_rect in raw_rects
            if (
                normalized := _normalize_rect(
                    raw_rect,
                    page=page,
                    precision=precision,
                )
            )
            is not None
        ]
    except Exception as error:
        raise PdfParsingError(
            "citation_quote_coordinates_failed",
            "PyMuPDF found the quote but its coordinates could not be normalized.",
        ) from error
    return tuple(normalized_rects)


def find_quote_block(page: PageIR, quote: str) -> BlockIR | None:
    """Return the first deterministic text block containing a whitespace-normalized quote."""

    comparable_quote = _text_for_match(quote)
    if not comparable_quote:
        return None
    return next(
        (
            block
            for block in page.blocks
            if block.block_type == "text"
            and block.text is not None
            and comparable_quote in _text_for_match(block.text)
        ),
        None,
    )


def _normalize_rect(
    rect: _RectLike,
    *,
    page: _PageLike,
    precision: int,
) -> NormalizedRect | None:
    if not rect.is_valid or rect.is_empty:
        return None
    rendered_rect = rect * page.rotation_matrix
    page_rect = page.rect
    values = (
        (rendered_rect.x0 - page_rect.x0) / page_rect.width,
        (rendered_rect.y0 - page_rect.y0) / page_rect.height,
        (rendered_rect.x1 - page_rect.x0) / page_rect.width,
        (rendered_rect.y1 - page_rect.y0) / page_rect.height,
    )
    if any(not math.isfinite(value) for value in values):
        return None
    x0, y0, x1, y1 = (_round_unit(value, precision) for value in values)
    if x1 <= x0 or y1 <= y0:
        return None
    return NormalizedRect(x0=x0, y0=y0, x1=x1, y1=y1)


def _round_unit(value: float, precision: int) -> float:
    clamped = min(1.0, max(0.0, value))
    rounded = round(clamped, precision)
    return 0.0 if rounded == 0 else rounded


def _normalize_block_text(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    normalized = normalized.replace("\u00a0", " ")
    lines = [line.rstrip() for line in normalized.splitlines()]
    return "\n".join(lines).strip()


def _text_for_match(value: str) -> str:
    return re.sub(r"\s+", " ", _normalize_block_text(value)).strip()


def _non_whitespace_character_count(value: str) -> int:
    return sum(not character.isspace() for character in value)
