"""Bounded CLI for the frozen M10 Hybrid Retrieval experiment."""

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date

from alphalens_core.documents import DocumentManifestCatalog
from alphalens_core.indexing import (
    ElasticsearchSearchIndexBackend,
    SearchIndexError,
    load_index_config,
)
from alphalens_eval import (
    HybridRetrievalError,
    load_hybrid_retrieval_config,
)

from alphalens_worker.retrieval_eval.service import (
    HybridRetrievalPaths,
    HybridRetrievalRunError,
    HybridRetrievalService,
)
from alphalens_worker.settings import WorkerSettings, get_worker_settings
from alphalens_worker.storage import (
    build_chunk_set_store,
    build_document_ir_store,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run real SmartCN BM25, selected-Qwen Dense retrieval, and "
            "application-layer RRF against the immutable M9 Alias."
        )
    )
    parser.add_argument(
        "--experiment-commit",
        required=True,
        help="Full lowercase Git SHA of the clean pre-run freeze commit.",
    )
    parser.add_argument(
        "--executed-on",
        type=date.fromisoformat,
        required=True,
        help="Deterministic report date in YYYY-MM-DD format.",
    )
    return parser


def run_cli(
    arguments: Sequence[str] | None = None,
    *,
    settings: WorkerSettings | None = None,
) -> int:
    parsed = build_parser().parse_args(arguments)
    resolved = settings or get_worker_settings()
    try:
        config = load_hybrid_retrieval_config(
            resolved.hybrid_retrieval_config_path
        )
        index_config = load_index_config(
            resolved.foundation_index_config_path
        )
        service = HybridRetrievalService(
            paths=HybridRetrievalPaths(
                repository_root=(
                    resolved.embedding_selection_repository_root
                ),
                retrieval_config_path=(
                    resolved.hybrid_retrieval_config_path
                ),
                retrieval_report_path=(
                    resolved.hybrid_retrieval_report_path
                ),
                selection_config_path=(
                    resolved.embedding_selection_config_directory
                    / resolved.embedding_selection_config_file_name
                ),
                selection_report_path=(
                    resolved.embedding_selection_report_path
                ),
                foundation_embedding_config_path=(
                    resolved.foundation_embedding_config_path
                ),
                foundation_embedding_manifest_path=(
                    resolved.foundation_embedding_manifest_path
                ),
                foundation_index_report_path=(
                    resolved.foundation_index_report_path
                ),
                corpus_directory=resolved.temporal_corpus_directory,
                corpus_file_name=(
                    resolved.embedding_selection_corpus_file_name
                ),
                batch_report_path=resolved.temporal_batch_report_path,
                dataset_path=resolved.embedding_selection_dataset_path,
                runtime_root=resolved.embedding_selection_runtime_root,
            ),
            manifest_catalog=DocumentManifestCatalog(
                resolved.manifest_directory
            ),
            document_ir_store=build_document_ir_store(resolved),
            chunk_set_store=build_chunk_set_store(resolved),
            index_config=index_config,
            search_backend=ElasticsearchSearchIndexBackend(
                url=resolved.elasticsearch_url,
                request_timeout_seconds=(
                    index_config.request_timeout_seconds
                ),
            ),
        )
        result = service.run(
            config,
            experiment_commit=parsed.experiment_commit,
            executed_on=parsed.executed_on,
        )
    except (
        HybridRetrievalError,
        HybridRetrievalRunError,
        OSError,
        RuntimeError,
        SearchIndexError,
        ValueError,
    ) as error:
        payload: dict[str, object] = {
            "status": "FAILED",
            "error": type(error).__name__,
            "message": str(error),
        }
        if isinstance(error, HybridRetrievalRunError):
            payload["code"] = error.code
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "status": "COMPLETED",
                "artifact_status": result.status,
                "run_id": result.report.run_id,
                "decision": result.report.decision.status,
                "gate_passed": result.report.gate.passed,
                "recommended_strategy": (
                    result.report.decision.recommended_strategy
                ),
                "production_approved": False,
                "retrieval_quality_claimable": False,
                "output": str(result.output_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def main() -> None:
    raise SystemExit(run_cli())

