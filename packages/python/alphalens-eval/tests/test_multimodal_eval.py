"""Tests for the committed M20 selective-multimodal Eval."""

from pathlib import Path

import pytest
from alphalens_core.multimodal import (
    load_multimodal_artifact_set,
    load_multimodal_config,
)
from alphalens_eval import (
    MultimodalEvalIntegrityError,
    canonical_multimodal_eval_dataset_bytes,
    canonical_multimodal_eval_report_bytes,
    evaluate_multimodal_dataset,
    load_multimodal_eval_dataset,
    load_multimodal_eval_report,
    validate_multimodal_eval_identity,
    validate_multimodal_eval_report,
)

ROOT = Path(__file__).resolve().parents[4]
ARTIFACT_SET_PATH = ROOT / "data" / "corpora" / "apple-stock-performance-multimodal-v1.json"
CONFIG_PATH = ROOT / "configs" / "multimodal" / "selective-multimodal-evidence-v1.json"
DATASET_PATH = ROOT / "data" / "eval" / "gold" / "multimodal-evidence-foundation-v1.json"
REPORT_PATH = ROOT / "data" / "eval" / "runs" / "multimodal-evidence-foundation-v1.json"


def test_committed_multimodal_eval_reproduces_all_metrics() -> None:
    artifact_set = load_multimodal_artifact_set(ARTIFACT_SET_PATH)
    config = load_multimodal_config(CONFIG_PATH)
    dataset = load_multimodal_eval_dataset(DATASET_PATH)
    report = load_multimodal_eval_report(REPORT_PATH)

    results = evaluate_multimodal_dataset(
        dataset,
        artifact_set=artifact_set,
        config=config,
    )
    validate_multimodal_eval_report(
        report,
        dataset=dataset,
        artifact_set=artifact_set,
        config=config,
    )

    assert len(results) == 12
    assert all(result.passed for result in results)
    assert report.aggregate.case_count == 12
    assert report.aggregate.passed_case_count == 12
    assert report.aggregate.trigger_precision == 1
    assert report.aggregate.trigger_recall == 1
    assert report.aggregate.target_page_accuracy == 1
    assert report.aggregate.visual_bbox_accuracy == 1
    assert report.aggregate.numeric_accuracy == 1
    assert report.aggregate.failure_abstention_accuracy == 1
    assert report.aggregate.max_visual_call_compliance == 1
    assert report.real_vlm_enabled is False
    assert report.production_approved is False


def test_committed_multimodal_eval_identities_are_frozen() -> None:
    dataset = load_multimodal_eval_dataset(DATASET_PATH)
    report = load_multimodal_eval_report(REPORT_PATH)

    assert canonical_multimodal_eval_dataset_bytes(dataset) == DATASET_PATH.read_bytes()
    assert canonical_multimodal_eval_report_bytes(report) == REPORT_PATH.read_bytes()
    assert dataset.fingerprint == (
        "6751bb33a5fe56de76d2cf98ec92ce4682bb58e1533cd977e1418e68d77dc7f0"
    )
    assert report.fingerprint == (
        "e848dc89d013adb73bc32a384c76e20698144b500bd1d434a7dfb7a53d49002f"
    )
    assert report.run_id == ("4100c91a1186a61089cb15ba8efda65f99aaae9871e4767e44f529b2b00818e4")


def test_text_only_and_tampered_cases_fail_closed() -> None:
    artifact_set = load_multimodal_artifact_set(ARTIFACT_SET_PATH)
    config = load_multimodal_config(CONFIG_PATH)
    dataset = load_multimodal_eval_dataset(DATASET_PATH)
    results = {
        value.case_id: value
        for value in evaluate_multimodal_dataset(
            dataset,
            artifact_set=artifact_set,
            config=config,
        )
    }

    text_only = results["text_only_warning_no_provider"]
    tampered = results["tampered_numeric_value_rejected"]
    assert text_only.actual_status == "TEXT_ONLY"
    assert text_only.visual_call_count == 0
    assert text_only.actual_numeric_values == ()
    assert tampered.actual_status == "REJECTED"
    assert tampered.validation_rejected is True
    assert tampered.actual_failure_code == "VISUAL_NUMERIC_VALIDATION_REJECTED"
    assert tampered.actual_numeric_values == ()


def test_multimodal_eval_rejects_identity_drift() -> None:
    artifact_set = load_multimodal_artifact_set(ARTIFACT_SET_PATH)
    config = load_multimodal_config(CONFIG_PATH)
    dataset = load_multimodal_eval_dataset(DATASET_PATH)
    drifted = dataset.model_copy(update={"config_fingerprint": "0" * 64})

    with pytest.raises(MultimodalEvalIntegrityError, match="identities conflict"):
        validate_multimodal_eval_identity(
            drifted,
            artifact_set=artifact_set,
            config=config,
        )
