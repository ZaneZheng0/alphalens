"""Run M22 real-index retrieval evaluation over the frozen final Dataset."""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import date
from pathlib import Path

from alphalens_core.indexing import ElasticsearchSearchIndexBackend, load_index_config
from alphalens_eval import load_final_retrieval_config
from alphalens_worker.final_retrieval import FinalRetrievalPaths, FinalRetrievalService

_ROOT = Path(__file__).resolve().parents[1]


def _git_head() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _output_path(*, scope: str, git_commit: str, config_fingerprint: str) -> Path:
    suffix = f"{git_commit[:12]}-{config_fingerprint[:12]}"
    if scope == "smoke":
        return _ROOT / ".tmp" / f"m22-final-retrieval-smoke-{suffix}.json"
    if scope == "acceptance":
        return (
            _ROOT
            / "data"
            / "eval"
            / "runs"
            / "m22"
            / f"final-retrieval-acceptance-{suffix}.json"
        )
    return _ROOT / "data" / "eval" / "runs" / "final-retrieval-v1.json"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--scope",
        choices=("smoke", "acceptance", "final"),
        default="smoke",
    )
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--executed-on", default="2026-08-05")
    parser.add_argument("--thresholds-frozen-before-final", action="store_true")
    arguments = parser.parse_args()
    if arguments.scope == "final" and not arguments.thresholds_frozen_before_final:
        parser.error("--scope final requires --thresholds-frozen-before-final")
    if arguments.scope != "final" and arguments.thresholds_frozen_before_final:
        parser.error("threshold freeze flag is reserved for the final holdback run")

    config_path = _ROOT / "configs" / "retrieval" / "final-retrieval-v1.json"
    config = load_final_retrieval_config(config_path)
    git_commit = _git_head()
    index_config = load_index_config(
        _ROOT / "configs" / "indexing" / "elasticsearch-final-corpus-v1.json"
    )
    output_path = _output_path(
        scope=arguments.scope,
        git_commit=git_commit,
        config_fingerprint=config.fingerprint,
    )
    service = FinalRetrievalService(
        paths=FinalRetrievalPaths(
            repository_root=_ROOT,
            retrieval_config_path=config_path,
            output_path=output_path,
            selection_config_path=(
                _ROOT
                / "configs"
                / "eval"
                / "embedding-model-selection-onnx-int8-v1.json"
            ),
            selection_report_path=(
                _ROOT
                / "data"
                / "eval"
                / "runs"
                / "embedding-model-selection-foundation-v1.json"
            ),
            foundation_embedding_config_path=(
                _ROOT
                / "configs"
                / "embedding"
                / "qwen3-embedding-0.6b-foundation-v1.json"
            ),
            final_embedding_config_path=(
                _ROOT
                / "configs"
                / "embedding"
                / "qwen3-embedding-0.6b-final-corpus-v1.json"
            ),
            final_embedding_manifest_path=(
                _ROOT
                / "data"
                / "corpora"
                / "reports"
                / "qwen-embedding-final-corpus-v1.json"
            ),
            final_index_report_path=(
                _ROOT
                / "data"
                / "corpora"
                / "reports"
                / "qwen-final-corpus-index-v1.json"
            ),
            final_corpus_path=(
                _ROOT / "data" / "corpora" / "alphalens-final-corpus-v1.json"
            ),
            final_dataset_path=(
                _ROOT / "data" / "eval" / "gold" / "alphalens-final-gold-v1.json"
            ),
            final_holdback_path=(
                _ROOT
                / "data"
                / "eval"
                / "gold"
                / "alphalens-final-holdback-v1.json"
            ),
            runtime_root=_ROOT / "data" / "raw" / "model-runtime",
            raw_root=_ROOT / "data" / "raw",
        ),
        index_config=index_config,
        search_backend=ElasticsearchSearchIndexBackend(
            url="http://127.0.0.1:9200",
            request_timeout_seconds=index_config.request_timeout_seconds,
        ),
    )
    result = service.run(
        config,
        scope=arguments.scope,
        git_commit=git_commit,
        executed_on=date.fromisoformat(arguments.executed_on),
        thresholds_frozen_before_final=arguments.thresholds_frozen_before_final,
        write=arguments.write,
    )
    print(
        json.dumps(
            {
                "status": result.status,
                "scope": result.report.run_scope,
                "run_id": result.report.run_id,
                "case_count": len(result.report.cases),
                "final_holdback_executed": result.report.final_holdback_executed,
                "quality_gate_passed": result.report.quality_gate.passed,
                "quality_gate_failures": result.report.quality_gate.failure_codes,
                "output": str(result.output_path),
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
