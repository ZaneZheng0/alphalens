# ruff: noqa: RUF001
"""Author and verify the frozen M19 correction evaluation artifacts."""

from __future__ import annotations

import argparse
from datetime import date
from decimal import Decimal
from pathlib import Path

from alphalens_core.temporal import (
    VersionStatus,
    load_correction_config,
    load_correction_corpus,
)
from alphalens_eval import (
    CorrectionCorpusVariant,
    CorrectionEvalCase,
    CorrectionEvalDataset,
    CorrectionEvalExpected,
    CorrectionEvalSplit,
    CorrectionExpectedDocumentStatus,
    build_correction_report,
    canonical_correction_dataset_bytes,
    canonical_correction_report_bytes,
)

ROOT = Path(__file__).resolve().parents[1]
CORPUS_PATH = ROOT / "data" / "corpora" / "transunion-correction-foundation-v1.json"
CONFIG_PATH = ROOT / "configs" / "temporal" / "correction-aware-temporal-v1.json"
DATASET_PATH = ROOT / "data" / "eval" / "gold" / "correction-temporal-foundation-v1.json"
REPORT_PATH = ROOT / "data" / "eval" / "runs" / "correction-temporal-foundation-v1.json"

ORIGINAL = "document_transunion_2023_q3_10q_original"
CORRECTION = "document_transunion_2023_q3_10qa_correction"
SUPPLEMENT = "document_transunion_2024_q3_10q_supplement"
GOODWILL = "financials.goodwill_impairment.three_months_ended_2023_09_30"
TOTAL_EXPENSE = (
    "financials.total_operating_expenses.three_months_ended_2023_09_30"
)
OPERATING_LOSS = (
    "financials.operating_income_loss.three_months_ended_2023_09_30"
)
NET_INCOME = (
    "financials.net_income_loss_attributable_to_transunion."
    "three_months_ended_2023_09_30"
)
REVENUE = "financials.revenue.three_months_ended_2023_09_30"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build deterministic M19 correction Eval Dataset and Report."
    )
    parser.add_argument("--write", action="store_true")
    return parser


def main() -> None:
    arguments = build_parser().parse_args()
    corpus = load_correction_corpus(CORPUS_PATH)
    config = load_correction_config(CONFIG_PATH)
    dataset = build_dataset(
        corpus_id=corpus.corpus_id,
        corpus_version=corpus.corpus_version,
        corpus_fingerprint=corpus.fingerprint,
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
    )
    report = build_correction_report(
        dataset,
        corpus=corpus,
        config=config,
        executed_on=date(2026, 8, 5),
    )
    dataset_payload = canonical_correction_dataset_bytes(dataset)
    report_payload = canonical_correction_report_bytes(report)
    if arguments.write:
        DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        DATASET_PATH.write_bytes(dataset_payload)
        REPORT_PATH.write_bytes(report_payload)
        print(f"Wrote {DATASET_PATH}")
        print(f"Wrote {REPORT_PATH}")
    else:
        if DATASET_PATH.read_bytes() != dataset_payload:
            raise SystemExit("Committed M19 correction Dataset drifted")
        if REPORT_PATH.read_bytes() != report_payload:
            raise SystemExit("Committed M19 correction Report drifted")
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
    corpus_id: str,
    corpus_version: str,
    corpus_fingerprint: str,
    config_version: str,
    config_fingerprint: str,
) -> CorrectionEvalDataset:
    cases = (
        case(
            "tru_before_original_no_document",
            "development",
            "截至 2023-10-23，TransUnion Q3 2023 商誉减值是多少？",
            date(2023, 10, 23),
            GOODWILL,
            expected_no_document(),
            tags=("no_document", "future_exclusion"),
        ),
        case(
            "tru_original_goodwill_before_amendment",
            "development",
            "As of 2023-12-31, what goodwill impairment did TransUnion report?",
            date(2023, 12, 31),
            GOODWILL,
            expected_original("495.0", "evidence_tru_original_income_table"),
            tags=("original", "as_of", "future_exclusion"),
        ),
        case(
            "tru_boundary_day_before_amendment",
            "development",
            "截至 2024-01-21，TransUnion Q3 2023 商誉减值的有效值是多少？",
            date(2024, 1, 21),
            GOODWILL,
            expected_original("495.0", "evidence_tru_original_income_table"),
            tags=("boundary", "future_exclusion"),
        ),
        case(
            "tru_correction_effective_date",
            "development",
            "截至 2024-01-22，更正后的 TransUnion Q3 2023 商誉减值是多少？",
            date(2024, 1, 22),
            GOODWILL,
            expected_corrected(
                old="495.0",
                new="414.0",
                adjustment="-81.0",
                old_evidence="evidence_tru_original_income_table",
                new_evidence="evidence_tru_correction_income_table",
            ),
            tags=("boundary", "field_correction", "old_new"),
        ),
        case(
            "tru_corrected_goodwill",
            "development",
            "截至 2024-02-01，TransUnion Q3 2023 goodwill impairment 有效值是多少？",
            date(2024, 2, 1),
            GOODWILL,
            expected_corrected(
                old="495.0",
                new="414.0",
                adjustment="-81.0",
                old_evidence="evidence_tru_original_income_table",
                new_evidence="evidence_tru_correction_income_table",
            ),
            tags=("field_correction", "bilingual", "old_new"),
        ),
        case(
            "tru_corrected_total_operating_expenses",
            "held_out",
            "As of 2024-02-01, what were corrected total operating expenses?",
            date(2024, 2, 1),
            TOTAL_EXPENSE,
            expected_corrected(
                old="1286.0",
                new="1205.0",
                adjustment="-81.0",
                old_evidence="evidence_tru_original_income_table",
                new_evidence="evidence_tru_correction_income_table",
            ),
            tags=("held_out_field", "old_new"),
        ),
        case(
            "tru_corrected_operating_loss",
            "held_out",
            "更正后 TransUnion Q3 2023 的 operating loss 是多少？",
            date(2024, 2, 1),
            OPERATING_LOSS,
            expected_corrected(
                old="-317.3",
                new="-236.3",
                adjustment="81.0",
                old_evidence="evidence_tru_original_income_table",
                new_evidence="evidence_tru_correction_income_table",
            ),
            tags=("held_out_field", "bilingual"),
        ),
        case(
            "tru_corrected_net_income_attributable",
            "held_out",
            "What was restated Q3 2023 net loss attributable to TransUnion?",
            date(2024, 2, 1),
            NET_INCOME,
            expected_corrected(
                old="-399.8",
                new="-318.8",
                adjustment="81.0",
                old_evidence="evidence_tru_original_net_income",
                new_evidence="evidence_tru_correction_net_income",
            ),
            tags=("held_out_field", "old_new"),
        ),
        case(
            "tru_unchanged_revenue_preserved",
            "development",
            "更正发布后，TransUnion Q3 2023 revenue 是否仍可引用原始 10-Q？",
            date(2024, 2, 1),
            REVENUE,
            expected_unchanged_revenue(),
            tags=("unchanged_field", "original_preserved"),
        ),
        case(
            "tru_supplement_confirms_goodwill",
            "held_out",
            "截至 2024-10-25，后续财报确认的 Q3 2023 商誉减值是多少？",
            date(2024, 10, 25),
            GOODWILL,
            expected_supplement(),
            tags=("supplement", "confirmation"),
        ),
        case(
            "tru_conflicting_equal_corrections",
            "adversarial",
            "If two equally effective corrections disagree, which value is adopted?",
            date(2024, 2, 1),
            GOODWILL,
            expected_conflict(),
            variant="CONFLICT",
            tags=("conflict", "no_silent_merge"),
        ),
        case(
            "tru_document_level_replacement_policy",
            "adversarial",
            "How does a whole-document replacement differ from a field correction?",
            date(2024, 2, 1),
            GOODWILL,
            expected_document_supersedes(),
            variant="DOCUMENT_SUPERSEDES",
            tags=("document_level", "supersedes"),
        ),
    )
    return CorrectionEvalDataset(
        schema_version="1.0",
        dataset_id="correction_temporal_foundation",
        dataset_version="correction_temporal_foundation_v1",
        frozen_on=date(2026, 8, 5),
        corpus_id=corpus_id,
        corpus_version=corpus_version,
        corpus_fingerprint=corpus_fingerprint,
        config_version=config_version,
        config_fingerprint=config_fingerprint,
        cases=cases,
        real_company_count=1,
        synthetic_adversarial_variants=True,
        final_test_claimable=False,
        production_approved=False,
        limitations=(
            "The real-source set contains one TransUnion correction chain.",
            "Held-out means unseen accepted fields within the same chain, not company isolation.",
            "Adversarial conflict and supersession variants are deterministic policy fixtures.",
        ),
    )


def case(
    case_id: str,
    split: CorrectionEvalSplit,
    query: str,
    as_of: date,
    field_path: str,
    expected: CorrectionEvalExpected,
    *,
    variant: CorrectionCorpusVariant = "BASE",
    tags: tuple[str, ...],
) -> CorrectionEvalCase:
    return CorrectionEvalCase(
        case_id=case_id,
        split=split,
        query=query,
        as_of=as_of,
        field_path=field_path,
        corpus_variant=variant,
        expected=expected,
        tags=tags,
        annotation_rationale=(
            "Expected values and version states were manually audited against the "
            "official original, amendment, and later filing PDFs."
        ),
    )


def expected_no_document() -> CorrectionEvalExpected:
    return CorrectionEvalExpected(
        status="NO_DOCUMENT",
        old_value=None,
        effective_value=None,
        adjustment=None,
        old_evidence_id=None,
        effective_evidence_id=None,
        available_document_ids=(),
        excluded_future_document_ids=(ORIGINAL, CORRECTION, SUPPLEMENT),
        relation_types_applied=(),
        document_statuses=(),
        conflict_value_count=0,
        field_level_correction_applied=False,
        document_level_supersession_applied=False,
        unchanged_field_preserved=False,
    )


def expected_original(value: str, evidence: str) -> CorrectionEvalExpected:
    return CorrectionEvalExpected(
        status="RESOLVED",
        old_value=Decimal(value),
        effective_value=Decimal(value),
        adjustment=Decimal("0"),
        old_evidence_id=evidence,
        effective_evidence_id=evidence,
        available_document_ids=(ORIGINAL,),
        excluded_future_document_ids=(CORRECTION, SUPPLEMENT),
        relation_types_applied=(),
        document_statuses=(status(ORIGINAL, "APPLICABLE"),),
        conflict_value_count=0,
        field_level_correction_applied=False,
        document_level_supersession_applied=False,
        unchanged_field_preserved=True,
    )


def expected_corrected(
    *,
    old: str,
    new: str,
    adjustment: str,
    old_evidence: str,
    new_evidence: str,
) -> CorrectionEvalExpected:
    return CorrectionEvalExpected(
        status="RESOLVED",
        old_value=Decimal(old),
        effective_value=Decimal(new),
        adjustment=Decimal(adjustment),
        old_evidence_id=old_evidence,
        effective_evidence_id=new_evidence,
        available_document_ids=(ORIGINAL, CORRECTION),
        excluded_future_document_ids=(SUPPLEMENT,),
        relation_types_applied=("CORRECTS",),
        document_statuses=(
            status(ORIGINAL, "PARTIALLY_CORRECTED"),
            status(CORRECTION, "CORRECTION"),
        ),
        conflict_value_count=0,
        field_level_correction_applied=True,
        document_level_supersession_applied=False,
        unchanged_field_preserved=True,
    )


def expected_unchanged_revenue() -> CorrectionEvalExpected:
    return CorrectionEvalExpected(
        status="RESOLVED",
        old_value=Decimal("968.7"),
        effective_value=Decimal("968.7"),
        adjustment=Decimal("0"),
        old_evidence_id="evidence_tru_original_revenue",
        effective_evidence_id="evidence_tru_original_revenue",
        available_document_ids=(ORIGINAL, CORRECTION),
        excluded_future_document_ids=(SUPPLEMENT,),
        relation_types_applied=("CORRECTS",),
        document_statuses=(
            status(ORIGINAL, "PARTIALLY_CORRECTED"),
            status(CORRECTION, "CORRECTION"),
        ),
        conflict_value_count=0,
        field_level_correction_applied=True,
        document_level_supersession_applied=False,
        unchanged_field_preserved=True,
    )


def expected_supplement() -> CorrectionEvalExpected:
    value = expected_corrected(
        old="495.0",
        new="414.0",
        adjustment="-81.0",
        old_evidence="evidence_tru_original_income_table",
        new_evidence="evidence_tru_correction_income_table",
    ).model_dump(mode="python")
    value.update(
        available_document_ids=(ORIGINAL, CORRECTION, SUPPLEMENT),
        excluded_future_document_ids=(),
        relation_types_applied=("CORRECTS", "SUPPLEMENTS"),
        document_statuses=(
            status(ORIGINAL, "PARTIALLY_CORRECTED"),
            status(CORRECTION, "CORRECTION"),
            status(SUPPLEMENT, "APPLICABLE"),
        ),
    )
    return CorrectionEvalExpected.model_validate(value)


def expected_conflict() -> CorrectionEvalExpected:
    value = expected_corrected(
        old="495.0",
        new="414.0",
        adjustment="-81.0",
        old_evidence="evidence_tru_original_income_table",
        new_evidence="evidence_tru_correction_income_table",
    ).model_dump(mode="python")
    value.update(
        status="CONFLICTED",
        effective_value=None,
        adjustment=None,
        effective_evidence_id=None,
        document_statuses=(
            status(ORIGINAL, "CONFLICTED"),
            status(CORRECTION, "CONFLICTED"),
        ),
        conflict_value_count=2,
    )
    return CorrectionEvalExpected.model_validate(value)


def expected_document_supersedes() -> CorrectionEvalExpected:
    value = expected_corrected(
        old="495.0",
        new="414.0",
        adjustment="-81.0",
        old_evidence="evidence_tru_original_income_table",
        new_evidence="evidence_tru_correction_income_table",
    ).model_dump(mode="python")
    value.update(
        relation_types_applied=("SUPERSEDES",),
        document_statuses=(
            status(ORIGINAL, "SUPERSEDED"),
            status(CORRECTION, "CORRECTION"),
        ),
        field_level_correction_applied=False,
        document_level_supersession_applied=True,
    )
    return CorrectionEvalExpected.model_validate(value)


def status(
    document_id: str,
    version_status: VersionStatus,
) -> CorrectionExpectedDocumentStatus:
    return CorrectionExpectedDocumentStatus(
        document_id=document_id,
        version_status=version_status,
    )


if __name__ == "__main__":
    main()
