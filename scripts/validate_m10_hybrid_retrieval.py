"""Validate the committed M10 report against frozen labels and upstream IDs."""

import json
import subprocess
from pathlib import Path

from alphalens_core.temporal import load_temporal_corpus
from alphalens_eval import (
    evaluate_case,
    load_foundation_index_report,
    load_gold_dataset,
    load_hybrid_retrieval_config,
    load_hybrid_retrieval_report,
    validate_dataset_temporal_corpus,
    validate_hybrid_retrieval_report_config,
    validate_rrf_case,
)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    config = load_hybrid_retrieval_config(
        root
        / "configs"
        / "retrieval"
        / "hybrid-retrieval-foundation-v1.json"
    )
    report = load_hybrid_retrieval_report(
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
    corpus = load_temporal_corpus(
        root
        / "data"
        / "corpora"
        / "temporal-repurchase-foundation-v1.json"
    )
    index_report = load_foundation_index_report(
        root
        / "data"
        / "corpora"
        / "reports"
        / "qwen-corpus-index-foundation-v1.json"
    )

    validate_hybrid_retrieval_report_config(report, config)
    validate_dataset_temporal_corpus(dataset, corpus=corpus)
    if (
        config.dataset.dataset_fingerprint != dataset.fingerprint
        or config.corpus.corpus_fingerprint != corpus.fingerprint
        or config.index.report_fingerprint != index_report.fingerprint
        or config.index.index_identity != index_report.index_identity
        or config.index.index_name != index_report.index_name
        or config.index.alias_name != index_report.alias_name
        or tuple(case.query.case_id for case in report.cases)
        != tuple(case.case_id for case in dataset.cases)
    ):
        raise ValueError("M10 report or Config conflicts with M7/M9 identities")

    for dataset_case, report_case in zip(
        dataset.cases,
        report.cases,
        strict=True,
    ):
        if (
            report_case.query.raw_query != dataset_case.question
            or report_case.query.filters.company_codes
            != dataset_case.query_filters.company_codes
        ):
            raise ValueError(
                f"M10 QueryBundle drifted for {dataset_case.case_id}"
            )
        for strategy in ("bm25", "dense", "rrf"):
            metrics = getattr(report_case, strategy)
            if evaluate_case(dataset_case, metrics.results) != metrics:
                raise ValueError(
                    f"M10 {strategy} metrics drifted for "
                    f"{dataset_case.case_id}"
                )
        validate_rrf_case(report_case, config=config)

    _verify_git_commit(root, report.experiment_commit)
    print(
        json.dumps(
            {
                "status": "M10_HYBRID_RETRIEVAL_VALID",
                "config_fingerprint": config.fingerprint,
                "report_fingerprint": report.fingerprint,
                "run_id": report.run_id,
                "experiment_commit": report.experiment_commit,
                "case_count": len(report.cases),
                "index_identity": report.index.index_identity,
                "gate_passed": report.gate.passed,
                "recommended_strategy": (
                    report.decision.recommended_strategy
                ),
                "held_out": {
                    strategy.strategy: (
                        strategy.held_out.model_dump(mode="json")
                    )
                    for strategy in report.strategies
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
            f"M10 experiment commit cannot be resolved: {message}"
        )


if __name__ == "__main__":
    main()
