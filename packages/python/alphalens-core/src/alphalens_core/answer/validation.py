"""Fail-closed Citation, Numeric, Temporal, and resolver logic for M15."""

import hashlib
import math
import re
from collections.abc import Iterable
from typing import Literal

from alphalens_core.answer.models import (
    ANSWER_SECTION_ORDER,
    AnswerClaimCandidate,
    AnswerInputPack,
    AnswerPipelineResult,
    AnswerValidationCheck,
    AnswerValidationReport,
    CalculationAnswerEvidence,
    DocumentAnswerEvidence,
    ResearchAnswer,
    ResearchAnswerCandidate,
    ResolvedAnswerCitation,
    StructuredAnswerConfig,
    ValidatedAnswerClaim,
)

_DATE_RE = re.compile(r"(?<!\d)(\d{4}-\d{2}-\d{2})(?!\d)")
_PERCENT_RE = re.compile(r"(?<![\w.])([-+]?\d+(?:\.\d+)?)\s*%")
_CURRENCY_RE = re.compile(
    r"(?<!\w)(?:US\$|\$)\s*\d[\d,]*(?:\.\d+)?"
    r"(?:\s*(?:billion|million|亿美元|十亿美元|百万美元))?",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?![\w.])")


def validate_and_resolve_answer(
    *,
    config: StructuredAnswerConfig,
    input_pack: AnswerInputPack,
    candidate: ResearchAnswerCandidate,
) -> AnswerPipelineResult:
    """Validate a provider candidate and expose output only on full success."""

    checks: list[AnswerValidationCheck] = []
    checks.extend(_schema_checks(config, candidate))
    checks.extend(_citation_checks(config, input_pack, candidate))
    checks.extend(_numeric_checks(config, input_pack, candidate))
    checks.extend(_temporal_checks(input_pack, candidate))
    if any(check.status == "FAIL" for check in checks):
        report = _report(config, input_pack, candidate, checks)
        return AnswerPipelineResult(
            schema_version="1.0",
            accepted=False,
            provider_id=config.provider.provider_id,
            model_called=False,
            runtime_network_access=False,
            unvalidated_answer_delta_emitted=False,
            input_fingerprint=input_pack.fingerprint,
            candidate_fingerprint=candidate.fingerprint,
            validation_report=report,
            answer=None,
            citations=(),
        )
    citations = _resolve_citations(input_pack, candidate)
    checks.extend(
        AnswerValidationCheck(
            validator="resolver",
            code="citation_resolved_server_owned",
            status="PASS",
            message="Citation locator was resolved from trusted Evidence.",
            claim_id=citation.claim_id,
            evidence_id=citation.evidence_id,
        )
        for citation in citations
    )
    report = _report(config, input_pack, candidate, checks)
    citation_by_claim: dict[str, list[ResolvedAnswerCitation]] = {}
    for citation in citations:
        citation_by_claim.setdefault(citation.claim_id, []).append(citation)
    claims = tuple(
        ValidatedAnswerClaim(
            claim_id=claim.claim_id,
            section=claim.section,
            text=claim.text,
            evidence_ids=claim.evidence_ids,
            citation_ids=tuple(
                citation.citation_id
                for citation in citation_by_claim[claim.claim_id]
            ),
            support_status="SUPPORTED",
        )
        for claim in candidate.claims
    )
    answer = ResearchAnswer(
        schema_version="1.0",
        status="ANSWERABLE",
        event_summary=candidate.event_summary,
        core_conclusion=candidate.core_conclusion,
        announcement_reason=candidate.announcement_reason,
        event_window_performance=candidate.event_window_performance,
        current_effective_version=candidate.current_effective_version,
        risks_and_limitations=candidate.risks_and_limitations,
        claims=claims,
        assumptions=input_pack.assumptions,
        conflicts=candidate.conflicts,
    )
    return AnswerPipelineResult(
        schema_version="1.0",
        accepted=True,
        provider_id=config.provider.provider_id,
        model_called=False,
        runtime_network_access=False,
        unvalidated_answer_delta_emitted=False,
        input_fingerprint=input_pack.fingerprint,
        candidate_fingerprint=candidate.fingerprint,
        validation_report=report,
        answer=answer,
        citations=citations,
    )


def _schema_checks(
    config: StructuredAnswerConfig,
    candidate: ResearchAnswerCandidate,
) -> list[AnswerValidationCheck]:
    checks: list[AnswerValidationCheck] = []
    checks.append(
        _check(
            "schema",
            "provider_identity_matches_config",
            candidate.provider_id == config.provider.provider_id,
            "Candidate provider matches the frozen Answer Config.",
        )
    )
    checks.append(
        _check(
            "schema",
            "answer_status_answerable",
            candidate.status == "ANSWERABLE",
            "P0 provider returned an ANSWERABLE candidate.",
        )
    )
    checks.append(
        _check(
            "schema",
            "claim_budget_within_limit",
            len(candidate.claims) <= config.answer_schema.maximum_claims,
            "Candidate Claim count is within the configured budget.",
        )
    )
    section_texts = {
        "event_summary": (candidate.event_summary,),
        "core_conclusion": (candidate.core_conclusion,),
        "announcement_reason": (candidate.announcement_reason,),
        "event_window_performance": (candidate.event_window_performance,),
        "current_effective_version": (candidate.current_effective_version,),
        "risks_and_limitations": candidate.risks_and_limitations,
    }
    for section in ANSWER_SECTION_ORDER:
        claims = tuple(
            claim for claim in candidate.claims if claim.section == section
        )
        expected_texts = section_texts[section]
        checks.append(
            _check(
                "schema",
                f"section_claim_mapping_{section}",
                tuple(claim.text for claim in claims) == expected_texts,
                f"Section {section} is fully represented by Claim text.",
            )
        )
    checks.append(
        _check(
            "schema",
            "limitation_budget_within_limit",
            len(candidate.risks_and_limitations)
            <= config.answer_schema.maximum_limitations,
            "Risk and limitation count is within the configured budget.",
        )
    )
    return checks


def _citation_checks(
    config: StructuredAnswerConfig,
    input_pack: AnswerInputPack,
    candidate: ResearchAnswerCandidate,
) -> list[AnswerValidationCheck]:
    allowed = set(input_pack.allowed_evidence_ids)
    checks: list[AnswerValidationCheck] = []
    for claim in candidate.claims:
        complete = bool(claim.evidence_ids)
        checks.append(
            _check(
                "citation",
                "claim_citation_complete",
                complete,
                "Claim contains at least one Evidence reference.",
                claim=claim,
            )
        )
        within_budget = (
            len(claim.evidence_ids)
            <= config.answer_schema.maximum_evidence_per_claim
        )
        checks.append(
            _check(
                "citation",
                "claim_evidence_budget_within_limit",
                within_budget,
                "Claim Evidence count is within the configured budget.",
                claim=claim,
            )
        )
        for evidence_id in claim.evidence_ids:
            checks.append(
                _check(
                    "citation",
                    "citation_id_allowlisted",
                    evidence_id in allowed,
                    "Claim Evidence ID belongs to the current AnswerInputPack.",
                    claim=claim,
                    evidence_id=evidence_id,
                )
            )
    return checks


def _numeric_checks(
    config: StructuredAnswerConfig,
    input_pack: AnswerInputPack,
    candidate: ResearchAnswerCandidate,
) -> list[AnswerValidationCheck]:
    evidence = _evidence_map(input_pack)
    checks: list[AnswerValidationCheck] = []
    for claim in candidate.claims:
        cited = tuple(
            evidence[item]
            for item in claim.evidence_ids
            if item in evidence
        )
        percent_values = tuple(
            float(match.group(1)) for match in _PERCENT_RE.finditer(claim.text)
        )
        allowed_percentages = tuple(
            round(value * 100, config.validation.percentage_decimal_places)
            for item in cited
            if isinstance(item, CalculationAnswerEvidence)
            for value in (
                item.symbol_return,
                item.benchmark_return,
                item.excess_return,
            )
        )
        percent_valid = all(
            any(
                math.isclose(
                    value,
                    allowed,
                    rel_tol=0,
                    abs_tol=config.validation.percentage_tolerance,
                )
                for allowed in allowed_percentages
            )
            for value in percent_values
        )
        checks.append(
            _check(
                "numeric",
                "claim_percentages_supported",
                percent_valid,
                "Every displayed percentage matches cited Calculation Evidence.",
                claim=claim,
            )
        )
        currency_values = tuple(
            _normalize_currency(match.group(0))
            for match in _CURRENCY_RE.finditer(claim.text)
        )
        allowed_currencies = {
            _normalize_currency(match.group(0))
            for item in cited
            if isinstance(item, DocumentAnswerEvidence)
            for match in _CURRENCY_RE.finditer(item.quote)
        }
        checks.append(
            _check(
                "numeric",
                "claim_currency_values_supported",
                all(value in allowed_currencies for value in currency_values),
                "Every displayed currency value occurs in cited document Evidence.",
                claim=claim,
            )
        )
        stripped = _DATE_RE.sub(" ", claim.text)
        stripped = _PERCENT_RE.sub(" ", stripped)
        stripped = _CURRENCY_RE.sub(" ", stripped)
        numbers = tuple(
            float(match.group(0))
            for match in _NUMBER_RE.finditer(stripped)
        )
        allowed_numbers = _allowed_plain_numbers(cited)
        checks.append(
            _check(
                "numeric",
                "claim_plain_numbers_supported",
                all(
                    any(
                        math.isclose(
                            value,
                            allowed,
                            rel_tol=0,
                            abs_tol=1e-9,
                        )
                        for allowed in allowed_numbers
                    )
                    for value in numbers
                ),
                "Every standalone number is available in cited Evidence.",
                claim=claim,
            )
        )
    return checks


def _temporal_checks(
    input_pack: AnswerInputPack,
    candidate: ResearchAnswerCandidate,
) -> list[AnswerValidationCheck]:
    evidence = _evidence_map(input_pack)
    checks = [
        _check(
            "temporal",
            "document_evidence_not_after_as_of",
            all(
                item.published_date <= input_pack.as_of
                for item in input_pack.document_evidence
            ),
            "All document Evidence was available at the explicit As-Of.",
        ),
        _check(
            "temporal",
            "calculation_window_order_valid",
            all(
                item.baseline_date <= item.publication_date
                < item.event_session_date <= item.end_date
                for item in input_pack.calculation_evidence
            ),
            "Calculation publication and session dates are ordered.",
        ),
    ]
    for claim in candidate.claims:
        cited = tuple(
            evidence[item]
            for item in claim.evidence_ids
            if item in evidence
        )
        allowed_dates = {input_pack.as_of.isoformat()}
        for item in cited:
            if isinstance(item, DocumentAnswerEvidence):
                allowed_dates.add(item.published_date.isoformat())
            else:
                allowed_dates.update(
                    {
                        item.publication_date.isoformat(),
                        item.baseline_date.isoformat(),
                        item.event_session_date.isoformat(),
                        item.end_date.isoformat(),
                    }
                )
        dates = tuple(match.group(1) for match in _DATE_RE.finditer(claim.text))
        checks.append(
            _check(
                "temporal",
                "claim_dates_supported",
                all(value in allowed_dates for value in dates),
                "Every displayed date belongs to cited Evidence or explicit As-Of.",
                claim=claim,
            )
        )
    return checks


def _resolve_citations(
    input_pack: AnswerInputPack,
    candidate: ResearchAnswerCandidate,
) -> tuple[ResolvedAnswerCitation, ...]:
    evidence = _evidence_map(input_pack)
    citations: list[ResolvedAnswerCitation] = []
    for claim in candidate.claims:
        for evidence_id in claim.evidence_ids:
            item = evidence[evidence_id]
            citation_id = _citation_id(
                input_fingerprint=input_pack.fingerprint,
                claim_id=claim.claim_id,
                evidence_id=evidence_id,
            )
            if isinstance(item, DocumentAnswerEvidence):
                span = item.source_spans[0]
                citations.append(
                    ResolvedAnswerCitation(
                        citation_id=citation_id,
                        claim_id=claim.claim_id,
                        evidence_id=evidence_id,
                        evidence_type="document_text",
                        locator_type="pdf_source",
                        document_id=item.document_id,
                        block_id=span.block_id,
                        page_index=span.page_index,
                        page_number=span.page_number,
                        bbox=tuple(source.bbox for source in item.source_spans),
                        quote=item.quote,
                        content_url=item.content_url,
                    )
                )
            else:
                citations.append(
                    ResolvedAnswerCitation(
                        citation_id=citation_id,
                        claim_id=claim.claim_id,
                        evidence_id=evidence_id,
                        evidence_type="calculation",
                        locator_type="calculation_record",
                        quote=(
                            f"{item.symbol} {_percentage(item.symbol_return)}, "
                            f"{item.benchmark} {_percentage(item.benchmark_return)}, "
                            f"excess {_percentage(item.excess_return)}; "
                            f"window {item.event_session_date.isoformat()} to "
                            f"{item.end_date.isoformat()}."
                        ),
                        calculation_method=item.method,
                    )
                )
    return tuple(citations)


def _report(
    config: StructuredAnswerConfig,
    input_pack: AnswerInputPack,
    candidate: ResearchAnswerCandidate,
    checks: Iterable[AnswerValidationCheck],
) -> AnswerValidationReport:
    frozen = tuple(checks)
    failed = tuple(check.code for check in frozen if check.status == "FAIL")
    return AnswerValidationReport(
        schema_version="1.0",
        status="FAIL" if failed else "PASS",
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        input_fingerprint=input_pack.fingerprint,
        candidate_fingerprint=candidate.fingerprint,
        checks=frozen,
        failed_codes=failed,
    )


def _check(
    validator: Literal[
        "schema",
        "citation",
        "numeric",
        "temporal",
        "resolver",
    ],
    code: str,
    passed: bool,
    message: str,
    *,
    claim: AnswerClaimCandidate | None = None,
    evidence_id: str | None = None,
) -> AnswerValidationCheck:
    return AnswerValidationCheck(
        validator=validator,
        code=code,
        status="PASS" if passed else "FAIL",
        message=message,
        claim_id=claim.claim_id if claim is not None else None,
        evidence_id=evidence_id,
    )


def _evidence_map(
    value: AnswerInputPack,
) -> dict[str, DocumentAnswerEvidence | CalculationAnswerEvidence]:
    return {
        item.evidence_id: item
        for item in (*value.document_evidence, *value.calculation_evidence)
    }


def _allowed_plain_numbers(
    evidence: Iterable[DocumentAnswerEvidence | CalculationAnswerEvidence],
) -> tuple[float, ...]:
    values: list[float] = []
    for item in evidence:
        if isinstance(item, CalculationAnswerEvidence):
            values.append(float(item.window_sessions))
            continue
        text = _DATE_RE.sub(" ", item.quote)
        text = _PERCENT_RE.sub(" ", text)
        text = _CURRENCY_RE.sub(" ", text)
        values.extend(float(match.group(0)) for match in _NUMBER_RE.finditer(text))
    return tuple(values)


def _normalize_currency(value: str) -> str:
    return "".join(value.casefold().split()).replace(",", "")


def _citation_id(
    *,
    input_fingerprint: str,
    claim_id: str,
    evidence_id: str,
) -> str:
    value = f"{input_fingerprint}:{claim_id}:{evidence_id}".encode()
    return f"citation_{hashlib.sha256(value).hexdigest()[:24]}"


def _percentage(value: float) -> str:
    return f"{value * 100:.2f}%"
