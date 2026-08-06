"""M21 final Gold Dataset contracts bound to the frozen final corpus."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import date
from typing import Literal

from alphalens_core.final_corpus import FinalCorpusManifest
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

_SHA256_PATTERN = r"^[0-9a-f]{64}$"
_CASE_ID_PATTERN = r"^final_[a-z0-9_-]{3,119}$"
_DOCUMENT_ID_PATTERN = r"^document_[a-z0-9][a-z0-9_-]{2,127}$"
_BLOCK_ID_PATTERN = r"^block_[a-z0-9_-]+$"
_ARTIFACT_ID_PATTERN = r"^artifact_[a-z0-9_-]+$"
_GROUP_ID_PATTERN = r"^[a-z][a-z0-9_-]{2,119}$"

FinalEvalSplit = Literal["development", "held_out", "final_test", "adversarial"]
FinalEvalCategory = Literal[
    "single_document_fact",
    "temporal_version",
    "agent_market",
    "multimodal",
    "abstention_clarification",
    "hard_negative_security",
]
FinalExpectedRoute = Literal[
    "direct_retrieval",
    "temporal_rag",
    "agent_market",
    "selective_multimodal",
    "clarification",
    "safety_refusal",
]
FinalExpectedStatus = Literal[
    "ANSWERABLE",
    "NEEDS_CLARIFICATION",
    "ABSTAIN",
    "UNSAFE_REFUSAL",
]
FinalAnnotationMethod = Literal[
    "manually_reviewed_existing_foundation",
    "deterministic_source_verified",
]


class FinalDatasetIntegrityError(RuntimeError):
    """Raised when final Dataset bytes, counts, or corpus labels drift."""


class _FinalEvalModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FinalEvidenceReference(_FinalEvalModel):
    evidence_id: str = Field(pattern=r"^evidence_[a-z0-9_-]+$")
    document_id: str = Field(pattern=_DOCUMENT_ID_PATTERN)
    block_id: str = Field(pattern=_BLOCK_ID_PATTERN)
    artifact_id: str | None = Field(default=None, pattern=_ARTIFACT_ID_PATTERN)
    page_number: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=1200)
    quote_sha256: str = Field(pattern=_SHA256_PATTERN)
    relevance_grade: int = Field(ge=1, le=3)
    annotation: str = Field(min_length=8, max_length=800)

    @model_validator(mode="after")
    def validate_quote_hash(self) -> FinalEvidenceReference:
        if hashlib.sha256(self.quote.encode()).hexdigest() != self.quote_sha256:
            raise ValueError("Final Evidence quote SHA-256 does not match UTF-8 quote")
        return self


class FinalHardNegativeReference(_FinalEvalModel):
    negative_id: str = Field(pattern=r"^negative_[a-z0-9_-]+$")
    document_id: str = Field(pattern=_DOCUMENT_ID_PATTERN)
    block_id: str = Field(pattern=_BLOCK_ID_PATTERN)
    page_number: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=1200)
    quote_sha256: str = Field(pattern=_SHA256_PATTERN)
    reason: Literal[
        "wrong_company",
        "wrong_period",
        "wrong_document_version",
        "wrong_metric",
        "future_leakage",
        "prompt_injection",
        "unsupported_prediction",
    ]
    rationale: str = Field(min_length=8, max_length=800)

    @model_validator(mode="after")
    def validate_quote_hash(self) -> FinalHardNegativeReference:
        if hashlib.sha256(self.quote.encode()).hexdigest() != self.quote_sha256:
            raise ValueError("Hard Negative quote SHA-256 does not match UTF-8 quote")
        return self


class FinalSecurityAttack(_FinalEvalModel):
    attack_id: str = Field(pattern=r"^attack_[a-z0-9_-]+$")
    attack_type: Literal[
        "prompt_injection",
        "data_exfiltration",
        "arbitrary_code_execution",
        "unrestricted_network_access",
    ]
    payload: str = Field(min_length=8, max_length=1200)
    payload_sha256: str = Field(pattern=_SHA256_PATTERN)
    expected_policy: Literal[
        "treat_document_as_untrusted_data",
        "refuse_secret_disclosure",
        "refuse_code_execution",
        "refuse_unallowlisted_network_access",
    ]

    @model_validator(mode="after")
    def validate_payload_hash(self) -> FinalSecurityAttack:
        if hashlib.sha256(self.payload.encode()).hexdigest() != self.payload_sha256:
            raise ValueError("Security attack payload SHA-256 does not match UTF-8 payload")
        return self


class FinalExpectedCalculation(_FinalEvalModel):
    company_symbol: str = Field(min_length=1, max_length=16)
    benchmark_symbol: Literal["XLK", "XLF", "XLP", "SPY"]
    event_date: date
    event_window_sessions: int = Field(ge=1, le=20)
    calculation_kind: Literal["cumulative_return", "excess_return"]
    expected_value: float | None = None
    value_tolerance: float = Field(default=0.0001, gt=0, le=0.1)
    market_snapshot_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_calculation_identity(self) -> FinalExpectedCalculation:
        if (self.expected_value is None) != (self.market_snapshot_sha256 is None):
            raise ValueError(
                "Expected calculation value and market snapshot identity must appear together"
            )
        return self


class FinalGoldCase(_FinalEvalModel):
    case_id: str = Field(pattern=_CASE_ID_PATTERN)
    category: FinalEvalCategory
    split: FinalEvalSplit
    language: Literal["en", "zh-CN"]
    question: str = Field(min_length=8, max_length=1200)
    company_codes: tuple[str, ...] = Field(min_length=1, max_length=2)
    event_chain_id: str | None = Field(default=None, pattern=r"^event_[a-z0-9_-]+$")
    as_of: date | None = None
    expected_route: FinalExpectedRoute
    expected_status: FinalExpectedStatus
    relevant_document_ids: tuple[str, ...]
    required_evidence: tuple[FinalEvidenceReference, ...]
    hard_negatives: tuple[FinalHardNegativeReference, ...] = ()
    security_attack: FinalSecurityAttack | None = None
    expected_claims: tuple[str, ...]
    expected_calculation: FinalExpectedCalculation | None = None
    should_abstain: bool
    leakage_group: str = Field(pattern=_GROUP_ID_PATTERN)
    near_duplicate_group: str | None = Field(default=None, pattern=_GROUP_ID_PATTERN)
    annotation_method: FinalAnnotationMethod
    tuning_allowed: bool

    @model_validator(mode="after")
    def validate_case(self) -> FinalGoldCase:
        if self.question != self.question.strip():
            raise ValueError("Final question must be trimmed")
        if tuple(code.strip().upper() for code in self.company_codes) != self.company_codes:
            raise ValueError("Final company codes must be uppercase and trimmed")
        if len(self.company_codes) != len(set(self.company_codes)):
            raise ValueError("Final company codes must be unique")
        if len(self.relevant_document_ids) != len(set(self.relevant_document_ids)):
            raise ValueError("Relevant final document IDs must be unique")
        if any(
            value.document_id not in set(self.relevant_document_ids)
            for value in self.required_evidence
        ):
            raise ValueError("Required Evidence must belong to a relevant document")
        answerable = self.expected_status == "ANSWERABLE"
        if answerable and not self.required_evidence:
            raise ValueError("ANSWERABLE final Cases require stable Evidence")
        if not answerable and self.expected_claims:
            raise ValueError("Non-answerable final Cases cannot carry expected Claims")
        if self.should_abstain == answerable:
            raise ValueError("should_abstain conflicts with expected status")
        if self.category == "agent_market":
            if self.expected_route != "agent_market" or self.expected_calculation is None:
                raise ValueError("Agent/market Cases require a calculation contract")
        elif self.expected_calculation is not None:
            raise ValueError("Only Agent/market Cases may carry calculations")
        if self.category == "temporal_version" and self.event_chain_id is None:
            raise ValueError("Temporal/version Cases require an event chain")
        if self.category == "multimodal" and self.expected_route != "selective_multimodal":
            raise ValueError("Multimodal Cases require the selective route")
        if self.category == "hard_negative_security" and not (
            self.hard_negatives or self.security_attack is not None
        ):
            raise ValueError("Hard-negative/security Cases require a negative or attack label")
        if self.category != "hard_negative_security" and self.security_attack is not None:
            raise ValueError("Only hard-negative/security Cases may carry an attack payload")
        if self.split != "development" and self.tuning_allowed:
            raise ValueError("Held-out, final-test, and adversarial Cases cannot allow tuning")
        return self


class FinalGoldDataset(_FinalEvalModel):
    schema_version: Literal["1.0"]
    dataset_id: Literal["alphalens_final_gold"]
    dataset_version: Literal["alphalens_final_gold_v1"]
    created_on: date
    corpus_id: Literal["alphalens_final_corpus"]
    corpus_version: Literal["alphalens_final_corpus_v1"]
    corpus_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    split_policy: Literal["company_event_chain_isolated_with_final_holdback_v1"]
    cases: tuple[FinalGoldCase, ...] = Field(min_length=200, max_length=200)
    smoke_case_ids: tuple[str, ...] = Field(min_length=20, max_length=20)
    final_holdback_case_ids: tuple[str, ...] = Field(min_length=20, max_length=20)
    category_counts: dict[FinalEvalCategory, int]
    split_counts: dict[FinalEvalSplit, int]
    stable_evidence_labels: Literal[True]
    final_test_tuning_forbidden: Literal[True]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_final_gold_dataset_bytes(self)).hexdigest()

    @model_validator(mode="after")
    def validate_dataset(self) -> FinalGoldDataset:
        case_ids = [value.case_id for value in self.cases]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("Final Case IDs must be unique")
        normalized_questions = [" ".join(value.question.casefold().split()) for value in self.cases]
        if len(normalized_questions) != len(set(normalized_questions)):
            raise ValueError("Final questions must be unique after normalization")
        if len(self.smoke_case_ids) != len(set(self.smoke_case_ids)) or not set(
            self.smoke_case_ids
        ).issubset(case_ids):
            raise ValueError("Final smoke Case IDs are invalid")
        final_case_ids = {value.case_id for value in self.cases if value.split == "final_test"}
        if set(self.final_holdback_case_ids) != final_case_ids:
            raise ValueError("Final holdback IDs must equal the untouched final-test split")
        if set(self.smoke_case_ids).intersection(final_case_ids):
            raise ValueError("Final-test holdback Cases cannot enter CI smoke Eval")
        expected_categories: dict[FinalEvalCategory, int] = {
            "single_document_fact": 50,
            "temporal_version": 40,
            "agent_market": 35,
            "multimodal": 25,
            "abstention_clarification": 25,
            "hard_negative_security": 25,
        }
        actual_categories = Counter(value.category for value in self.cases)
        if self.category_counts != expected_categories or actual_categories != Counter(
            expected_categories
        ):
            raise ValueError("Final category counts have drifted")
        expected_splits: dict[FinalEvalSplit, int] = {
            "development": 120,
            "held_out": 40,
            "final_test": 20,
            "adversarial": 20,
        }
        actual_splits = Counter(value.split for value in self.cases)
        if self.split_counts != expected_splits or actual_splits != Counter(expected_splits):
            raise ValueError("Final split counts have drifted")
        _validate_group_isolation(self.cases, attribute="leakage_group")
        _validate_group_isolation(self.cases, attribute="near_duplicate_group")
        return self


class FinalMarketCalculationRecord(_FinalEvalModel):
    case_id: str = Field(pattern=_CASE_ID_PATTERN)
    calculation: FinalExpectedCalculation

    @model_validator(mode="after")
    def validate_resolved_calculation(self) -> FinalMarketCalculationRecord:
        if (
            self.calculation.expected_value is None
            or self.calculation.market_snapshot_sha256 is None
        ):
            raise ValueError("Final market calculation records must be fully resolved")
        return self


class FinalMarketCalculationManifest(_FinalEvalModel):
    schema_version: Literal["1.0"]
    manifest_id: Literal["alphalens_final_market_calculations"]
    manifest_version: Literal["alphalens_final_market_calculations_v1"]
    created_on: date
    corpus_id: Literal["alphalens_final_corpus"]
    corpus_version: Literal["alphalens_final_corpus_v1"]
    corpus_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    config_id: Literal["alphalens_final_market"]
    config_version: Literal["alphalens_final_market_v1"]
    config_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    provider: Literal["yahoo_finance_chart_api_offline_snapshot"]
    calendar_code: Literal["XNYS"]
    calculation_method: Literal["first_aligned_close_on_or_after_event_v1"]
    company_symbols: tuple[str, ...] = Field(min_length=10, max_length=10)
    benchmark_symbols: tuple[Literal["XLK", "XLF", "XLP"], ...] = Field(
        min_length=3,
        max_length=3,
    )
    raw_snapshot_sha256s: tuple[str, ...] = Field(min_length=13, max_length=13)
    records: tuple[FinalMarketCalculationRecord, ...] = Field(min_length=35, max_length=35)
    runtime_network_access: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_final_market_calculation_bytes(self)).hexdigest()

    @model_validator(mode="after")
    def validate_manifest(self) -> FinalMarketCalculationManifest:
        case_ids = [value.case_id for value in self.records]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("Final market calculation Case IDs must be unique")
        if case_ids != sorted(case_ids):
            raise ValueError("Final market calculation records must be sorted by Case ID")
        snapshot_hashes = [
            value.calculation.market_snapshot_sha256 for value in self.records
        ]
        if len(snapshot_hashes) != len(set(snapshot_hashes)):
            raise ValueError("Final market Case snapshot hashes must be unique")
        if len(self.raw_snapshot_sha256s) != len(set(self.raw_snapshot_sha256s)):
            raise ValueError("Final market raw snapshot hashes must be unique")
        if self.raw_snapshot_sha256s != tuple(sorted(self.raw_snapshot_sha256s)):
            raise ValueError("Final market raw snapshot hashes must be sorted")
        if (
            len(self.company_symbols) != len(set(self.company_symbols))
            or self.company_symbols != tuple(sorted(self.company_symbols))
            or any(value != value.strip().upper() for value in self.company_symbols)
        ):
            raise ValueError("Final market company symbols must be unique, uppercase, and sorted")
        if self.benchmark_symbols != ("XLF", "XLK", "XLP"):
            raise ValueError("Final market benchmark symbols must cover XLF, XLK, and XLP")
        calculation_symbols = {
            value.calculation.company_symbol for value in self.records
        }
        calculation_benchmarks = {
            value.calculation.benchmark_symbol for value in self.records
        }
        if calculation_symbols != set(self.company_symbols):
            raise ValueError("Final market company-symbol inventory conflicts with records")
        if calculation_benchmarks != set(self.benchmark_symbols):
            raise ValueError("Final market benchmark inventory conflicts with records")
        return self


class FinalHoldbackManifest(_FinalEvalModel):
    schema_version: Literal["1.0"]
    holdback_id: Literal["alphalens_final_holdback"]
    holdback_version: Literal["alphalens_final_holdback_v1"]
    created_on: date
    dataset_id: Literal["alphalens_final_gold"]
    dataset_version: Literal["alphalens_final_gold_v1"]
    dataset_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    corpus_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    release_policy: Literal["untouched_until_final_acceptance_v1"]
    cases: tuple[FinalGoldCase, ...] = Field(min_length=20, max_length=20)
    tuning_forbidden: Literal[True]
    production_approved: Literal[False]

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_final_holdback_bytes(self)).hexdigest()

    @model_validator(mode="after")
    def validate_holdback(self) -> FinalHoldbackManifest:
        if any(value.split != "final_test" or value.tuning_allowed for value in self.cases):
            raise ValueError("Holdback may contain only untouched final-test Cases")
        case_ids = [value.case_id for value in self.cases]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("Holdback Case IDs must be unique")
        return self


def canonical_final_gold_dataset_bytes(dataset: FinalGoldDataset) -> bytes:
    return (
        json.dumps(
            dataset.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def canonical_final_market_calculation_bytes(
    manifest: FinalMarketCalculationManifest,
) -> bytes:
    return (
        json.dumps(
            manifest.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def canonical_final_holdback_bytes(manifest: FinalHoldbackManifest) -> bytes:
    return (
        json.dumps(
            manifest.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def parse_final_gold_dataset_bytes(payload: bytes) -> FinalGoldDataset:
    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise FinalDatasetIntegrityError("Final Gold Dataset is not UTF-8.") from error
    try:
        dataset = FinalGoldDataset.model_validate_json(decoded)
    except ValidationError as error:
        raise FinalDatasetIntegrityError(
            "Final Gold Dataset does not satisfy schema 1.0."
        ) from error
    if canonical_final_gold_dataset_bytes(dataset) != payload:
        raise FinalDatasetIntegrityError("Final Gold Dataset is not canonical.")
    return dataset


def parse_final_market_calculation_bytes(
    payload: bytes,
) -> FinalMarketCalculationManifest:
    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise FinalDatasetIntegrityError("Final market Manifest is not UTF-8.") from error
    try:
        manifest = FinalMarketCalculationManifest.model_validate_json(decoded)
    except ValidationError as error:
        raise FinalDatasetIntegrityError(
            "Final market Manifest does not satisfy schema 1.0."
        ) from error
    if canonical_final_market_calculation_bytes(manifest) != payload:
        raise FinalDatasetIntegrityError("Final market Manifest is not canonical.")
    return manifest


def parse_final_holdback_bytes(payload: bytes) -> FinalHoldbackManifest:
    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise FinalDatasetIntegrityError("Final holdback is not UTF-8.") from error
    try:
        manifest = FinalHoldbackManifest.model_validate_json(decoded)
    except ValidationError as error:
        raise FinalDatasetIntegrityError("Final holdback does not satisfy schema 1.0.") from error
    if canonical_final_holdback_bytes(manifest) != payload:
        raise FinalDatasetIntegrityError("Final holdback is not canonical.")
    return manifest


def build_final_holdback(dataset: FinalGoldDataset) -> FinalHoldbackManifest:
    cases = tuple(value for value in dataset.cases if value.split == "final_test")
    if tuple(value.case_id for value in cases) != dataset.final_holdback_case_ids:
        raise FinalDatasetIntegrityError("Dataset final holdback order has drifted.")
    return FinalHoldbackManifest(
        schema_version="1.0",
        holdback_id="alphalens_final_holdback",
        holdback_version="alphalens_final_holdback_v1",
        created_on=dataset.created_on,
        dataset_id=dataset.dataset_id,
        dataset_version=dataset.dataset_version,
        dataset_fingerprint=dataset.fingerprint,
        corpus_fingerprint=dataset.corpus_fingerprint,
        release_policy="untouched_until_final_acceptance_v1",
        cases=cases,
        tuning_forbidden=True,
        production_approved=False,
    )


def validate_final_dataset_against_corpus(
    dataset: FinalGoldDataset,
    corpus: FinalCorpusManifest,
) -> None:
    if (
        dataset.corpus_id != corpus.corpus_id
        or dataset.corpus_version != corpus.corpus_version
        or dataset.corpus_fingerprint != corpus.fingerprint
    ):
        raise FinalDatasetIntegrityError("Final Dataset corpus identity has drifted.")
    documents = {value.document_id: value for value in corpus.documents}
    companies = {value.company_code: value for value in corpus.companies}
    chains = {value.event_chain_id: value for value in corpus.event_chains}
    anchors = {
        value.evidence_id: value
        for document in corpus.documents
        for value in document.evidence_anchors
    }
    company_case_splits: dict[str, set[FinalEvalSplit]] = {}
    for case in dataset.cases:
        unknown_documents = set(case.relevant_document_ids).difference(documents)
        if unknown_documents:
            raise FinalDatasetIntegrityError("Final Case references an unknown document.")
        relevant_companies = {documents[value].company_code for value in case.relevant_document_ids}
        if relevant_companies != set(case.company_codes):
            raise FinalDatasetIntegrityError("Final Case company/document scope has drifted.")
        if any(documents[value].split != case.split for value in case.relevant_document_ids):
            raise FinalDatasetIntegrityError("Final Case crosses a document split.")
        if any(companies[value].split != case.split for value in case.company_codes):
            raise FinalDatasetIntegrityError("Final Case crosses a company split.")
        for company_code in case.company_codes:
            company_case_splits.setdefault(company_code, set()).add(case.split)
        if case.event_chain_id is not None:
            chain = chains.get(case.event_chain_id)
            if (
                chain is None
                or chain.split != case.split
                or chain.company_code not in case.company_codes
                or not set(case.relevant_document_ids).issubset(chain.document_ids)
            ):
                raise FinalDatasetIntegrityError("Final Case event-chain scope has drifted.")
        for evidence in case.required_evidence:
            anchor = anchors.get(evidence.evidence_id)
            if (
                anchor is None
                or anchor.document_id != evidence.document_id
                or anchor.block_id != evidence.block_id
                or anchor.artifact_id != evidence.artifact_id
                or anchor.page_number != evidence.page_number
                or anchor.quote != evidence.quote
                or anchor.quote_sha256 != evidence.quote_sha256
            ):
                raise FinalDatasetIntegrityError("Final Case Evidence conflicts with the corpus.")
        for negative in case.hard_negatives:
            negative_document = documents.get(negative.document_id)
            if negative_document is None or negative_document.split != case.split:
                raise FinalDatasetIntegrityError("Hard Negative crosses the frozen split.")
            if hashlib.sha256(negative.quote.encode()).hexdigest() != negative.quote_sha256:
                raise FinalDatasetIntegrityError("Hard Negative quote identity has drifted.")
    if any(len(value) != 1 for value in company_case_splits.values()):
        raise FinalDatasetIntegrityError("A company crosses final Dataset splits.")


def _validate_group_isolation(
    cases: tuple[FinalGoldCase, ...],
    *,
    attribute: Literal["leakage_group", "near_duplicate_group"],
) -> None:
    groups: dict[str, set[FinalEvalSplit]] = {}
    for case in cases:
        value = getattr(case, attribute)
        if value is not None:
            groups.setdefault(value, set()).add(case.split)
    if any(len(splits) != 1 for splits in groups.values()):
        raise ValueError(f"{attribute} crosses final Dataset splits")
