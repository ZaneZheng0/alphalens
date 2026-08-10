"""Validate the committed M11 report against M10 and stable labels."""

import json
import subprocess
from pathlib import Path

from alphalens_eval import (
    evaluate_case,
    load_gold_dataset,
    load_hybrid_retrieval_config,
    load_hybrid_retrieval_report,
    load_reranker_selection_config,
    load_reranker_selection_report,
    validate_reranker_selection_report_config,
)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    config = load_reranker_selection_config(
        root
        / "configs"
        / "eval"
        / "reranker-selection-onnx-int8-v1.json"
    )
    report = load_reranker_selection_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "reranker-selection-foundation-v1.json"
    )
    hybrid_config = load_hybrid_retrieval_config(
        root
        / "configs"
        / "retrieval"
        / "hybrid-retrieval-foundation-v1.json"
    )
    hybrid_report = load_hybrid_retrieval_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "hybrid-retrieval-foundation-v1.json"
    )
    dataset = load_gold_dataset(
        root
        / "data"
        / "eval"
        / "gold"
        / "temporal-repurchase-heldout-foundation-v1.json"
    )

    validate_reranker_selection_report_config(
        report,
        config,
        hybrid_config=hybrid_config,
        hybrid_report=hybrid_report,
    )
    dataset_by_id = {case.case_id: case for case in dataset.cases}
    hybrid_by_id = {
        case.query.case_id: case for case in hybrid_report.cases
    }
    for candidate in report.candidates:
        for split in (candidate.development, candidate.held_out):
            for case in split.cases:
                case_id = case.metrics.case_id
                dataset_case = dataset_by_id.get(case_id)
                hybrid_case = hybrid_by_id.get(case_id)
                if (
                    dataset_case is None
                    or hybrid_case is None
                    or evaluate_case(
                        dataset_case,
                        case.metrics.results,
                    )
                    != case.metrics
                ):
                    raise ValueError(
                        f"M11 metrics drifted for "
                        f"{candidate.candidate_id}/{case_id}"
                    )
                rrf_by_chunk = {
                    item.chunk_id: item
                    for item in hybrid_case.rrf.results
                }
                for trace in case.traces:
                    source = rrf_by_chunk.get(trace.chunk_id)
                    if (
                        source is None
                        or source.rank != trace.rrf_rank
                        or source.score != trace.rrf_score
                    ):
                        raise ValueError(
                            f"M11 RRF provenance drifted for "
                            f"{candidate.candidate_id}/{trace.chunk_id}"
                        )
    _verify_git_commit(root, report.experiment_commit)
    print(
        json.dumps(
            {
                "status": "M11_RERANKER_SELECTION_VALID",
                "config_fingerprint": config.fingerprint,
                "report_fingerprint": report.fingerprint,
                "run_id": report.run_id,
                "experiment_commit": report.experiment_commit,
                "decision": report.decision.status,
                "selected_candidate_id": (
                    report.decision.selected_candidate_id
                ),
                "candidates": {
                    item.candidate_id: {
                        "runtime_fingerprint": (
                            item.runtime.runtime_fingerprint
                        ),
                        "held_out": item.held_out.metrics.model_dump(
                            mode="json"
                        ),
                        "gate": item.gate.model_dump(mode="json"),
                        "scoring_seconds": (
                            item.observation.scoring_seconds
                        ),
                    }
                    for item in report.candidates
                },
                "production_approved": False,
                "retrieval_quality_claimable": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def _verify_git_commit(root: Path, commit: str) -> None:
    completed = subprocess.run(
        ("git", "-C", str(root), "cat-file", "-e", f"{commit}^{{commit}}"),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip()
        raise ValueError(
            f"M11 experiment commit cannot be resolved: {message}"
        )


if __name__ == "__main__":
    main()
