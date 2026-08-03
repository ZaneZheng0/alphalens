"""Bounded CLI for the frozen M11 reranker selection experiment."""

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date

from alphalens_eval import (
    RerankerSelectionError,
    load_reranker_selection_config,
)

from alphalens_worker.reranker_eval.models import (
    RerankerRuntimeError,
)
from alphalens_worker.reranker_eval.runtime import (
    RerankerOptionalDependencyError,
)
from alphalens_worker.reranker_eval.service import (
    RerankerSelectionPaths,
    RerankerSelectionRunError,
    RerankerSelectionService,
)
from alphalens_worker.settings import WorkerSettings, get_worker_settings
from alphalens_worker.storage import build_chunk_set_store


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Prepare or run the pinned M11 BGE/Qwen Cross-Encoder "
            "selection against the immutable M10 RRF pools."
        )
    )
    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )
    prepare = subparsers.add_parser(
        "prepare",
        help="Prepare exact ignored ONNX QInt8 reranker runtimes.",
    )
    prepare.add_argument(
        "--candidate",
        action="append",
        default=[],
        help="Optional approved candidate ID; repeat for multiple.",
    )
    run = subparsers.add_parser(
        "run",
        help="Run the frozen comparison and write the canonical report.",
    )
    run.add_argument(
        "--experiment-commit",
        required=True,
        help="Full lowercase Git SHA of the clean M11 freeze commit.",
    )
    run.add_argument(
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
        config = load_reranker_selection_config(
            resolved.reranker_selection_config_path
        )
        service = RerankerSelectionService(
            paths=RerankerSelectionPaths(
                repository_root=(
                    resolved.embedding_selection_repository_root
                ),
                config_path=resolved.reranker_selection_config_path,
                report_path=resolved.reranker_selection_report_path,
                hybrid_config_path=(
                    resolved.hybrid_retrieval_config_path
                ),
                hybrid_report_path=(
                    resolved.hybrid_retrieval_report_path
                ),
                corpus_path=(
                    resolved.temporal_corpus_directory
                    / resolved.embedding_selection_corpus_file_name
                ),
                batch_report_path=resolved.temporal_batch_report_path,
                dataset_path=resolved.embedding_selection_dataset_path,
                runtime_root=resolved.reranker_selection_runtime_root,
            ),
            chunk_set_store=build_chunk_set_store(resolved),
        )
        if parsed.command == "prepare":
            result = service.prepare(
                config,
                candidate_ids=tuple(parsed.candidate),
            )
            payload: dict[str, object] = {
                "status": "COMPLETED",
                "command": "prepare",
                "config_fingerprint": result.config_fingerprint,
                "candidates": [
                    {
                        "candidate_id": item.candidate_id,
                        "artifact_status": item.status,
                        "runtime_fingerprint": (
                            item.manifest.fingerprint
                        ),
                        "preparation_seconds": (
                            item.preparation_seconds
                        ),
                    }
                    for item in result.candidates
                ],
            }
        else:
            result = service.run(
                config,
                experiment_commit=parsed.experiment_commit,
                executed_on=parsed.executed_on,
            )
            payload = {
                "status": "COMPLETED",
                "command": "run",
                "artifact_status": result.status,
                "run_id": result.report.run_id,
                "decision": result.report.decision.status,
                "selected_candidate_id": (
                    result.report.decision.selected_candidate_id
                ),
                "production_approved": False,
                "retrieval_quality_claimable": False,
                "output": str(result.output_path),
            }
    except (
        OSError,
        RerankerOptionalDependencyError,
        RerankerRuntimeError,
        RerankerSelectionError,
        RerankerSelectionRunError,
        RuntimeError,
        ValueError,
    ) as error:
        payload = {
            "status": "FAILED",
            "error": type(error).__name__,
            "message": str(error),
        }
        if isinstance(error, RerankerSelectionRunError):
            payload["code"] = error.code
        print(
            json.dumps(payload, ensure_ascii=False),
            file=sys.stderr,
        )
        return 1
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def main() -> None:
    raise SystemExit(run_cli())
