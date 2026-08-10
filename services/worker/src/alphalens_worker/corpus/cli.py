"""CLI for one filename-owned temporal-corpus batch."""

import argparse
import json
import sys
from collections.abc import Sequence

from alphalens_core.chunks import ChunkConfigError, load_chunk_config
from alphalens_core.documents import (
    DocumentManifestCatalog,
    ParserConfigError,
    load_pdf_parser_config,
)
from alphalens_core.temporal import (
    TemporalCorpusCatalog,
    TemporalCorpusError,
    canonical_temporal_batch_report_bytes,
)

from alphalens_worker.chunking.service import DocumentChunkingService
from alphalens_worker.corpus.service import (
    TemporalCorpusBatchError,
    TemporalCorpusBatchService,
)
from alphalens_worker.ingestion.service import DocumentIngestionService
from alphalens_worker.ingestion.source import (
    ControlledDocumentDownloader,
    SourcePolicy,
)
from alphalens_worker.parsing.parser import PyMuPDFDocumentParser
from alphalens_worker.parsing.service import DocumentParsingService
from alphalens_worker.settings import WorkerSettings, get_worker_settings
from alphalens_worker.storage import (
    build_chunk_set_store,
    build_document_ir_store,
    build_document_object_store,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Acquire, parse, and Parent-Child chunk one committed temporal "
            "corpus in deterministic order."
        )
    )
    parser.add_argument(
        "--corpus",
        required=True,
        help="Safe filename inside ALPHALENS_TEMPORAL_CORPUS_DIRECTORY.",
    )
    return parser


def run_cli(
    arguments: Sequence[str] | None = None,
    *,
    settings: WorkerSettings | None = None,
) -> int:
    parsed = build_parser().parse_args(arguments)
    resolved_settings = settings or get_worker_settings()

    try:
        corpus = TemporalCorpusCatalog(
            resolved_settings.temporal_corpus_directory
        ).load_corpus(parsed.corpus)
        parser_config = load_pdf_parser_config(
            resolved_settings.parser_config_path
        )
        chunk_config = load_chunk_config(
            resolved_settings.temporal_chunk_config_path
        )
        manifest_catalog = DocumentManifestCatalog(
            resolved_settings.manifest_directory
        )
        document_store = build_document_object_store(resolved_settings)
        document_ir_store = build_document_ir_store(resolved_settings)
        chunk_set_store = build_chunk_set_store(resolved_settings)
        service = TemporalCorpusBatchService(
            manifest_catalog=manifest_catalog,
            document_ir_store=document_ir_store,
            ingestion_service=DocumentIngestionService(
                catalog=manifest_catalog,
                object_store=document_store,
                downloader=ControlledDocumentDownloader(
                    SourcePolicy(
                        allowed_hosts=(
                            resolved_settings.source_allowed_host_set
                        ),
                        max_bytes=(
                            resolved_settings.document_source_max_bytes
                        ),
                        timeout_seconds=(
                            resolved_settings.document_source_timeout_seconds
                        ),
                        max_attempts=(
                            resolved_settings.document_source_max_attempts
                        ),
                    )
                ),
                staging_directory=(
                    resolved_settings.document_staging_directory
                ),
            ),
            parsing_service=DocumentParsingService(
                catalog=manifest_catalog,
                source_store=document_store,
                document_ir_store=document_ir_store,
                parser=PyMuPDFDocumentParser(parser_config),
                staging_directory=(
                    resolved_settings.document_parse_staging_directory
                ),
            ),
            chunking_service=DocumentChunkingService(
                catalog=manifest_catalog,
                document_ir_store=document_ir_store,
                chunk_set_store=chunk_set_store,
                parser_config=parser_config,
                chunk_config=chunk_config,
            ),
            parser_config=parser_config,
            chunk_config=chunk_config,
        )
        report = service.run(corpus)
        output_path = (
            resolved_settings.temporal_batch_report_path.expanduser().resolve()
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(canonical_temporal_batch_report_bytes(report))
    except (
        ChunkConfigError,
        OSError,
        ParserConfigError,
        TemporalCorpusBatchError,
        TemporalCorpusError,
    ) as error:
        payload: dict[str, object] = {
            "status": "FAILED",
            "error": type(error).__name__,
            "message": str(error),
        }
        if isinstance(error, TemporalCorpusBatchError):
            payload.update(
                {
                    "code": error.code,
                    "stage": error.stage,
                    "document_id": error.document_id,
                }
            )
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "status": "COMPLETED",
                "corpus_id": report.corpus_id,
                "corpus_version": report.corpus_version,
                "corpus_fingerprint": report.corpus_fingerprint,
                "report_fingerprint": report.fingerprint,
                "document_count": report.document_count,
                "source_stored_count": sum(
                    document.source_artifact_status == "STORED"
                    for document in report.documents
                ),
                "source_already_present_count": sum(
                    document.source_artifact_status == "ALREADY_PRESENT"
                    for document in report.documents
                ),
                "parse_already_present_count": sum(
                    document.parse_artifact_status == "ALREADY_PRESENT"
                    for document in report.documents
                ),
                "chunk_already_present_count": sum(
                    document.chunk_artifact_status == "ALREADY_PRESENT"
                    for document in report.documents
                ),
                "model_selection_status": report.model_selection_status,
                "output": str(output_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def main() -> None:
    raise SystemExit(run_cli())
