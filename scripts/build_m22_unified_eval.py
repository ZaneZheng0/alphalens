"""Compose and verify the immutable M22 200-Case Unified Eval report."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import cast

from alphalens_core.final_corpus import (
    FinalCorpusManifest,
    parse_final_corpus_manifest_bytes,
)
from alphalens_eval import (
    FinalGoldDataset,
    FinalRetrievalReport,
    UnifiedAblationResult,
    UnifiedArtifactIdentity,
    aggregate_final_strategy,
    artifact_identity,
    build_unified_eval_report,
    canonical_unified_eval_report_bytes,
    load_final_embedding_manifest,
    load_final_index_report,
    load_final_retrieval_report,
    load_unified_eval_report,
    parse_final_gold_dataset_bytes,
    parse_final_holdback_bytes,
    parse_final_market_calculation_bytes,
    require_release_execution_commit,
)

ROOT = Path(__file__).resolve().parents[1]
CORPUS_PATH = ROOT / "data" / "corpora" / "alphalens-final-corpus-v1.json"
DATASET_PATH = ROOT / "data" / "eval" / "gold" / "alphalens-final-gold-v1.json"
HOLDBACK_PATH = ROOT / "data" / "eval" / "gold" / "alphalens-final-holdback-v1.json"
MARKET_PATH = ROOT / "data" / "market" / "alphalens-final-market-calculations-v1.json"
EMBEDDING_PATH = (
    ROOT / "data" / "corpora" / "reports" / "qwen-embedding-final-corpus-v1.json"
)
INDEX_PATH = ROOT / "data" / "corpora" / "reports" / "qwen-final-corpus-index-v1.json"
FINAL_RETRIEVAL_PATH = ROOT / "data" / "eval" / "runs" / "final-retrieval-v1.json"
ACCEPTANCE_ROOT = ROOT / "data" / "eval" / "runs" / "m22"
OUTPUT_PATH = ROOT / "data" / "eval" / "runs" / "unified-eval-v1.json"

EMBEDDING_SELECTION_PATH = (
    ROOT / "data" / "eval" / "runs" / "embedding-model-selection-foundation-v1.json"
)
RERANKER_PATH = (
    ROOT / "data" / "eval" / "runs" / "reranker-selection-foundation-v1.json"
)
TEMPORAL_PATH = (
    ROOT / "data" / "eval" / "runs" / "temporal-as-of-resolution-foundation-v1.json"
)
AGENT_PATH = ROOT / "data" / "eval" / "runs" / "single-agent-tools-foundation-v1.json"
ANSWER_PATH = (
    ROOT / "data" / "eval" / "runs" / "structured-answer-validation-foundation-v1.json"
)
CORRECTION_PATH = (
    ROOT / "data" / "eval" / "runs" / "correction-temporal-foundation-v1.json"
)
MULTIMODAL_PATH = (
    ROOT / "data" / "eval" / "runs" / "multimodal-evidence-foundation-v1.json"
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build or verify the final AlphaLens Unified Eval report."
    )
    parser.add_argument("--write", action="store_true")
    parser.add_argument(
        "--executed-on",
        help="Execution date in YYYY-MM-DD; defaults to the current local date.",
    )
    return parser


def main() -> None:
    arguments = build_parser().parse_args()
    if arguments.write:
        git_commit = require_release_execution_commit(
            ROOT,
            allowed_dirty_paths={"data/eval/runs/unified-eval-v1.json"},
        )
        executed_on = _execution_date(arguments.executed_on)
    else:
        if not OUTPUT_PATH.is_file():
            raise SystemExit("Committed M22 Unified Eval report is unavailable")
        existing = load_unified_eval_report(OUTPUT_PATH)
        git_commit = existing.git_commit
        executed_on = existing.executed_on
        if (
            arguments.executed_on is not None
            and _execution_date(arguments.executed_on) != executed_on
        ):
            raise SystemExit("Requested execution date conflicts with committed report")
    corpus = parse_final_corpus_manifest_bytes(CORPUS_PATH.read_bytes())
    dataset = parse_final_gold_dataset_bytes(DATASET_PATH.read_bytes())
    holdback = parse_final_holdback_bytes(HOLDBACK_PATH.read_bytes())
    market = parse_final_market_calculation_bytes(MARKET_PATH.read_bytes())
    embedding = load_final_embedding_manifest(EMBEDDING_PATH)
    index = load_final_index_report(INDEX_PATH)
    retrieval_final = load_final_retrieval_report(FINAL_RETRIEVAL_PATH)
    retrieval_acceptance = _load_acceptance_report(retrieval_final)

    if corpus.fingerprint != dataset.corpus_fingerprint:
        raise SystemExit("Unified corpus and Dataset identities drifted")
    if holdback.dataset_fingerprint != dataset.fingerprint:
        raise SystemExit("Unified holdback and Dataset identities drifted")
    if embedding.corpus_fingerprint != corpus.fingerprint:
        raise SystemExit("Unified embedding and corpus identities drifted")
    if index.corpus_fingerprint != corpus.fingerprint:
        raise SystemExit("Unified index and corpus identities drifted")

    artifacts = _artifact_ledger(
        corpus=corpus,
        dataset=dataset,
        holdback_fingerprint=_sha256_file(HOLDBACK_PATH),
        market_fingerprint=market.fingerprint,
        embedding_fingerprint=embedding.fingerprint,
        index_fingerprint=index.fingerprint,
        retrieval_acceptance=retrieval_acceptance,
        retrieval_final=retrieval_final,
    )
    ablations = _ablation_ledger(
        retrieval_final=retrieval_final,
    )
    multimodal_artifact_ids = frozenset(
        anchor.artifact_id
        for document in corpus.documents
        for anchor in document.evidence_anchors
        if anchor.artifact_id is not None
    )
    report = build_unified_eval_report(
        dataset,
        retrieval_acceptance=retrieval_acceptance,
        retrieval_final=retrieval_final,
        market_manifest=market,
        available_multimodal_artifact_ids=multimodal_artifact_ids,
        artifacts=artifacts,
        ablations=ablations,
        executed_on=executed_on,
        git_commit=git_commit,
        limitations=(
            "The final report evaluates frozen Evidence, routing, retrieval, market, "
            "temporal, multimodal, abstention, and security contracts; it does not run "
            "a paid answer model or real VLM.",
            "Retrieval latency is a bounded local CPU and Elasticsearch observation, not "
            "a production SLA.",
            "Deterministically generated final-corpus Cases are source-verified but are "
            "not all manually reviewed.",
            "Production approval remains false and the output is not investment advice.",
        ),
    )
    payload = canonical_unified_eval_report_bytes(report)
    if arguments.write:
        status = _write_immutable(OUTPUT_PATH, payload)
    else:
        if not OUTPUT_PATH.is_file() or OUTPUT_PATH.read_bytes() != payload:
            raise SystemExit("Committed M22 Unified Eval report drifted")
        status = "UNIFIED_EVAL_VERIFIED"
    print(
        json.dumps(
            {
                "status": status,
                "run_id": report.run_id,
                "case_count": len(report.cases),
                "bad_case_count": report.quality.bad_case_count,
                "final_holdback_case_count": len(report.final_holdback_case_ids),
                "artifact_count": len(report.artifacts),
                "ablation_count": len(report.ablations),
                "production_approved": False,
                "output": str(OUTPUT_PATH),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def _load_acceptance_report(final_report: FinalRetrievalReport) -> FinalRetrievalReport:
    reports_by_run: dict[str, FinalRetrievalReport] = {}
    for path in sorted(ACCEPTANCE_ROOT.glob("final-retrieval-acceptance-*.json")):
        report = load_final_retrieval_report(path)
        if (
            report.run_scope == "acceptance"
            and report.git_commit == final_report.git_commit
            and report.config_fingerprint == final_report.config_fingerprint
            and report.corpus_fingerprint == final_report.corpus_fingerprint
            and report.dataset_fingerprint == final_report.dataset_fingerprint
        ):
            reports_by_run[report.run_id] = report
    if len(reports_by_run) != 1:
        raise SystemExit(
            "Expected one unique acceptance retrieval report bound to the final run"
        )
    return next(iter(reports_by_run.values()))


def _artifact_ledger(
    *,
    corpus: FinalCorpusManifest,
    dataset: FinalGoldDataset,
    holdback_fingerprint: str,
    market_fingerprint: str,
    embedding_fingerprint: str,
    index_fingerprint: str,
    retrieval_acceptance: FinalRetrievalReport,
    retrieval_final: FinalRetrievalReport,
) -> tuple[UnifiedArtifactIdentity, ...]:
    parser_fingerprint = _composite_fingerprint(
        sorted(
            {
                (
                    value.parser_config_version,
                    value.parser_fingerprint,
                    value.parser_name,
                    value.parser_version,
                )
                for value in corpus.documents
            }
        )
    )
    chunk_fingerprint = _composite_fingerprint(
        sorted(
            {
                (value.chunk_config_version, value.chunk_config_fingerprint)
                for value in corpus.documents
            }
        )
    )
    return (
        artifact_identity("parser_identity_set", "final-corpus-parser-set-v1", parser_fingerprint),
        artifact_identity("chunk_config_set", "final-corpus-chunk-set-v1", chunk_fingerprint),
        artifact_identity("final_corpus", corpus.corpus_version, corpus.fingerprint),
        artifact_identity("final_dataset", dataset.dataset_version, dataset.fingerprint),
        artifact_identity("final_holdback", "alphalens_final_holdback_v1", holdback_fingerprint),
        artifact_identity(
            "final_market",
            "alphalens_final_market_calculations_v1",
            market_fingerprint,
        ),
        artifact_identity(
            "final_embedding",
            "qwen_embedding_final_corpus_v1",
            embedding_fingerprint,
        ),
        artifact_identity("final_index", "qwen_final_corpus_index_v1", index_fingerprint),
        artifact_identity(
            "retrieval_acceptance",
            retrieval_acceptance.report_version,
            _sha256_bytes(_canonical_json_bytes(retrieval_acceptance.model_dump(mode="json"))),
        ),
        artifact_identity(
            "retrieval_final",
            retrieval_final.report_version,
            _sha256_bytes(_canonical_json_bytes(retrieval_final.model_dump(mode="json"))),
        ),
        _file_artifact(
            "embedding_selection",
            "embedding_model_selection_foundation_v1",
            EMBEDDING_SELECTION_PATH,
        ),
        _file_artifact("reranker_selection", "reranker_selection_foundation_v1", RERANKER_PATH),
        _file_artifact(
            "temporal_resolution",
            "temporal_as_of_resolution_foundation_v1",
            TEMPORAL_PATH,
        ),
        _file_artifact("single_agent_tools", "single_agent_tools_foundation_v1", AGENT_PATH),
        _file_artifact(
            "structured_answer_validation",
            "structured_answer_validation_foundation_v1",
            ANSWER_PATH,
        ),
        _file_artifact("correction_temporal", "correction_temporal_foundation_v1", CORRECTION_PATH),
        _file_artifact("multimodal_evidence", "multimodal_evidence_foundation_v1", MULTIMODAL_PATH),
    )


def _ablation_ledger(
    *,
    retrieval_final: FinalRetrievalReport,
) -> tuple[UnifiedAblationResult, ...]:
    retrieval_cases = retrieval_final.cases
    bm25 = aggregate_final_strategy(retrieval_cases, strategy="bm25", split="all")
    dense = aggregate_final_strategy(retrieval_cases, strategy="dense", split="all")
    rrf = aggregate_final_strategy(retrieval_cases, strategy="rrf", split="all")
    embedding = _read_json(EMBEDDING_SELECTION_PATH)
    reranker = _read_json(RERANKER_PATH)
    answer = _read_json(ANSWER_PATH)
    multimodal = _read_json(MULTIMODAL_PATH)
    embedding_decision = _mapping(embedding, "decision")
    reranker_decision = _mapping(reranker, "decision")
    answer_aggregate = _mapping(answer, "aggregate")
    multimodal_aggregate = _mapping(multimodal, "aggregate")
    return (
        UnifiedAblationResult(
            ablation_id="final_retrieval_bm25_dense_rrf",
            component="retrieval_strategy",
            scope="159 Evidence-bearing final-corpus Cases",
            variant="rrf_k60",
            metric_name="evidence_recall_at_10",
            metric_value=rrf.evidence_recall_at_10,
            decision="SELECTED",
            evidence=(
                f"BM25={bm25.evidence_recall_at_10:.6f}; "
                f"Dense={dense.evidence_recall_at_10:.6f}; "
                f"RRF={rrf.evidence_recall_at_10:.6f}; final policy retains RRF."
            ),
        ),
        UnifiedAblationResult(
            ablation_id="foundation_reranker_gate",
            component="reranker",
            scope="M11 frozen 16-Case foundation candidate pool",
            variant="rrf_without_cross_encoder",
            metric_name="strict_ndcg_non_regression_gate",
            metric_value=None,
            decision="REJECTED",
            evidence=(
                f"{reranker_decision.get('status')}; selected="
                f"{reranker_decision.get('selected_candidate_id')}; RRF fallback retained."
            ),
        ),
        UnifiedAblationResult(
            ablation_id="final_context_parent_neighbor",
            component="context",
            scope="Final runtime policy; no final-corpus Child-only counterfactual run",
            variant="parent_neighbor_context",
            metric_name="direct_final_comparison",
            metric_value=None,
            decision="NOT_COMPARABLE",
            evidence=(
                "Parent/neighbor expansion remains the bounded product context policy; no "
                "fabricated final-corpus uplift is reported."
            ),
        ),
        UnifiedAblationResult(
            ablation_id="final_parent_child_chunking",
            component="chunking",
            scope="123-document final corpus",
            variant="structure_aware_parent_child",
            metric_name="stable_evidence_coverage",
            metric_value=1,
            decision="RETAINED",
            evidence=(
                "All final stable Evidence anchors are covered by immutable Child contexts; "
                "fixed, semantic-only, and character-only alternatives were not rerun as a "
                "final holdback tuning experiment."
            ),
        ),
        UnifiedAblationResult(
            ablation_id="foundation_embedding_selection",
            component="embedding",
            scope="M8 company-held-out foundation selection",
            variant=str(embedding_decision.get("selected_candidate_id")),
            metric_name="pre_registered_selection_gate",
            metric_value=None,
            decision="SELECTED",
            evidence=(
                f"{embedding_decision.get('status')}; the selected pinned Qwen runtime was "
                "reused without retuning on the final holdback."
            ),
        ),
        UnifiedAblationResult(
            ablation_id="answer_provider_contract",
            component="answer_provider",
            scope="M15 deterministic validation fixtures",
            variant="deterministic_offline_template_v1",
            metric_name="outcome_accuracy",
            metric_value=_number(answer_aggregate, "outcome_accuracy"),
            decision="RETAINED",
            evidence=(
                "Retained only as a deterministic contract provider; no paid answer-model "
                "quality or cost claim is made."
            ),
        ),
        UnifiedAblationResult(
            ablation_id="selective_multimodal_routing",
            component="multimodal_routing",
            scope="M20 12-Case routing and numeric validation fixture",
            variant="text_first_single_page_single_call",
            metric_name="status_accuracy",
            metric_value=_number(multimodal_aggregate, "status_accuracy"),
            decision="RETAINED",
            evidence=(
                "Text-first routing, one-page/one-call budget, exact Cell validation, and "
                "failure abstention passed the frozen M20 fixture; real VLM remains disabled."
            ),
        ),
    )


def _file_artifact(
    artifact: str,
    version: str,
    path: Path,
) -> UnifiedArtifactIdentity:
    return artifact_identity(artifact, version, _sha256_file(path))


def _read_json(path: Path) -> Mapping[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise SystemExit(f"Expected a JSON object at {path}")
    return cast(Mapping[str, object], value)


def _mapping(value: Mapping[str, object], key: str) -> Mapping[str, object]:
    nested = value.get(key)
    if not isinstance(nested, dict):
        raise SystemExit(f"Expected object field {key}")
    return cast(Mapping[str, object], nested)


def _number(value: Mapping[str, object], key: str) -> float:
    nested = value.get(key)
    if not isinstance(nested, (int, float)) or isinstance(nested, bool):
        raise SystemExit(f"Expected numeric field {key}")
    return float(nested)


def _composite_fingerprint(values: Sequence[object]) -> str:
    return _sha256_bytes(_canonical_json_bytes(values))


def _canonical_json_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode()


def _sha256_file(path: Path) -> str:
    if not path.is_file():
        raise SystemExit(f"Required artifact is unavailable: {path}")
    return _sha256_bytes(path.read_bytes())


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _execution_date(value: str | None) -> date:
    if value is None:
        return date.today()
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise SystemExit("--executed-on must use YYYY-MM-DD") from error


def _write_immutable(path: Path, payload: bytes) -> str:
    if path.is_file():
        if path.read_bytes() != payload:
            raise SystemExit(f"Existing immutable report conflicts at {path}")
        return "UNIFIED_EVAL_VERIFIED"
    if path.exists():
        raise SystemExit(f"Unified Eval output is not a regular file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("xb") as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)
    return "UNIFIED_EVAL_WRITTEN"


if __name__ == "__main__":
    main()
