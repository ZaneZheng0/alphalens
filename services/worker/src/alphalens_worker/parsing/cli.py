"""CLI entry point for explicit, manifest-owned deterministic PDF parsing."""

import argparse
import json
import sys
from collections.abc import Sequence

from alphalens_core.documents import (
    DocumentIRIntegrityError,
    DocumentIRStoreError,
    DocumentManifestCatalog,
    DocumentObjectStoreError,
    ManifestCatalogError,
    ManifestNotFoundError,
    ParserConfigError,
    load_pdf_parser_config,
)

from alphalens_worker.parsing.parser import (
    PdfParsingError,
    PyMuPDFDocumentParser,
)
from alphalens_worker.parsing.service import DocumentParsingService
from alphalens_worker.settings import WorkerSettings, get_worker_settings
from alphalens_worker.storage import (
    build_document_ir_store,
    build_document_object_store,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Parse one acquired public PDF into canonical DocumentIR."
    )
    parser.add_argument(
        "--manifest",
        required=True,
        help="Safe filename inside ALPHALENS_MANIFEST_DIRECTORY.",
    )
    return parser


def run_cli(
    arguments: Sequence[str] | None = None,
    *,
    settings: WorkerSettings | None = None,
) -> int:
    parser = build_parser()
    parsed = parser.parse_args(arguments)
    resolved_settings = settings or get_worker_settings()

    try:
        parser_config = load_pdf_parser_config(
            resolved_settings.parser_config_path
        )
        service = DocumentParsingService(
            catalog=DocumentManifestCatalog(
                resolved_settings.manifest_directory
            ),
            source_store=build_document_object_store(resolved_settings),
            document_ir_store=build_document_ir_store(resolved_settings),
            parser=PyMuPDFDocumentParser(parser_config),
            staging_directory=(
                resolved_settings.document_parse_staging_directory
            ),
        )
        result = service.parse(parsed.manifest)
    except (
        DocumentIRIntegrityError,
        DocumentIRStoreError,
        DocumentObjectStoreError,
        ManifestCatalogError,
        ManifestNotFoundError,
        ParserConfigError,
        PdfParsingError,
    ) as error:
        payload = {
            "status": (
                error.parse_status
                if isinstance(error, PdfParsingError)
                else "FAILED"
            ),
            "error": type(error).__name__,
            "message": str(error),
        }
        if isinstance(error, PdfParsingError):
            payload["code"] = error.code
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
        return 1

    print(result.model_dump_json(indent=2))
    return 0


def main() -> None:
    raise SystemExit(run_cli())
