import json
from pathlib import Path

import pytest
from alphalens_core.documents import (
    BlockIR,
    DocumentIR,
    DocumentIRStoreIntegrityError,
    DocumentPreflight,
    LocalDocumentIRStore,
    NormalizedRect,
    PageIR,
    PageQuality,
    ParseQualityMetrics,
    ParserConfigError,
    ParserQualityWeights,
    build_block_id,
    build_document_ir_object_key,
    canonical_document_ir_bytes,
    document_ir_sha256,
    load_pdf_parser_config,
    parse_document_ir_bytes,
)


def test_versioned_pymupdf_config_has_exact_runtime_identity() -> None:
    repository_root = Path(__file__).resolve().parents[4]

    config = load_pdf_parser_config(
        repository_root / "configs" / "parser" / "pymupdf-v1.json"
    )

    assert config.parser_name == "PyMuPDF"
    assert config.parser_version == "1.28.0"
    assert config.config_version == "pymupdf-v1"
    assert (
        config.fingerprint
        == "e2898aa120915dfc70605018c2a1f2312ea5a3bfc5ba81e398b06169de57c4e5"
    )


def test_parser_config_rejects_unversioned_weight_changes(tmp_path: Path) -> None:
    config_path = tmp_path / "invalid.json"
    config_path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "config_version": "pymupdf-v1",
                "parser_name": "PyMuPDF",
                "parser_version": "1.28.0",
                "extraction_mode": "blocks",
                "sort_reading_order": True,
                "coordinate_system": "normalized_top_left",
                "coordinate_precision": 6,
                "quality_thresholds": {
                    "minimum_text_characters_per_page": 20,
                    "maximum_low_text_page_ratio": 0.35,
                    "maximum_invalid_bbox_ratio": 0.01,
                },
                "quality_weights": {
                    "page_success": 0.5,
                    "text_coverage": 0.5,
                    "bbox_validity": 0.5,
                },
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ParserConfigError):
        load_pdf_parser_config(config_path)


def test_canonical_document_ir_round_trips_byte_for_byte() -> None:
    document_ir = _document_ir("AlphaLens deterministic block")

    first_payload = canonical_document_ir_bytes(document_ir)
    second_payload = canonical_document_ir_bytes(
        parse_document_ir_bytes(first_payload)
    )

    assert first_payload == second_payload
    assert first_payload.endswith(b"\n")
    assert b'"document_id"' in first_payload
    assert document_ir_sha256(first_payload) == document_ir_sha256(
        second_payload
    )


def test_local_document_ir_store_is_idempotent_and_detects_conflicts(
    tmp_path: Path,
) -> None:
    store = LocalDocumentIRStore(tmp_path / "objects")
    first_ir = _document_ir("First deterministic block")
    conflicting_ir = _document_ir("Conflicting deterministic block")
    first_payload = canonical_document_ir_bytes(first_ir)
    conflicting_payload = canonical_document_ir_bytes(conflicting_ir)
    object_key = build_document_ir_object_key(
        first_ir.document_id,
        first_ir.source_hash,
        first_ir.parser_fingerprint,
    )

    first = store.put_bytes(
        object_key=object_key,
        payload=first_payload,
        document_id=first_ir.document_id,
        source_sha256=first_ir.source_hash,
        parser_fingerprint=first_ir.parser_fingerprint,
    )
    second = store.put_bytes(
        object_key=object_key,
        payload=first_payload,
        document_id=first_ir.document_id,
        source_sha256=first_ir.source_hash,
        parser_fingerprint=first_ir.parser_fingerprint,
    )

    assert first.created is True
    assert second.created is False
    assert store.read_bytes(object_key) == first_payload

    with pytest.raises(DocumentIRStoreIntegrityError, match="conflict"):
        store.put_bytes(
            object_key=object_key,
            payload=conflicting_payload,
            document_id=conflicting_ir.document_id,
            source_sha256=conflicting_ir.source_hash,
            parser_fingerprint=conflicting_ir.parser_fingerprint,
        )

    stored_path = store.root / Path(*object_key.split("/"))
    stored_path.write_bytes(b"{}\n")
    with pytest.raises(DocumentIRStoreIntegrityError, match="do not match"):
        store.stat(object_key)


def _document_ir(text: str) -> DocumentIR:
    document_id = "document_ir_fixture"
    source_hash = "a" * 64
    parser_fingerprint = (
        "e2898aa120915dfc70605018c2a1f2312ea5a3bfc5ba81e398b06169de57c4e5"
    )
    weights = ParserQualityWeights(
        page_success=0.5,
        text_coverage=0.3,
        bbox_validity=0.2,
    )
    return DocumentIR(
        schema_version="1.0",
        document_id=document_id,
        source_hash=source_hash,
        parser_name="PyMuPDF",
        parser_version="1.28.0",
        parser_config_version="pymupdf-v1",
        parser_fingerprint=parser_fingerprint,
        coordinate_system="normalized_top_left",
        parse_status="PARSED",
        preflight=DocumentPreflight(
            page_count=1,
            needs_password=False,
            pdf_page_label_rule_count=0,
            has_pdf_page_labels=False,
        ),
        pages=(
            PageIR(
                page_index=0,
                page_number=1,
                page_label=None,
                width=612,
                height=792,
                source_rotation=0,
                blocks=(
                    BlockIR(
                        block_id=build_block_id(
                            document_id=document_id,
                            page_index=0,
                            source_block_number=0,
                        ),
                        block_type="text",
                        text=text,
                        section_path=(),
                        bbox=NormalizedRect(
                            x0=0.1,
                            y0=0.1,
                            x1=0.9,
                            y1=0.2,
                        ),
                        reading_order=0,
                        source_block_number=0,
                    ),
                ),
                quality=PageQuality(
                    extraction_succeeded=True,
                    failure_code=None,
                    text_character_count=len(text.replace(" ", "")),
                    text_block_count=1,
                    image_block_count=0,
                    invalid_bbox_count=0,
                    unsupported_block_count=0,
                    low_text=False,
                ),
            ),
        ),
        artifacts=(),
        parse_quality=1,
        quality_weights=weights,
        quality_metrics=ParseQualityMetrics(
            semantic_accuracy_evaluated=False,
            page_success_ratio=1,
            text_coverage_ratio=1,
            bbox_validity_ratio=1,
            failed_page_count=0,
            low_text_page_count=0,
            total_text_characters=len(text.replace(" ", "")),
            text_block_count=1,
            image_block_count=0,
            invalid_bbox_count=0,
            unsupported_block_count=0,
        ),
    )
