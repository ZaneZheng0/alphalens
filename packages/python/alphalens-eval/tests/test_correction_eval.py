from __future__ import annotations

from pathlib import Path

import pytest
from alphalens_core.temporal import (
    load_correction_config,
    load_correction_corpus,
)
from alphalens_eval import (
    CorrectionEvalIntegrityError,
    canonical_correction_dataset_bytes,
    canonical_correction_report_bytes,
    evaluate_correction_dataset,
    load_correction_eval_dataset,
    load_correction_eval_report,
    validate_correction_eval_identity,
    validate_correction_eval_report,
)

ROOT = Path(__file__).resolve().parents[4]
CORPUS_PATH = ROOT / "data" / "corpora" / "transunion-correction-foundation-v1.json"
CONFIG_PATH = ROOT / "configs" / "temporal" / "correction-aware-temporal-v1.json"
DATASET_PATH = (
    ROOT / "data" / "eval" / "gold" / "correction-temporal-foundation-v1.json"
)
REPORT_PATH = (
    ROOT / "data" / "eval" / "runs" / "correction-temporal-foundation-v1.json"
)


def test_committed_correction_eval_reproduces_all_declared_metrics() -> None:
    corpus = load_correction_corpus(CORPUS_PATH)
    config = load_correction_config(CONFIG_PATH)
    dataset = load_correction_eval_dataset(DATASET_PATH)
    report = load_correction_eval_report(REPORT_PATH)

    results = evaluate_correction_dataset(dataset, corpus=corpus, config=config)
    validate_correction_eval_report(
        report,
        dataset=dataset,
        corpus=corpus,
        config=config,
    )

    assert len(results) == 12
    assert all(result.passed for result in results)
    assert report.aggregate.case_count == 12
    assert report.aggregate.passed_case_count == 12
    assert report.aggregate.conflict_detection_accuracy == 1
    assert report.aggregate.unchanged_preservation_accuracy == 1
    assert report.aggregate.no_silent_merge_accuracy == 1
    assert report.aggregate.relation_scope_accuracy == 1
    assert report.aggregate.future_leakage_rate == 0
    assert report.answer_model_enabled is False
    assert report.final_test_claimable is False
    assert report.production_approved is False


def test_committed_correction_eval_identities_are_frozen() -> None:
    dataset = load_correction_eval_dataset(DATASET_PATH)
    report = load_correction_eval_report(REPORT_PATH)

    assert canonical_correction_dataset_bytes(dataset) == DATASET_PATH.read_bytes()
    assert canonical_correction_report_bytes(report) == REPORT_PATH.read_bytes()
    assert dataset.fingerprint == (
        "e670a2861ec98aa265e8703eb7b332f3c8e55b7fde6d64f1b65b3935c9bb3ced"
    )
    assert report.fingerprint == (
        "3e0dc5a231da293a184aee32a751c14e8d0bb4b00d0692d5fe1f147d639ad99f"
    )
    assert report.run_id == (
        "fb6546d2e1308912498a18537925dcceb90242e623c0bd9b26e2cf1ce076ba8d"
    )


def test_correction_eval_rejects_identity_drift() -> None:
    corpus = load_correction_corpus(CORPUS_PATH)
    config = load_correction_config(CONFIG_PATH)
    dataset = load_correction_eval_dataset(DATASET_PATH)
    drifted = dataset.model_copy(update={"config_fingerprint": "0" * 64})

    with pytest.raises(CorrectionEvalIntegrityError, match="identities conflict"):
        validate_correction_eval_identity(drifted, corpus=corpus, config=config)


def test_conflict_case_never_adopts_a_value() -> None:
    corpus = load_correction_corpus(CORPUS_PATH)
    config = load_correction_config(CONFIG_PATH)
    dataset = load_correction_eval_dataset(DATASET_PATH)

    result = next(
        value
        for value in evaluate_correction_dataset(
            dataset,
            corpus=corpus,
            config=config,
        )
        if value.case_id == "tru_conflicting_equal_corrections"
    )

    assert result.actual_status == "CONFLICTED"
    assert result.actual_effective_value is None
    assert result.actual_conflict_value_count == 2
    assert result.no_silent_merge_correct is True
    assert result.passed is True
