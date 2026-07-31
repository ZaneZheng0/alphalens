"""CLI entry point for deterministic Parent-Child ChunkSet construction."""

import argparse
import json
import sys
from collections.abc import Sequence

from alphalens_core.chunks import (
    ChunkConfigError,
    ChunkSetIntegrityError,
    ChunkSetStoreError,
    load_chunk_config,
)
from alphalens_core.documents import (
    DocumentIRIntegrityError,
    DocumentIRStoreError,
    DocumentManifestCatalog,
    ManifestCatalogError,
    ManifestNotFoundError,
    ParserConfigError,
    load_pdf_parser_config,
)

from alphalens_worker.chunking.builder import ChunkBuildError
from alphalens_worker.chunking.service import DocumentChunkingService
from alphalens_worker.settings import WorkerSettings, get_worker_settings
from alphalens_worker.storage import (
    build_chunk_set_store,
    build_document_ir_store,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build deterministic Parent-Child chunks from canonical DocumentIR."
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
        service = DocumentChunkingService(
            catalog=DocumentManifestCatalog(resolved_settings.manifest_directory),
            document_ir_store=build_document_ir_store(resolved_settings),
            chunk_set_store=build_chunk_set_store(resolved_settings),
            parser_config=load_pdf_parser_config(resolved_settings.parser_config_path),
            chunk_config=load_chunk_config(resolved_settings.chunk_config_path),
        )
        result = service.chunk(parsed.manifest)
    except (
        ChunkBuildError,
        ChunkConfigError,
        ChunkSetIntegrityError,
        ChunkSetStoreError,
        DocumentIRIntegrityError,
        DocumentIRStoreError,
        ManifestCatalogError,
        ManifestNotFoundError,
        ParserConfigError,
    ) as error:
        payload = {
            "status": "FAILED",
            "error": type(error).__name__,
            "message": str(error),
        }
        if isinstance(error, ChunkBuildError):
            payload["code"] = error.code
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
        return 1

    print(result.model_dump_json(indent=2))
    return 0


def main() -> None:
    raise SystemExit(run_cli())
