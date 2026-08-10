"""Bounded CLI for the frozen M8 embedding candidate experiment."""

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date

from alphalens_eval.embedding_selection import EmbeddingSelectionError

from alphalens_worker.model_eval.catalog import (
    EmbeddingSelectionConfigCatalog,
)
from alphalens_worker.model_eval.service import (
    EmbeddingModelSelectionService,
    EmbeddingSelectionPaths,
    EmbeddingSelectionRunError,
)
from alphalens_worker.settings import WorkerSettings, get_worker_settings
from alphalens_worker.storage import (
    build_chunk_set_store,
    build_document_ir_store,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=("Prepare or run the pinned M8 ONNX CPU embedding selection.")
    )
    parser.add_argument(
        "--config",
        help=("Safe filename inside ALPHALENS_EMBEDDING_SELECTION_CONFIG_DIRECTORY."),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    prepare = subparsers.add_parser(
        "prepare",
        help="Prepare and verify ignored model runtimes.",
    )
    prepare.add_argument(
        "--candidate",
        action="append",
        default=[],
        help="Optional approved candidate ID; repeat to prepare multiple.",
    )
    run = subparsers.add_parser(
        "run",
        help="Run the complete frozen comparison and write reports.",
    )
    run.add_argument(
        "--experiment-commit",
        required=True,
        help="Full lowercase Git SHA of the pre-held-out freeze commit.",
    )
    run.add_argument(
        "--executed-on",
        type=date.fromisoformat,
        default=date.today(),
        help="ISO execution date recorded in newly created reports.",
    )
    return parser


def run_cli(
    arguments: Sequence[str] | None = None,
    *,
    settings: WorkerSettings | None = None,
) -> int:
    parsed = build_parser().parse_args(arguments)
    resolved_settings = settings or get_worker_settings()
    config_file_name = parsed.config or resolved_settings.embedding_selection_config_file_name
    try:
        config = EmbeddingSelectionConfigCatalog(
            resolved_settings.embedding_selection_config_directory
        ).load_config(config_file_name)
        service = EmbeddingModelSelectionService(
            paths=EmbeddingSelectionPaths(
                corpus_directory=(resolved_settings.temporal_corpus_directory),
                corpus_file_name=(resolved_settings.embedding_selection_corpus_file_name),
                batch_report_path=(resolved_settings.temporal_batch_report_path),
                dataset_path=(resolved_settings.embedding_selection_dataset_path),
                runtime_root=(resolved_settings.embedding_selection_runtime_root),
                vector_cache_root=(resolved_settings.embedding_selection_vector_cache_root),
                lexical_config_path=(resolved_settings.embedding_selection_lexical_config_path),
                lexical_report_path=(resolved_settings.embedding_selection_lexical_report_path),
                selection_report_path=(resolved_settings.embedding_selection_report_path),
                repository_root=(resolved_settings.embedding_selection_repository_root),
            ),
            document_ir_store=build_document_ir_store(resolved_settings),
            chunk_set_store=build_chunk_set_store(resolved_settings),
        )

        def progress(message: str) -> None:
            print(
                f"[M8] {message}",
                file=sys.stderr,
                flush=True,
            )

        if parsed.command == "prepare":
            result = service.prepare(
                config,
                candidate_ids=tuple(parsed.candidate),
                progress=progress,
            )
            payload: dict[str, object] = {
                "status": "COMPLETED",
                "command": "prepare",
                "config_fingerprint": result.config_fingerprint,
                "candidates": [
                    {
                        "candidate_id": candidate.candidate_id,
                        "status": candidate.status,
                        "runtime_fingerprint": (candidate.runtime_fingerprint),
                        "preparation_seconds": (candidate.preparation_seconds),
                    }
                    for candidate in result.candidates
                ],
            }
        else:
            result = service.run(
                config,
                experiment_commit=parsed.experiment_commit,
                executed_on=parsed.executed_on,
                progress=progress,
            )
            payload = {
                "status": "COMPLETED",
                "command": "run",
                "artifact_status": result.status,
                "run_id": result.report.run_id,
                "decision": result.report.decision.status,
                "selected_candidate_id": (result.report.decision.selected_candidate_id),
                "production_approved": False,
                "retrieval_quality_claimable": False,
                "output": str(result.output_path),
            }
    except (
        EmbeddingSelectionError,
        EmbeddingSelectionRunError,
        OSError,
        RuntimeError,
        ValueError,
    ) as error:
        print(
            json.dumps(
                {
                    "status": "FAILED",
                    "error": type(error).__name__,
                    "message": str(error),
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1

    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def main() -> None:
    raise SystemExit(run_cli())
