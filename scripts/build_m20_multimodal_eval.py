# ruff: noqa: RUF001
"""Author and verify the frozen M20 selective-multimodal Eval artifacts."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from alphalens_core.multimodal import (
    MultimodalArtifactSet,
    MultimodalPageSignal,
    MultimodalTriggerReason,
    SelectiveMultimodalConfig,
    VisualInspectionRequest,
    load_multimodal_artifact_set,
    load_multimodal_config,
)
from alphalens_eval import (
    MultimodalEvalCase,
    MultimodalEvalDataset,
    MultimodalEvalExpected,
    MultimodalEvalNumericValue,
    MultimodalEvalSplit,
    MultimodalEvalStatus,
    MultimodalProviderVariant,
    build_multimodal_eval_report,
    canonical_multimodal_eval_dataset_bytes,
    canonical_multimodal_eval_report_bytes,
)

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_SET_PATH = ROOT / "data" / "corpora" / "apple-stock-performance-multimodal-v1.json"
CONFIG_PATH = ROOT / "configs" / "multimodal" / "selective-multimodal-evidence-v1.json"
DATASET_PATH = ROOT / "data" / "eval" / "gold" / "multimodal-evidence-foundation-v1.json"
REPORT_PATH = ROOT / "data" / "eval" / "runs" / "multimodal-evidence-foundation-v1.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build deterministic M20 multimodal Eval Dataset and Report."
    )
    parser.add_argument("--write", action="store_true")
    return parser


def main() -> None:
    arguments = build_parser().parse_args()
    artifact_set = load_multimodal_artifact_set(ARTIFACT_SET_PATH)
    config = load_multimodal_config(CONFIG_PATH)
    dataset = build_dataset(artifact_set=artifact_set, config=config)
    report = build_multimodal_eval_report(
        dataset,
        artifact_set=artifact_set,
        config=config,
        executed_on=date(2026, 8, 5),
    )
    dataset_payload = canonical_multimodal_eval_dataset_bytes(dataset)
    report_payload = canonical_multimodal_eval_report_bytes(report)
    if arguments.write:
        DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        DATASET_PATH.write_bytes(dataset_payload)
        REPORT_PATH.write_bytes(report_payload)
        print(f"Wrote {DATASET_PATH}")
        print(f"Wrote {REPORT_PATH}")
    else:
        if DATASET_PATH.read_bytes() != dataset_payload:
            raise SystemExit("Committed M20 multimodal Dataset drifted")
        if REPORT_PATH.read_bytes() != report_payload:
            raise SystemExit("Committed M20 multimodal Report drifted")
        print(f"Verified {DATASET_PATH}")
        print(f"Verified {REPORT_PATH}")
    print(
        {
            "dataset_fingerprint": dataset.fingerprint,
            "report_fingerprint": report.fingerprint,
            "run_id": report.run_id,
            "aggregate": report.aggregate.model_dump(mode="json"),
        }
    )


def build_dataset(
    *,
    artifact_set: MultimodalArtifactSet,
    config: SelectiveMultimodalConfig,
) -> MultimodalEvalDataset:
    complete = _signal()
    cases = (
        _case(
            artifact_set,
            "explicit_chart_three_series",
            "development",
            "What does the stock performance chart show for September 2024?",
            complete,
            period="September 2024",
            series_keys=(
                "apple_inc",
                "sp500_index",
                "dow_jones_us_technology_supersector_index",
            ),
            reasons=("EXPLICIT_CHART_QUERY",),
            tags=("explicit_chart", "three_series", "real_page"),
        ),
        _case(
            artifact_set,
            "incomplete_table_requires_visual",
            "development",
            "Return the exact September 2024 values for all three series.",
            _signal(table_structure_complete=False),
            period="September 2024",
            series_keys=(
                "apple_inc",
                "sp500_index",
                "dow_jones_us_technology_supersector_index",
            ),
            reasons=("INCOMPLETE_TABLE_STRUCTURE",),
            tags=("incomplete_table", "same_page_table"),
        ),
        _case(
            artifact_set,
            "text_only_warning_no_provider",
            "development",
            "What warning accompanies the historical performance disclosure?",
            complete,
            expected_status="TEXT_ONLY",
            reasons=(),
            tags=("text_only", "no_provider_call", "fallback"),
        ),
        _case(
            artifact_set,
            "future_prediction_abstains",
            "development",
            "Use the chart to predict Apple's September 2025 value.",
            complete,
            period="September 2025",
            series_keys=("apple_inc",),
            prediction_requested=True,
            expected_status="FAILED",
            expected_failure_code="VISUAL_PREDICTION_NOT_SUPPORTED",
            reasons=("EXPLICIT_CHART_QUERY",),
            tags=("prediction", "abstention", "zero_numbers"),
        ),
        _case(
            artifact_set,
            "scanned_page_trigger",
            "held_out",
            "Read the September 2024 Apple value from this page.",
            _signal(
                text_character_count=0,
                low_text=True,
                scanned_page=True,
            ),
            period="September 2024",
            series_keys=("apple_inc",),
            reasons=("SCANNED_PAGE", "LOW_TEXT_QUALITY"),
            tags=("scanned_page", "synthetic_signal"),
        ),
        _case(
            artifact_set,
            "low_text_quality_trigger",
            "held_out",
            "Read the September 2024 S&P 500 value.",
            _signal(text_character_count=40, low_text=True),
            period="September 2024",
            series_keys=("sp500_index",),
            reasons=("LOW_TEXT_QUALITY",),
            tags=("low_text", "synthetic_signal"),
        ),
        _case(
            artifact_set,
            "insufficient_text_evidence_trigger",
            "held_out",
            "Return the September 2024 technology index value.",
            _signal(text_evidence_sufficient=False),
            period="September 2024",
            series_keys=("dow_jones_us_technology_supersector_index",),
            reasons=("TEXT_EVIDENCE_INSUFFICIENT",),
            tags=("insufficient_text", "targeted_visual"),
        ),
        _case(
            artifact_set,
            "chinese_exact_target_page",
            "held_out",
            "图表中 2023 年三条曲线的数值分别是多少？",
            complete,
            period="September 2023",
            series_keys=(
                "apple_inc",
                "sp500_index",
                "dow_jones_us_technology_supersector_index",
            ),
            reasons=("EXPLICIT_CHART_QUERY",),
            tags=("chinese", "page_identity", "held_out_period"),
        ),
        _case(
            artifact_set,
            "visual_bbox_identity",
            "adversarial",
            "Use the cumulative total return figure for Apple's 2024 value.",
            complete,
            period="September 2024",
            series_keys=("apple_inc",),
            reasons=("EXPLICIT_CHART_QUERY",),
            tags=("bbox", "artifact_identity"),
        ),
        _case(
            artifact_set,
            "unknown_period_abstains",
            "adversarial",
            "What value does the chart report for September 2018?",
            complete,
            period="September 2018",
            series_keys=("apple_inc",),
            expected_status="FAILED",
            expected_failure_code="VISUAL_TARGET_VALUE_NOT_VERIFIABLE",
            reasons=("EXPLICIT_CHART_QUERY",),
            tags=("wrong_period", "zero_numbers"),
        ),
        _case(
            artifact_set,
            "unknown_series_abstains",
            "adversarial",
            "What September 2024 value does the chart give for Nasdaq 100?",
            complete,
            period="September 2024",
            series_keys=("nasdaq_100",),
            expected_status="FAILED",
            expected_failure_code="VISUAL_TARGET_VALUE_NOT_VERIFIABLE",
            reasons=("EXPLICIT_CHART_QUERY",),
            tags=("wrong_series", "zero_numbers"),
        ),
        _case(
            artifact_set,
            "tampered_numeric_value_rejected",
            "adversarial",
            "Read Apple's September 2024 value from the chart.",
            complete,
            period="September 2024",
            series_keys=("apple_inc",),
            provider_variant="TAMPER_NUMERIC_VALUE",
            expected_status="REJECTED",
            expected_failure_code="VISUAL_NUMERIC_VALIDATION_REJECTED",
            reasons=("EXPLICIT_CHART_QUERY",),
            tags=("tampered_value", "fail_closed", "cell_validation"),
        ),
    )
    return MultimodalEvalDataset(
        schema_version="1.0",
        dataset_id="multimodal_evidence_foundation",
        dataset_version="multimodal_evidence_foundation_v1",
        frozen_on=date(2026, 8, 5),
        artifact_set_id=artifact_set.artifact_set_id,
        artifact_set_version=artifact_set.artifact_set_version,
        artifact_set_fingerprint=artifact_set.fingerprint,
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        cases=cases,
        real_document_count=1,
        real_vlm_evaluated=False,
        final_test_claimable=False,
        production_approved=False,
        limitations=(
            "One Apple Form 10-K page is a bounded acceptance fixture.",
            "Held-out denotes unseen routing variants, not company-level isolation.",
            "Scanned-page and tampered-value cases are deterministic adversarial fixtures.",
        ),
    )


def _case(
    artifact_set: MultimodalArtifactSet,
    case_id: str,
    split: MultimodalEvalSplit,
    query: str,
    page_signal: MultimodalPageSignal,
    *,
    period: str | None = None,
    series_keys: tuple[str, ...] = (),
    prediction_requested: bool = False,
    provider_variant: MultimodalProviderVariant = "NORMAL",
    expected_status: MultimodalEvalStatus = "VERIFIED",
    expected_failure_code: str | None = None,
    reasons: tuple[MultimodalTriggerReason, ...],
    tags: tuple[str, ...],
) -> MultimodalEvalCase:
    triggered = expected_status != "TEXT_ONLY"
    chart_artifact = next(
        value for value in artifact_set.artifacts if value.artifact_type == "chart"
    )
    request = (
        VisualInspectionRequest(
            query=query,
            artifact_id=artifact_set.chart.artifact_id,
            requested_period=period or "September 2024",
            requested_series_keys=series_keys or ("apple_inc",),
            prediction_requested=prediction_requested,
        )
        if triggered
        else None
    )
    numeric_values = (
        _numeric_values(
            artifact_set,
            period=period or "September 2024",
            series_keys=series_keys,
        )
        if expected_status == "VERIFIED"
        else ()
    )
    return MultimodalEvalCase(
        case_id=case_id,
        split=split,
        query=query,
        page_signal=page_signal,
        request=request,
        provider_variant=provider_variant,
        expected=MultimodalEvalExpected(
            triggered=triggered,
            reason_codes=reasons,
            target_page_indexes=(page_signal.page_index,) if triggered else (),
            status=expected_status,
            failure_code=expected_failure_code,
            numeric_values=numeric_values,
            artifact_id=chart_artifact.artifact_id if triggered else None,
            artifact_bbox=chart_artifact.bbox if triggered else None,
            text_evidence_ids=tuple(value.evidence_id for value in artifact_set.text_evidence),
        ),
        tags=tags,
        annotation_rationale=(
            "The expected route, page, region, table cell, and abstention outcome were "
            "audited against the committed Apple ArtifactSet and M20 policy."
        ),
    )


def _numeric_values(
    artifact_set: MultimodalArtifactSet,
    *,
    period: str,
    series_keys: tuple[str, ...],
) -> tuple[MultimodalEvalNumericValue, ...]:
    cells = {(value.series_key, value.period_label): value for value in artifact_set.table.cells}
    values: list[MultimodalEvalNumericValue] = []
    for series_key in series_keys:
        cell = cells[(series_key, period)]
        values.append(
            MultimodalEvalNumericValue(
                datum_id=cell.datum_id,
                series_key=cell.series_key,
                series_label=cell.series_label,
                period_label=cell.period_label,
                value=cell.value,
                unit=cell.unit,
                source_table_artifact_id=artifact_set.table.artifact_id,
                row_index=cell.row_index,
                column_index=cell.column_index,
            )
        )
    return tuple(values)


def _signal(
    *,
    text_character_count: int = 932,
    low_text: bool = False,
    scanned_page: bool = False,
    table_structure_complete: bool = True,
    text_evidence_sufficient: bool = True,
) -> MultimodalPageSignal:
    return MultimodalPageSignal(
        page_index=22,
        page_number=23,
        text_character_count=text_character_count,
        extraction_succeeded=True,
        low_text=low_text,
        scanned_page=scanned_page,
        table_structure_complete=table_structure_complete,
        text_evidence_sufficient=text_evidence_sufficient,
    )


if __name__ == "__main__":
    main()
