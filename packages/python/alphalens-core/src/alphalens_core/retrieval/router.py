"""Deterministic bounded Query Router for controlled online retrieval."""

import re
import unicodedata
from datetime import date
from typing import Literal

from alphalens_core.retrieval.models import (
    ControlledQueryInput,
    ControlledRetrievalConfig,
    QueryResolution,
    QueryRoute,
    TemporalQueryResolution,
)

_CJK_PATTERN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
_ISO_DATE_PATTERN = re.compile(
    r"(?<![0-9])(?P<year>20[0-9]{2})-(?P<month>0?[1-9]|1[0-2])-"
    r"(?P<day>0?[1-9]|[12][0-9]|3[01])(?![0-9])"
)
_ZH_DATE_PATTERN = re.compile(
    r"(?P<year>20[0-9]{2})年(?P<month>0?[1-9]|1[0-2])月"
    r"(?P<day>0?[1-9]|[12][0-9]|3[01])日"
)
_YEAR_PATTERN = re.compile(r"(?<![0-9])(?P<year>20[0-9]{2})(?![0-9])")
_AS_OF_MARKERS = ("as of", "截至", "截止")
_PUBLISHED_MARKERS = ("published", "filed", "发布", "披露日期")
_REPURCHASE_TERMS = (
    "share repurchase",
    "stock repurchase",
    "buyback",
    "回购",
)


def normalize_controlled_query(value: str) -> str:
    """Normalize one query without translation or semantic rewriting."""

    return " ".join(unicodedata.normalize("NFKC", value).strip().split())


def route_controlled_query(
    query: ControlledQueryInput,
    *,
    config: ControlledRetrievalConfig,
) -> QueryResolution:
    normalized = normalize_controlled_query(query.raw_query)
    language = "zh-CN" if _CJK_PATTERN.search(normalized) else "en"
    folded = normalized.casefold()
    policy = config.query_policy

    if not (
        policy.minimum_characters
        <= len(normalized)
        <= policy.maximum_characters
    ):
        return QueryResolution(
            status="CLARIFICATION_REQUIRED",
            raw_query=query.raw_query,
            normalized_query=normalized,
            language=language,
            route="text_rag",
            company_code=None,
            detected_company_codes=(),
            document_types=(),
            event_type=None,
            temporal=_resolve_temporal(query, normalized),
            reason_codes=("QUERY_LENGTH_OUT_OF_RANGE",),
            user_message=(
                f"问题长度需要在 {policy.minimum_characters}~"
                f"{policy.maximum_characters} 个字符之间。"
            ),
        )

    if any(_term_present(folded, term) for term in policy.refusal_terms):
        return QueryResolution(
            status="REFUSED",
            raw_query=query.raw_query,
            normalized_query=normalized,
            language=language,
            route="text_rag",
            company_code=None,
            detected_company_codes=(),
            document_types=(),
            event_type=None,
            temporal=_resolve_temporal(query, normalized),
            reason_codes=("INVESTMENT_ADVICE_OR_PRICE_PREDICTION",),
            user_message=(
                "AlphaLens 只研究公开披露证据, 不提供买卖建议、目标价或股价预测。"
            ),
        )

    detected = _detect_companies(normalized, config)
    explicit = query.explicit_company_code
    allowed_codes = set(config.boundaries.allowed_company_codes)
    if explicit is not None and explicit not in allowed_codes:
        return QueryResolution(
            status="CLARIFICATION_REQUIRED",
            raw_query=query.raw_query,
            normalized_query=normalized,
            language=language,
            route="text_rag",
            company_code=None,
            detected_company_codes=detected,
            document_types=(),
            event_type=None,
            temporal=_resolve_temporal(query, normalized),
            reason_codes=("UNSUPPORTED_EXPLICIT_COMPANY",),
            user_message="当前受控语料只支持 AAPL/Apple 与 NVDA/NVIDIA。",
        )
    if explicit is not None and detected and detected != (explicit,):
        return QueryResolution(
            status="CLARIFICATION_REQUIRED",
            raw_query=query.raw_query,
            normalized_query=normalized,
            language=language,
            route="text_rag",
            company_code=None,
            detected_company_codes=detected,
            document_types=(),
            event_type=None,
            temporal=_resolve_temporal(query, normalized),
            reason_codes=("EXPLICIT_COMPANY_CONFLICT",),
            user_message="查询文本中的公司与显式公司筛选冲突, 请只保留一个公司。",
        )

    selected = explicit or (detected[0] if len(detected) == 1 else None)
    if selected is None:
        reason = (
            "MULTIPLE_COMPANIES_DETECTED"
            if len(detected) > 1
            else "COMPANY_REQUIRED"
        )
        message = (
            "一次查询只能研究一个公司, 请选择 AAPL 或 NVDA。"
            if len(detected) > 1
            else "请明确研究 AAPL/Apple 或 NVDA/NVIDIA。"
        )
        return QueryResolution(
            status="CLARIFICATION_REQUIRED",
            raw_query=query.raw_query,
            normalized_query=normalized,
            language=language,
            route="text_rag",
            company_code=None,
            detected_company_codes=detected,
            document_types=(),
            event_type=None,
            temporal=_resolve_temporal(query, normalized),
            reason_codes=(reason,),
            user_message=message,
        )

    document_types, unsupported_types = _resolve_document_types(
        query.document_types,
        normalized,
        supported=policy.supported_document_types,
    )
    if unsupported_types:
        return QueryResolution(
            status="CLARIFICATION_REQUIRED",
            raw_query=query.raw_query,
            normalized_query=normalized,
            language=language,
            route="text_rag",
            company_code=selected,
            detected_company_codes=detected,
            document_types=document_types,
            event_type=_event_type(folded),
            temporal=_resolve_temporal(query, normalized),
            reason_codes=("UNSUPPORTED_DOCUMENT_TYPE",),
            user_message=(
                "当前受控索引只支持 Form 10-K 与 Form 10-Q。"
            ),
        )

    route = _resolve_route(folded, config)
    temporal = _resolve_temporal(query, normalized)
    if route in policy.deferred_routes:
        return QueryResolution(
            status="ROUTE_DEFERRED",
            raw_query=query.raw_query,
            normalized_query=normalized,
            language=language,
            route=route,
            company_code=selected,
            detected_company_codes=detected,
            document_types=document_types,
            event_type=_event_type(folded),
            temporal=temporal,
            reason_codes=(f"{route.upper()}_DEFERRED",),
            user_message=(
                "已识别该请求, 但当前阶段尚未启用 Agent 行情工具或视觉分析。"
            ),
        )

    reason_codes = [f"ROUTE_{route.upper()}", "SINGLE_COMPANY_RESOLVED"]
    if temporal.latest_only:
        reason_codes.append("LATEST_DOCUMENT_CONSTRAINT")
    if temporal.as_of is not None:
        reason_codes.append("AS_OF_HARD_FILTER")
    return QueryResolution(
        status="EXECUTE",
        raw_query=query.raw_query,
        normalized_query=normalized,
        language=language,
        route=route,
        company_code=selected,
        detected_company_codes=detected,
        document_types=document_types,
        event_type=_event_type(folded),
        temporal=temporal,
        reason_codes=tuple(reason_codes),
        user_message="查询已通过受控路由, 可执行在线混合检索。",
    )


def _detect_companies(
    normalized: str,
    config: ControlledRetrievalConfig,
) -> tuple[str, ...]:
    folded = normalized.casefold()
    detected: list[str] = []
    for company in config.supported_companies:
        if any(_alias_present(folded, alias) for alias in company.aliases):
            detected.append(company.company_code)
    return tuple(detected)


def _alias_present(folded_query: str, alias: str) -> bool:
    folded_alias = alias.casefold()
    if _CJK_PATTERN.search(folded_alias):
        return folded_alias in folded_query
    pattern = re.compile(
        rf"(?<![a-z0-9]){re.escape(folded_alias)}(?![a-z0-9])"
    )
    return pattern.search(folded_query) is not None


def _term_present(folded_query: str, term: str) -> bool:
    folded_term = term.casefold()
    if _CJK_PATTERN.search(folded_term):
        return folded_term in folded_query
    if " " in folded_term:
        return folded_term in folded_query
    return (
        re.search(
            rf"(?<![a-z0-9]){re.escape(folded_term)}(?![a-z0-9])",
            folded_query,
        )
        is not None
    )


def _resolve_route(
    folded_query: str,
    config: ControlledRetrievalConfig,
) -> QueryRoute:
    policy = config.query_policy
    if any(_term_present(folded_query, term) for term in policy.multimodal_terms):
        return "multimodal"
    if any(_term_present(folded_query, term) for term in policy.agentic_terms):
        return "agentic_mixed"
    if any(_term_present(folded_query, term) for term in policy.temporal_terms):
        return "temporal_rag"
    return "text_rag"


def _resolve_document_types(
    explicit: tuple[str, ...],
    normalized: str,
    *,
    supported: tuple[str, ...],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    detected = list(explicit)
    upper = normalized.upper()
    for document_type in supported:
        if document_type in upper and document_type not in detected:
            detected.append(document_type)
    unsupported = tuple(
        document_type
        for document_type in detected
        if document_type not in supported
    )
    return tuple(
        document_type
        for document_type in supported
        if document_type in detected
    ), unsupported


def _resolve_temporal(
    query: ControlledQueryInput,
    normalized: str,
) -> TemporalQueryResolution:
    folded = normalized.casefold()
    date_mentions: list[str] = []
    parsed_dates: list[date] = []
    for pattern in (_ISO_DATE_PATTERN, _ZH_DATE_PATTERN):
        for match in pattern.finditer(normalized):
            value = _safe_date(
                int(match.group("year")),
                int(match.group("month")),
                int(match.group("day")),
            )
            if value is not None:
                parsed_dates.append(value)
                date_mentions.append(match.group(0))

    query_as_of = _query_as_of_date(folded, normalized, parsed_dates)
    as_of = query.as_of or query_as_of
    published_from = query.published_from
    published_to = query.published_to
    if as_of is not None and (
        published_to is None or as_of < published_to
    ):
        published_to = as_of

    latest_only = any(
        marker in folded
        for marker in ("latest", "most recent", "最近一次", "最新")
    )
    report_year = _resolve_report_year(
        normalized,
        folded,
        query.reference_date,
    )
    if (
        report_year is not None
        and any(marker in folded for marker in _PUBLISHED_MARKERS)
    ):
        inferred_from = date(report_year, 1, 1)
        inferred_to = date(report_year, 12, 31)
        published_from = published_from or inferred_from
        published_to = published_to or inferred_to

    return TemporalQueryResolution(
        as_of=as_of,
        published_from=published_from,
        published_to=published_to,
        report_year=report_year,
        latest_only=latest_only,
        date_mentions=tuple(date_mentions),
        sort_constraint=(
            "published_date_desc" if latest_only else "relevance"
        ),
    )


def _query_as_of_date(
    folded: str,
    normalized: str,
    parsed_dates: list[date],
) -> date | None:
    if not parsed_dates or not any(marker in folded for marker in _AS_OF_MARKERS):
        return None
    earliest_marker = min(
        (
            position
            for marker in _AS_OF_MARKERS
            if (position := folded.find(marker)) >= 0
        ),
        default=-1,
    )
    if earliest_marker < 0:
        return None
    candidates: list[tuple[int, date]] = []
    for pattern in (_ISO_DATE_PATTERN, _ZH_DATE_PATTERN):
        for match in pattern.finditer(normalized):
            value = _safe_date(
                int(match.group("year")),
                int(match.group("month")),
                int(match.group("day")),
            )
            if value is not None and match.start() >= earliest_marker:
                candidates.append((match.start(), value))
    if not candidates:
        return parsed_dates[0]
    return min(candidates, key=lambda item: item[0])[1]


def _resolve_report_year(
    normalized: str,
    folded: str,
    reference_date: date,
) -> int | None:
    if "去年" in normalized or "last year" in folded:
        return reference_date.year - 1
    match = _YEAR_PATTERN.search(normalized)
    return int(match.group("year")) if match is not None else None


def _event_type(folded_query: str) -> Literal["share_repurchase"] | None:
    return (
        "share_repurchase"
        if any(term in folded_query for term in _REPURCHASE_TERMS)
        else None
    )


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None
