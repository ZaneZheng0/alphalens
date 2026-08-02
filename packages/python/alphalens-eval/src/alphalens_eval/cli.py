"""CLI for validating and running the non-production retrieval Eval baseline."""

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from alphalens_core.chunks import ChunkSetIntegrityError, parse_chunk_set_bytes
from alphalens_core.documents import (
    DocumentIRIntegrityError,
    parse_document_ir_bytes,
)

from alphalens_eval.models import (
    GoldDatasetError,
    GoldDatasetIntegrityError,
    load_gold_dataset,
)
from alphalens_eval.report import (
    EvalReportError,
    canonical_retrieval_eval_report_bytes,
    run_retrieval_evaluation,
)
from alphalens_eval.retrieval import (
    LexicalConfigError,
    load_lexical_baseline_config,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run the deterministic, non-production lexical retrieval Eval "
            "against exact canonical DocumentIR and ChunkSet artifacts."
        )
    )
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument(
        "--document-ir",
        action="append",
        required=True,
        metavar="DOCUMENT_ID=PATH",
        help="Repeat once per Dataset source document.",
    )
    parser.add_argument(
        "--chunk-set",
        action="append",
        required=True,
        metavar="DOCUMENT_ID=PATH",
        help="Repeat once per Dataset source document.",
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--executed-on",
        type=date.fromisoformat,
        default=date.today(),
        help="ISO date recorded in the report; defaults to today.",
    )
    return parser


def run_cli(arguments: Sequence[str] | None = None) -> int:
    parser = build_parser()
    parsed = parser.parse_args(arguments)
    try:
        dataset = load_gold_dataset(parsed.dataset)
        config = load_lexical_baseline_config(parsed.config)
        document_irs = {
            document_id: parse_document_ir_bytes(path.read_bytes())
            for document_id, path in _parse_artifact_arguments(
                parsed.document_ir,
                label="DocumentIR",
            ).items()
        }
        chunk_sets = {
            document_id: parse_chunk_set_bytes(path.read_bytes())
            for document_id, path in _parse_artifact_arguments(
                parsed.chunk_set,
                label="ChunkSet",
            ).items()
        }
        report = run_retrieval_evaluation(
            dataset,
            document_irs=document_irs,
            chunk_sets=chunk_sets,
            config=config,
            executed_on=parsed.executed_on,
        )
        output_path = parsed.output.expanduser().resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(canonical_retrieval_eval_report_bytes(report))
    except (
        ChunkSetIntegrityError,
        DocumentIRIntegrityError,
        EvalReportError,
        GoldDatasetError,
        GoldDatasetIntegrityError,
        LexicalConfigError,
        OSError,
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

    print(
        json.dumps(
            {
                "status": "COMPLETED",
                "run_id": report.run_id,
                "dataset_fingerprint": report.dataset_fingerprint,
                "retriever_fingerprint": report.retriever.fingerprint,
                "case_count": report.aggregate.case_count,
                "recall_at_5": report.aggregate.recall_at_5,
                "recall_at_10": report.aggregate.recall_at_10,
                "mrr": report.aggregate.mrr,
                "ndcg_at_10": report.aggregate.ndcg_at_10,
                "hard_negative_outrank_rate": (
                    report.aggregate.hard_negative_outrank_rate
                ),
                "retrieval_quality_claimable": False,
                "output": str(output_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def main() -> None:
    raise SystemExit(run_cli())


def _parse_artifact_arguments(
    values: list[str],
    *,
    label: str,
) -> dict[str, Path]:
    artifacts: dict[str, Path] = {}
    for value in values:
        document_id, separator, raw_path = value.partition("=")
        if not separator or not document_id or not raw_path:
            raise ValueError(
                f"{label} argument must use DOCUMENT_ID=PATH."
            )
        if document_id in artifacts:
            raise ValueError(
                f"{label} document ID {document_id!r} was provided twice."
            )
        path = Path(raw_path).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f"{label} path {path} does not exist.")
        artifacts[document_id] = path
    return artifacts
