# ruff: noqa: RUF001
"""Immutable public-document fixture used by the M1 vertical slice."""

from datetime import date

from pydantic import AnyHttpUrl

from alphalens_api.research.schemas import (
    Citation,
    CitationDetail,
    Claim,
    ResearchAnswer,
    ResearchExecution,
    ResearchTaskCreatedResponse,
    ResearchTaskCreateRequest,
    ResearchTaskSnapshot,
    SourceDocument,
    TraceStep,
)

SUPPORTED_QUERY = "苹果在 2024 财年年报中披露的 2024 年 5 月新增股票回购授权额度是多少？"
TASK_ID = "task_fixture_apple_2024_buyback"
TRACE_ID = "trace_fixture_apple_2024_buyback"
CITATION_ID = "citation_apple_2024_10k_p21"
DOCUMENT_ID = "document_apple_2024_10k"
DOCUMENT_PUBLISHED_DATE = date(2024, 11, 1)


class FixtureRequestError(ValueError):
    """Raised when a request falls outside the explicit M1 fixture boundary."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class FixtureNotFoundError(LookupError):
    """Raised when a fixture-owned identifier cannot be resolved."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


SOURCE_DOCUMENT = SourceDocument(
    document_id=DOCUMENT_ID,
    company_code="AAPL",
    company_name="Apple Inc.",
    title="Apple Inc. 2024 Form 10-K",
    document_type="10-K",
    published_date=DOCUMENT_PUBLISHED_DATE,
    source_name="Apple Investor Relations",
    source_url=AnyHttpUrl(
        "https://s2.q4cdn.com/470004039/files/doc_earnings/2024/q4/filing/"
        "10-Q4-2024-As-Filed.pdf",
    ),
)

CITATION = Citation(
    citation_id=CITATION_ID,
    claim_id="claim_buyback_authorization",
    evidence_id="E1",
    document_id=DOCUMENT_ID,
    block_id="block_capital_return_program_p21",
    page_number=21,
    page_label="19",
    quote=(
        "the Company was authorized by the Board to purchase up to $110 billion "
        "of the Company’s common stock"
    ),
)

ANSWER = ResearchAnswer(
    status="ANSWERABLE",
    summary=(
        "苹果在 2024 年 5 月宣布新的股票回购计划，"
        "董事会授权的回购上限为 1,100 亿美元。"
    ),
    claims=[
        Claim(
            claim_id="claim_buyback_authorization",
            text="该新增股票回购计划的董事会授权上限为 1,100 亿美元。",
            evidence_ids=["E1"],
            support_status="SUPPORTED",
        )
    ],
    calculations=[],
    assumptions=[
        "回答中的金额表示董事会授权上限，不等同于公司已经完成的实际回购金额。"
    ],
    conflicts=[],
    limitations=[
        "M1 仅使用固定公开文档 Fixture，没有执行实时检索、版本判断或模型生成。"
    ],
)

TRACE = [
    TraceStep(
        sequence=1,
        code="request.validated",
        label="请求边界已验证",
        detail="确认问题和公司过滤条件属于当前唯一公开文档 Fixture。",
        status="COMPLETED",
    ),
    TraceStep(
        sequence=2,
        code="fixture.selected",
        label="公开文档 Fixture 已选择",
        detail="选择 Apple Inc. 2024 Form 10-K；未执行搜索或向量召回。",
        status="COMPLETED",
    ),
    TraceStep(
        sequence=3,
        code="answer.assembled",
        label="结构化回答已组装",
        detail="使用服务端维护的 ResearchAnswer 对象返回摘要、Claim 和限制。",
        status="COMPLETED",
    ),
    TraceStep(
        sequence=4,
        code="citation.resolved",
        label="Claim-Level Citation 已解析",
        detail="Citation 的文档、页码和原文摘录全部由服务端 Fixture 映射。",
        status="COMPLETED",
    ),
]

SNAPSHOT = ResearchTaskSnapshot(
    task_id=TASK_ID,
    trace_id=TRACE_ID,
    schema_version="1.0",
    query=SUPPORTED_QUERY,
    route="fixture",
    status="COMPLETED",
    answer=ANSWER,
    citations=[CITATION],
    documents=[SOURCE_DOCUMENT],
    execution=ResearchExecution(
        mode="deterministic_fixture",
        retrieval_performed=False,
        model_called=False,
        citation_resolution="server_fixture",
    ),
    trace=TRACE,
)


def _validate_fixture_integrity(snapshot: ResearchTaskSnapshot) -> None:
    claims = {claim.claim_id: claim for claim in snapshot.answer.claims}
    document_ids = {document.document_id for document in snapshot.documents}

    for citation in snapshot.citations:
        claim = claims.get(citation.claim_id)
        if claim is None:
            raise RuntimeError(
                f"Fixture citation {citation.citation_id} references an unknown claim."
            )
        if citation.evidence_id not in claim.evidence_ids:
            raise RuntimeError(
                f"Fixture citation {citation.citation_id} is not allowed by its claim."
            )
        if citation.document_id not in document_ids:
            raise RuntimeError(
                f"Fixture citation {citation.citation_id} references an unknown document."
            )


_validate_fixture_integrity(SNAPSHOT)


class FixtureResearchService:
    """Resolve the single deterministic M1 task without persistence or models."""

    def create_task(
        self,
        request: ResearchTaskCreateRequest,
    ) -> ResearchTaskCreatedResponse:
        """Validate the fixture boundary and return its completed task handle."""

        self._validate_request(request)
        return ResearchTaskCreatedResponse(
            task_id=TASK_ID,
            status="COMPLETED",
            snapshot_url=f"/api/v1/research/tasks/{TASK_ID}",
        )

    def get_task(self, task_id: str) -> ResearchTaskSnapshot:
        """Return the immutable task snapshot."""

        if task_id != TASK_ID:
            raise FixtureNotFoundError(
                code="fixture_task_not_found",
                message="当前 M1 Fixture 中不存在该研究任务。",
            )
        return SNAPSHOT

    def get_citation(self, citation_id: str) -> CitationDetail:
        """Return a citation resolved entirely from trusted fixture metadata."""

        if citation_id != CITATION_ID:
            raise FixtureNotFoundError(
                code="fixture_citation_not_found",
                message="当前 M1 Fixture 中不存在该引用。",
            )
        return CitationDetail(citation=CITATION, document=SOURCE_DOCUMENT)

    @staticmethod
    def _validate_request(request: ResearchTaskCreateRequest) -> None:
        if request.query.strip() != SUPPORTED_QUERY:
            raise FixtureRequestError(
                code="fixture_query_not_supported",
                message="M1 只支持界面中提供的固定研究问题。",
            )

        company_codes = {code.strip().upper() for code in request.filters.company_codes}
        if company_codes and company_codes != {"AAPL"}:
            raise FixtureRequestError(
                code="fixture_company_not_supported",
                message="M1 公开文档 Fixture 只包含 Apple Inc.（AAPL）。",
            )

        if (
            request.filters.date_from is not None
            and request.filters.date_from > DOCUMENT_PUBLISHED_DATE
        ):
            raise FixtureRequestError(
                code="fixture_date_range_excludes_document",
                message="所选开始日期晚于 Fixture 文档发布日期。",
            )

        if (
            request.filters.date_to is not None
            and request.filters.date_to < DOCUMENT_PUBLISHED_DATE
        ):
            raise FixtureRequestError(
                code="fixture_date_range_excludes_document",
                message="所选结束日期早于 Fixture 文档发布日期。",
            )

        if (
            request.filters.as_of is not None
            and request.filters.as_of < DOCUMENT_PUBLISHED_DATE
        ):
            raise FixtureRequestError(
                code="fixture_as_of_precedes_document",
                message="所选 As-Of 日期早于 Fixture 文档发布日期。",
            )
