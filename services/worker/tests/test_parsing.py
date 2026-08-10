# ruff: noqa: RUF001
import hashlib
import json
from pathlib import Path

import alphalens_worker.parsing.parser as parser_module
import pymupdf
import pytest
from alphalens_core.documents import (
    DocumentManifestCatalog,
    LocalDocumentIRStore,
    LocalDocumentObjectStore,
    build_document_ir_object_key,
    build_source_object_key,
    canonical_document_ir_bytes,
    load_pdf_parser_config,
    parse_document_ir_bytes,
)
from alphalens_worker.parsing import (
    DocumentParsingService,
    PdfParsingError,
    PyMuPDFDocumentParser,
    find_quote_block,
    locate_quote_rects,
)

APPLE_SOURCE_SHA256 = (
    "319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4"
)
APPLE_QUOTE = (
    "the Company was authorized by the Board to purchase up to $110 billion "
    "of the Company’s common stock"
)


def test_parser_produces_deterministic_rotated_document_ir(tmp_path: Path) -> None:
    source_path = tmp_path / "fixture.pdf"
    _write_pdf(
        source_path,
        page_texts=[
            "AlphaLens deterministic parser block with enough visible text.",
            "Second page keeps the structural quality threshold satisfied.",
        ],
        first_page_rotation=90,
    )
    parser = PyMuPDFDocumentParser(_parser_config())
    source_sha256 = _sha256(source_path)

    first = parser.parse(
        source_path,
        document_id="document_parser_fixture",
        source_sha256=source_sha256,
    )
    second = parser.parse(
        source_path,
        document_id="document_parser_fixture",
        source_sha256=source_sha256,
    )

    assert canonical_document_ir_bytes(first) == canonical_document_ir_bytes(
        second
    )
    assert first.parse_status == "PARSED"
    assert first.preflight.page_count == 2
    assert first.preflight.has_pdf_page_labels is False
    assert first.pages[0].source_rotation == 90
    assert first.pages[0].width == 300
    assert first.pages[0].height == 200
    assert first.pages[0].blocks[0].bbox.x0 >= 0
    assert first.pages[0].blocks[0].bbox.x1 <= 1
    assert first.quality_metrics.semantic_accuracy_evaluated is False


def test_parse_service_stores_once_and_skips_repeat_parser_work(
    tmp_path: Path,
) -> None:
    source_path = tmp_path / "fixture.pdf"
    _write_pdf(
        source_path,
        page_texts=["AlphaLens parse service produces one immutable artifact."],
    )
    manifest_directory = tmp_path / "manifests"
    manifest_name = _write_manifest(
        manifest_directory,
        source_path,
        document_id="document_parse_service_fixture",
    )
    source_store = LocalDocumentObjectStore(tmp_path / "objects")
    source_sha256 = _sha256(source_path)
    source_store.put_file(
        object_key=build_source_object_key(
            "document_parse_service_fixture",
            source_sha256,
        ),
        source_path=source_path,
        document_id="document_parse_service_fixture",
        sha256=source_sha256,
        size_bytes=source_path.stat().st_size,
        content_type="application/pdf",
    )
    ir_store = LocalDocumentIRStore(tmp_path / "objects")
    parser = PyMuPDFDocumentParser(_parser_config())
    service = DocumentParsingService(
        catalog=DocumentManifestCatalog(manifest_directory),
        source_store=source_store,
        document_ir_store=ir_store,
        parser=parser,
        staging_directory=tmp_path / "staging",
    )

    first = service.parse(manifest_name)
    second = service.parse(manifest_name)

    assert first.artifact_status == "STORED"
    assert second.artifact_status == "ALREADY_PRESENT"
    assert first.document_ir_hash == second.document_ir_hash
    assert first.object_key == second.object_key
    assert list((tmp_path / "staging").iterdir()) == []

    payload = ir_store.read_bytes(first.object_key)
    document_ir = parse_document_ir_bytes(payload)
    assert document_ir.document_id == "document_parse_service_fixture"
    assert document_ir.parser_fingerprint == parser.config.fingerprint


def test_parser_marks_low_text_documents_partial(tmp_path: Path) -> None:
    source_path = tmp_path / "mostly-empty.pdf"
    _write_pdf(
        source_path,
        page_texts=[
            "One populated page with enough deterministic text for extraction.",
            "",
        ],
    )

    document_ir = PyMuPDFDocumentParser(_parser_config()).parse(
        source_path,
        document_id="document_low_text_fixture",
        source_sha256=_sha256(source_path),
    )

    assert document_ir.parse_status == "PARTIALLY_PARSED"
    assert document_ir.quality_metrics.low_text_page_count == 1
    assert document_ir.parse_quality < 1


def test_parser_fails_closed_for_version_mismatch_and_encrypted_pdf(
    tmp_path: Path,
) -> None:
    mismatched_config = _parser_config().model_copy(
        update={"parser_version": "9.9.9"}
    )
    with pytest.raises(PdfParsingError) as mismatch:
        PyMuPDFDocumentParser(mismatched_config)
    assert mismatch.value.code == "parser_version_mismatch"

    encrypted_path = tmp_path / "encrypted.pdf"
    _write_pdf(
        encrypted_path,
        page_texts=["Protected AlphaLens fixture."],
        user_password="fixture-password",
    )
    parser = PyMuPDFDocumentParser(_parser_config())
    with pytest.raises(PdfParsingError) as encrypted:
        parser.parse(
            encrypted_path,
            document_id="document_encrypted_fixture",
            source_sha256=_sha256(encrypted_path),
        )
    assert encrypted.value.code == "pdf_password_required"
    assert encrypted.value.parse_status == "QUARANTINED"


def test_parse_service_requires_acquired_source(tmp_path: Path) -> None:
    source_path = tmp_path / "fixture.pdf"
    _write_pdf(source_path, page_texts=["Manifest exists without source bytes."])
    manifest_directory = tmp_path / "manifests"
    manifest_name = _write_manifest(
        manifest_directory,
        source_path,
        document_id="document_missing_source_fixture",
    )
    service = DocumentParsingService(
        catalog=DocumentManifestCatalog(manifest_directory),
        source_store=LocalDocumentObjectStore(tmp_path / "objects"),
        document_ir_store=LocalDocumentIRStore(tmp_path / "objects"),
        parser=PyMuPDFDocumentParser(_parser_config()),
        staging_directory=tmp_path / "staging",
    )

    with pytest.raises(PdfParsingError) as raised:
        service.parse(manifest_name)

    assert raised.value.code == "document_source_unavailable"


def test_parser_rejects_malformed_pdf(tmp_path: Path) -> None:
    source_path = tmp_path / "malformed.pdf"
    source_path.write_bytes(b"%PDF-not-a-valid-document")

    with pytest.raises(PdfParsingError) as raised:
        PyMuPDFDocumentParser(_parser_config()).parse(
            source_path,
            document_id="document_malformed_fixture",
            source_sha256=_sha256(source_path),
        )

    assert raised.value.code == "pdf_open_failed"


def test_parser_maps_page_extraction_failure_to_finite_status(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    class FailingPage:
        rect = pymupdf.Rect(0, 0, 200, 300)
        rotation = 0
        rotation_matrix = pymupdf.Matrix(1, 1)

        @staticmethod
        def get_label() -> str:
            return ""

        @staticmethod
        def get_text(_option: str, *, sort: bool):
            del sort
            raise RuntimeError("synthetic extraction failure")

    fake_document = _FakeDocument(FailingPage())
    monkeypatch.setattr(
        parser_module.pymupdf,
        "open",
        lambda _path: fake_document,
    )

    with pytest.raises(PdfParsingError) as raised:
        PyMuPDFDocumentParser(_parser_config()).parse(
            tmp_path / "synthetic.pdf",
            document_id="document_page_failure_fixture",
            source_sha256="a" * 64,
        )

    assert raised.value.code == "pdf_all_pages_failed"
    assert fake_document.closed is True


def test_parser_counts_invalid_empty_bboxes_without_emitting_blocks(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    class InvalidBBoxPage:
        rect = pymupdf.Rect(0, 0, 200, 300)
        rotation = 0
        rotation_matrix = pymupdf.Matrix(1, 1)

        @staticmethod
        def get_label() -> str:
            return ""

        @staticmethod
        def get_text(_option: str, *, sort: bool):
            del sort
            return [(10.0, 10.0, 10.0, 20.0, "empty bbox", 0, 0)]

    monkeypatch.setattr(
        parser_module.pymupdf,
        "open",
        lambda _path: _FakeDocument(InvalidBBoxPage()),
    )

    document_ir = PyMuPDFDocumentParser(_parser_config()).parse(
        tmp_path / "synthetic.pdf",
        document_id="document_invalid_bbox_fixture",
        source_sha256="b" * 64,
    )

    assert document_ir.parse_status == "PARTIALLY_PARSED"
    assert document_ir.pages[0].blocks == ()
    assert document_ir.pages[0].quality.invalid_bbox_count == 1
    assert document_ir.quality_metrics.bbox_validity_ratio == 0


def test_real_apple_citation_locator_matches_page_block_and_rects() -> None:
    repository_root = Path(__file__).resolve().parents[3]
    source_path = (
        repository_root
        / "data"
        / "raw"
        / "documents"
        / "document_apple_2024_10k"
        / "source"
        / f"{APPLE_SOURCE_SHA256}.pdf"
    )
    if not source_path.is_file():
        pytest.skip("ignored Apple source PDF is not available")

    config = _parser_config()
    parser = PyMuPDFDocumentParser(config)
    document_ir = parser.parse(
        source_path,
        document_id="document_apple_2024_10k",
        source_sha256=APPLE_SOURCE_SHA256,
    )

    assert document_ir.preflight.page_count == 121
    page = document_ir.pages[21]
    assert page.page_index == 21
    assert page.page_number == 22
    assert page.page_label is None
    block = find_quote_block(page, APPLE_QUOTE)
    assert block is not None
    assert block.block_id == "block_document_apple_2024_10k_p0022_b0027"
    assert block.bbox.model_dump() == {
        "x0": 0.110294,
        "y0": 0.510664,
        "x1": 0.863902,
        "y1": 0.581371,
    }

    pdf = pymupdf.open(source_path)
    try:
        raw_page = pdf[21]
        rects = locate_quote_rects(
            raw_page,
            APPLE_QUOTE,
            precision=config.coordinate_precision,
        )
        assert [rect.model_dump() for rect in rects] == [
            {
                "x0": 0.307497,
                "y0": 0.510664,
                "x1": 0.863807,
                "y1": 0.520765,
            },
            {
                "x0": 0.139706,
                "y0": 0.522785,
                "x1": 0.22585,
                "y1": 0.532886,
            },
        ]
        assert raw_page.search_for("Apple Inc. | 2024 Form 10-K | 19")
    finally:
        pdf.close()

    object_key = build_document_ir_object_key(
        document_ir.document_id,
        document_ir.source_hash,
        document_ir.parser_fingerprint,
    )
    assert object_key.endswith(
        "/e2898aa120915dfc70605018c2a1f2312ea5a3bfc5ba81e398b06169de57c4e5.json"
    )


def _parser_config():
    repository_root = Path(__file__).resolve().parents[3]
    return load_pdf_parser_config(
        repository_root / "configs" / "parser" / "pymupdf-v1.json"
    )


def _write_pdf(
    path: Path,
    *,
    page_texts: list[str],
    first_page_rotation: int = 0,
    user_password: str | None = None,
) -> None:
    document = pymupdf.open()
    for page_index, text in enumerate(page_texts):
        page = document.new_page(width=200, height=300)
        if text:
            page.insert_text((20, 50), text, fontsize=10)
        if page_index == 0 and first_page_rotation:
            page.set_rotation(first_page_rotation)

    save_options = {}
    if user_password is not None:
        save_options = {
            "encryption": pymupdf.PDF_ENCRYPT_AES_256,
            "owner_pw": "owner-password",
            "user_pw": user_password,
        }
    document.save(path, **save_options)
    document.close()


def _write_manifest(
    directory: Path,
    source_path: Path,
    *,
    document_id: str,
) -> str:
    directory.mkdir()
    manifest_name = "parse-fixture.json"
    payload = source_path.read_bytes()
    (directory / manifest_name).write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "manifest_id": "parse.fixture",
                "verified_at": "2026-07-31",
                "document": {
                    "document_id": document_id,
                    "company_code": "TEST",
                    "company_name": "Test Company",
                    "title": "Parser Fixture",
                    "document_type": "10-K",
                    "published_date": "2026-01-01",
                    "source": {
                        "name": "Local Test Fixture",
                        "url": "https://example.com/parser-fixture.pdf",
                        "allowed_host": "example.com",
                        "media_type": "application/pdf",
                        "expected_sha256": hashlib.sha256(payload).hexdigest(),
                        "expected_size_bytes": len(payload),
                        "file_name": "parser-fixture.pdf",
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    return manifest_name


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class _FakeDocument:
    needs_pass = False
    page_count = 1

    def __init__(self, page: object) -> None:
        self._page = page
        self.closed = False

    @staticmethod
    def get_page_labels() -> list[dict[str, object]]:
        return []

    def load_page(self, page_index: int) -> object:
        assert page_index == 0
        return self._page

    def close(self) -> None:
        self.closed = True
