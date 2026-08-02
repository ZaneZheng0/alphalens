# ruff: noqa: RUF001
"""Author the committed M6 Gold Dataset from exact local Apple artifacts.

This is an explicit annotation tool, not an ingestion or runtime API. The raw
DocumentIR and ChunkSet remain ignored local artifacts; the canonical Dataset output
is committed after manual review.
"""

import argparse
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import TypedDict

from alphalens_core.chunks import parse_chunk_set_bytes
from alphalens_core.documents import DocumentIR, parse_document_ir_bytes
from alphalens_eval import (
    DatasetSourceDocument,
    GoldDataset,
    GoldEvidence,
    GoldQueryCase,
    GoldQueryFilters,
    HardNegative,
    canonical_gold_dataset_bytes,
    validate_dataset_artifacts,
)
from alphalens_eval.models import NegativeType, QueryLanguage, QueryType

DOCUMENT_ID = "document_apple_2024_10k"
COMPANY_CODE = "AAPL"


class CaseDefinition(TypedDict):
    case_id: str
    question: str
    language: QueryLanguage
    query_type: QueryType
    evidence_block: str
    evidence_span: str
    evidence_annotation: str
    negative_block: str
    negative_span: str
    negative_type: NegativeType
    negative_rationale: str
    tags: tuple[str, ...]
    leakage_group: str
    near_duplicate_group: str | None
    annotation_rationale: str


CASE_DEFINITIONS: tuple[CaseDefinition, ...] = (
    {
        "case_id": "repurchase_authorization_en",
        "question": (
            "What was Apple's new share repurchase authorization announced in May 2024?"
        ),
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0022_b0027",
        "evidence_span": (
            "As of September 28, 2024, the Company was authorized by the Board to "
            "purchase up to $110 billion of the Company’s common stock under a share "
            "repurchase program announced on May 2, 2024, of which $20.9 billion had "
            "been utilized."
        ),
        "evidence_annotation": (
            "The sentence distinguishes the $110 billion Board authorization from "
            "amounts already utilized."
        ),
        "negative_block": "block_document_apple_2024_10k_p0047_b0003",
        "negative_span": (
            "During 2024, the Company repurchased 499 million shares of its common "
            "stock for $95.0 billion."
        ),
        "negative_type": "same_topic_wrong_measure",
        "negative_rationale": (
            "The $95.0 billion value is actual 2024 repurchase spend, not the new "
            "authorization ceiling."
        ),
        "tags": ("capital_return", "hard_negative", "authorization_vs_actual"),
        "leakage_group": "repurchase_program_2024",
        "near_duplicate_group": "repurchase_authorization_bilingual",
        "annotation_rationale": (
            "Tests whether retrieval separates an approved ceiling from realized "
            "repurchase activity on the same topic."
        ),
    },
    {
        "case_id": "repurchase_actual_spend_en",
        "question": "How much common stock did Apple repurchase during 2024?",
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0047_b0003",
        "evidence_span": (
            "During 2024, the Company repurchased 499 million shares of its common "
            "stock for $95.0 billion."
        ),
        "evidence_annotation": (
            "The sentence states actual full-year shares and cash value repurchased."
        ),
        "negative_block": "block_document_apple_2024_10k_p0022_b0027",
        "negative_span": (
            "As of September 28, 2024, the Company was authorized by the Board to "
            "purchase up to $110 billion of the Company’s common stock under a share "
            "repurchase program announced on May 2, 2024, of which $20.9 billion had "
            "been utilized."
        ),
        "negative_type": "same_topic_wrong_measure",
        "negative_rationale": (
            "The $110 billion amount is authorization capacity rather than actual "
            "2024 repurchase spend."
        ),
        "tags": ("capital_return", "hard_negative", "authorization_vs_actual"),
        "leakage_group": "repurchase_program_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Reverses the authorization case to detect retrieval that collapses two "
            "financial meanings sharing the same entity and event."
        ),
    },
    {
        "case_id": "quarterly_dividend_en",
        "question": (
            "What was Apple's quarterly cash dividend per share as of September 28, "
            "2024?"
        ),
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0029_b0003",
        "evidence_span": (
            "As of September 28, 2024, the Company’s quarterly cash dividend was "
            "$0.25 per share."
        ),
        "evidence_annotation": (
            "The sentence states the quarter-level dividend amount and as-of date."
        ),
        "negative_block": "block_document_apple_2024_10k_p0035_b0029",
        "negative_span": (
            "Dividends and dividend equivalents declared per share or RSU $ 0.98 "
            "$ 0.94 $ 0.90"
        ),
        "negative_type": "annual_vs_quarterly",
        "negative_rationale": (
            "The $0.98 row is the annual declared amount per share or RSU, not the "
            "quarterly cash dividend."
        ),
        "tags": ("capital_return", "hard_negative", "annual_vs_quarterly"),
        "leakage_group": "dividend_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Tests periodicity because both values are valid dividend figures in the "
            "same annual report."
        ),
    },
    {
        "case_id": "dividend_payments_en",
        "question": (
            "How much did Apple pay in dividends and dividend equivalents during 2024?"
        ),
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0029_b0004",
        "evidence_span": (
            "During 2024, the Company repurchased $95.0 billion of its common stock "
            "and paid dividends and dividend equivalents of $15.2 billion."
        ),
        "evidence_annotation": (
            "The sentence explicitly reports the rounded cash amount paid during 2024."
        ),
        "negative_block": "block_document_apple_2024_10k_p0035_b0019",
        "negative_span": (
            "Dividends and dividend equivalents declared (15,218) (14,996) (14,793)"
        ),
        "negative_type": "same_topic_wrong_measure",
        "negative_rationale": (
            "The table row records declared dividends, while the query asks how much "
            "was paid."
        ),
        "tags": ("capital_return", "hard_negative", "declared_vs_paid"),
        "leakage_group": "dividend_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Separates declaration accounting from cash-payment wording despite "
            "nearly equal reported values."
        ),
    },
    {
        "case_id": "employee_count_en",
        "question": (
            "How many full-time equivalent employees did Apple have as of September "
            "28, 2024?"
        ),
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0007_b0003",
        "evidence_span": (
            "As of September 28, 2024, the Company had approximately 164,000 "
            "full-time equivalent employees."
        ),
        "evidence_annotation": (
            "The sentence contains the exact workforce scope, date, and approximate count."
        ),
        "negative_block": "block_document_apple_2024_10k_p0022_b0004",
        "negative_span": (
            "As of October 18, 2024, there were 23,301 shareholders of record."
        ),
        "negative_type": "scope_confusion",
        "negative_rationale": (
            "This is another people-related company count, but it measures registered "
            "shareholders instead of employees."
        ),
        "tags": ("human_capital", "hard_negative", "scope_confusion"),
        "leakage_group": "human_capital_2024",
        "near_duplicate_group": "employee_count_bilingual",
        "annotation_rationale": (
            "Tests entity-role scope and exact as-of wording for a simple factual query."
        ),
    },
    {
        "case_id": "total_net_sales_en",
        "question": "What were Apple's total net sales in fiscal 2024?",
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0025_b0008",
        "evidence_span": (
            "Total net sales $ 391,035 2 % $ 383,285 (3) % $ 394,328"
        ),
        "evidence_annotation": (
            "The segment table row reports 2024 total net sales in millions first."
        ),
        "negative_block": "block_document_apple_2024_10k_p0034_b0019",
        "negative_span": "Total assets $ 364,980 $ 352,583",
        "negative_type": "same_period_wrong_metric",
        "negative_rationale": (
            "Total assets is a similarly formatted company-wide 2024 amount but not revenue."
        ),
        "tags": ("income_statement", "hard_negative", "metric_confusion"),
        "leakage_group": "net_sales_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Checks that total-company revenue is preferred over other prominent total "
            "financial statement values."
        ),
    },
    {
        "case_id": "greater_china_sales_en",
        "question": "What were Apple's Greater China net sales in fiscal 2024?",
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0025_b0005",
        "evidence_span": "Greater China 66,952 (8) % 72,559 (2) % 74,200",
        "evidence_annotation": (
            "The first amount in the labeled regional row is fiscal 2024 net sales."
        ),
        "negative_block": "block_document_apple_2024_10k_p0032_b0010",
        "negative_span": "Total net sales 391,035 383,285 394,328",
        "negative_type": "scope_confusion",
        "negative_rationale": (
            "The company-wide total uses the same metric and periods but does not "
            "answer the Greater China regional scope."
        ),
        "tags": ("segment", "hard_negative", "geography_confusion"),
        "leakage_group": "segment_sales_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Tests retrieval among adjacent regional rows with identical temporal structure."
        ),
    },
    {
        "case_id": "services_sales_en",
        "question": "What were Apple's Services net sales in fiscal 2024?",
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0026_b0007",
        "evidence_span": "Services (1) 96,169 13 % 85,200 9 % 78,129",
        "evidence_annotation": (
            "The category row reports Services net sales with 2024 first, in millions."
        ),
        "negative_block": "block_document_apple_2024_10k_p0027_b0005",
        "negative_span": "Services 71,050 60,345 56,054",
        "negative_type": "same_period_wrong_metric",
        "negative_rationale": (
            "The Services cost-of-sales row has the same years and category label "
            "but is not Services net sales."
        ),
        "tags": ("product_mix", "hard_negative", "category_confusion"),
        "leakage_group": "category_sales_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Checks category discrimination in a dense table whose rows share years and units."
        ),
    },
    {
        "case_id": "services_growth_reason_en",
        "question": "Why did Apple's Services net sales increase in fiscal 2024?",
        "language": "en",
        "query_type": "explanation",
        "evidence_block": "block_document_apple_2024_10k_p0026_b0019",
        "evidence_span": (
            "Services net sales increased during 2024 compared to 2023 due primarily "
            "to higher net sales from advertising, the App Store® and cloud services."
        ),
        "evidence_annotation": (
            "The sentence directly names the three primary drivers of Services sales growth."
        ),
        "negative_block": "block_document_apple_2024_10k_p0027_b0014",
        "negative_span": (
            "Services gross margin increased during 2024 compared to 2023 due "
            "primarily to higher Services net sales."
        ),
        "negative_type": "amount_vs_explanation",
        "negative_rationale": (
            "This explains Services gross-margin growth, not the underlying reasons "
            "Services net sales increased."
        ),
        "tags": ("product_mix", "hard_negative", "causal_explanation"),
        "leakage_group": "services_performance_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Tests causal-direction wording between sales growth and gross-margin growth."
        ),
    },
    {
        "case_id": "greater_china_decline_reason_en",
        "question": "Why did Apple's Greater China net sales decrease in fiscal 2024?",
        "language": "en",
        "query_type": "explanation",
        "evidence_block": "block_document_apple_2024_10k_p0025_b0014",
        "evidence_span": (
            "Greater China net sales decreased during 2024 compared to 2023 due "
            "primarily to lower net sales of iPhone and iPad. The weakness in the "
            "renminbi relative to the U.S. dollar had an unfavorable year-over-year "
            "impact on Greater China net sales during 2024."
        ),
        "evidence_annotation": (
            "The two sentences identify product and currency drivers for the region."
        ),
        "negative_block": "block_document_apple_2024_10k_p0026_b0015",
        "negative_span": (
            "iPad net sales decreased during 2024 compared to 2023 due primarily to "
            "lower net sales of iPad Pro and the entry-level iPad models, partially "
            "offset by higher net sales of iPad Air."
        ),
        "negative_type": "geography_confusion",
        "negative_rationale": (
            "The negative explains one product category globally rather than the "
            "Greater China segment decline."
        ),
        "tags": ("segment", "hard_negative", "causal_explanation"),
        "leakage_group": "segment_sales_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Requires both regional scope and explanatory intent rather than a nearby "
            "product decline paragraph."
        ),
    },
    {
        "case_id": "r_and_d_expense_en",
        "question": "How much was Apple's research and development expense in 2024?",
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0027_b0020",
        "evidence_span": (
            "Research and development $ 31,370 5 % $ 29,915 14 % $ 26,251"
        ),
        "evidence_annotation": (
            "The operating-expense row reports the 2024 R&D amount first, in millions."
        ),
        "negative_block": "block_document_apple_2024_10k_p0044_b0004",
        "negative_span": (
            "Capitalized research and development $ 10,739 $ 6,294"
        ),
        "negative_type": "same_topic_wrong_measure",
        "negative_rationale": (
            "Capitalized R&D is a deferred-tax basis measure, not the 2024 research "
            "and development operating expense."
        ),
        "tags": ("operating_expense", "hard_negative", "metric_confusion"),
        "leakage_group": "operating_expenses_2024",
        "near_duplicate_group": "r_and_d_expense_bilingual",
        "annotation_rationale": (
            "Tests discrimination between the two primary operating-expense categories."
        ),
    },
    {
        "case_id": "effective_tax_rate_en",
        "question": "What was Apple's effective tax rate in fiscal 2024?",
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0028_b0004",
        "evidence_span": "Effective tax rate 24.1% 14.7% 16.2%",
        "evidence_annotation": (
            "The rate row is ordered 2024, 2023, and 2022, making 24.1% the target."
        ),
        "negative_block": "block_document_apple_2024_10k_p0044_b0024",
        "negative_span": (
            "As of September 28, 2024, the total amount of gross unrecognized tax "
            "benefits was $22.0 billion, of which $10.8 billion, if recognized, "
            "would impact the Company’s effective tax rate."
        ),
        "negative_type": "same_topic_wrong_measure",
        "negative_rationale": (
            "This discusses tax benefits that could affect the rate, but does not "
            "state the fiscal 2024 effective tax rate."
        ),
        "tags": ("income_tax", "hard_negative", "metric_confusion"),
        "leakage_group": "income_tax_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Tests a classic effective-versus-statutory rate confusion."
        ),
    },
    {
        "case_id": "tax_rate_increase_reason_en",
        "question": (
            "Why was Apple's effective tax rate higher in 2024 than in 2023?"
        ),
        "language": "en",
        "query_type": "explanation",
        "evidence_block": "block_document_apple_2024_10k_p0028_b0007",
        "evidence_span": (
            "The Company’s effective tax rate for 2024 was higher compared to 2023 "
            "due primarily to a one-time income tax charge of $10.2 billion, net, "
            "related to the State Aid Decision, a higher effective tax rate on foreign "
            "earnings and lower tax benefits from share-based compensation."
        ),
        "evidence_annotation": (
            "The sentence directly answers the year-over-year comparison benchmark."
        ),
        "negative_block": "block_document_apple_2024_10k_p0019_b0010",
        "negative_span": (
            "The Company’s effective tax rates are affected by changes in the mix of "
            "earnings in countries with differing statutory tax rates, changes in the "
            "valuation of deferred tax assets and liabilities, the introduction of "
            "new taxes, and changes in tax laws or their interpretation."
        ),
        "negative_type": "scope_confusion",
        "negative_rationale": (
            "This is a general list of tax-rate drivers, not the specific reasons "
            "Apple's 2024 rate was higher than its 2023 rate."
        ),
        "tags": ("income_tax", "hard_negative", "comparison_benchmark"),
        "leakage_group": "income_tax_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Tests whether retrieval preserves the comparison baseline inside nearly "
            "duplicate explanatory paragraphs."
        ),
    },
    {
        "case_id": "liquid_resources_en",
        "question": (
            "How much unrestricted cash, cash equivalents and marketable securities "
            "did Apple have as of September 28, 2024?"
        ),
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0028_b0009",
        "evidence_span": (
            "The Company believes its balances of unrestricted cash, cash equivalents "
            "and marketable securities, which totaled $140.8 billion as of September "
            "28, 2024, along with cash generated by ongoing operations and continued "
            "access to debt markets, will be sufficient to satisfy its cash "
            "requirements and capital return program over the next 12 months and beyond."
        ),
        "evidence_annotation": (
            "The paragraph states the combined unrestricted liquidity scope and amount."
        ),
        "negative_block": "block_document_apple_2024_10k_p0034_b0007",
        "negative_span": "Cash and cash equivalents $ 29,943 $ 29,965",
        "negative_type": "scope_confusion",
        "negative_rationale": (
            "This balance-sheet row includes only cash and cash equivalents, excluding "
            "marketable securities and the stated unrestricted combined scope."
        ),
        "tags": ("liquidity", "hard_negative", "scope_confusion"),
        "leakage_group": "liquidity_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Tests aggregation scope where a smaller component value is easier to retrieve."
        ),
    },
    {
        "case_id": "manufacturing_obligations_en",
        "question": (
            "How much in manufacturing purchase obligations did Apple have as of "
            "September 28, 2024?"
        ),
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0028_b0017",
        "evidence_span": (
            "As of September 28, 2024, the Company had manufacturing purchase "
            "obligations of $53.0 billion, with $52.9 billion payable within 12 months."
        ),
        "evidence_annotation": (
            "The sentence reports total and near-term manufacturing purchase obligations."
        ),
        "negative_block": "block_document_apple_2024_10k_p0028_b0019",
        "negative_span": (
            "As of September 28, 2024, the Company had other purchase obligations of "
            "$12.0 billion, with $4.1 billion payable within 12 months."
        ),
        "negative_type": "same_period_wrong_metric",
        "negative_rationale": (
            "Other purchase obligations share the date and obligation wording but are "
            "a different contractual category."
        ),
        "tags": ("liquidity", "hard_negative", "obligation_category"),
        "leakage_group": "contractual_obligations_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Tests adjacent obligation categories with parallel sentence templates."
        ),
    },
    {
        "case_id": "operating_cash_flow_en",
        "question": (
            "How much cash did Apple generate from operating activities in fiscal 2024?"
        ),
        "language": "en",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0036_b0023",
        "evidence_span": (
            "Cash generated by operating activities 118,254 110,543 122,151"
        ),
        "evidence_annotation": (
            "The cash-flow row reports 2024 operating cash generation first, in millions."
        ),
        "negative_block": "block_document_apple_2024_10k_p0032_b0024",
        "negative_span": "Net income $ 93,736 $ 96,995 $ 99,803",
        "negative_type": "same_period_wrong_metric",
        "negative_rationale": (
            "Net income is the starting line in the same operating section but not cash "
            "generated by operations."
        ),
        "tags": ("cash_flow", "hard_negative", "metric_confusion"),
        "leakage_group": "cash_flow_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "Tests accrual earnings versus operating cash flow in one statement."
        ),
    },
    {
        "case_id": "repurchase_authorization_zh",
        "question": "苹果在2024年5月宣布的新股票回购授权上限是多少？",
        "language": "zh-CN",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0022_b0027",
        "evidence_span": (
            "As of September 28, 2024, the Company was authorized by the Board to "
            "purchase up to $110 billion of the Company’s common stock under a share "
            "repurchase program announced on May 2, 2024, of which $20.9 billion had "
            "been utilized."
        ),
        "evidence_annotation": (
            "与英文问题共享同一稳定证据，用于观察中文问题检索英文原文的表现。"
        ),
        "negative_block": "block_document_apple_2024_10k_p0047_b0003",
        "negative_span": (
            "During 2024, the Company repurchased 499 million shares of its common "
            "stock for $95.0 billion."
        ),
        "negative_type": "same_topic_wrong_measure",
        "negative_rationale": (
            "950亿美元是实际回购支出，不是董事会授权上限。"
        ),
        "tags": ("capital_return", "hard_negative", "cross_language"),
        "leakage_group": "repurchase_program_2024",
        "near_duplicate_group": "repurchase_authorization_bilingual",
        "annotation_rationale": (
            "该双语近重复问题必须留在同一 split，并用于暴露纯词法基线的跨语言边界。"
        ),
    },
    {
        "case_id": "r_and_d_expense_zh",
        "question": "苹果2024财年的研发费用是多少？",
        "language": "zh-CN",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0027_b0020",
        "evidence_span": (
            "Research and development $ 31,370 5 % $ 29,915 14 % $ 26,251"
        ),
        "evidence_annotation": (
            "与英文研发费用问题共享同一表格行，用于跨语言切片。"
        ),
        "negative_block": "block_document_apple_2024_10k_p0044_b0004",
        "negative_span": (
            "Capitalized research and development $ 10,739 $ 6,294"
        ),
        "negative_type": "same_topic_wrong_measure",
        "negative_rationale": (
            "资本化研发是递延所得税口径，不是2024财年的研发运营费用。"
        ),
        "tags": ("operating_expense", "hard_negative", "cross_language"),
        "leakage_group": "operating_expenses_2024",
        "near_duplicate_group": "r_and_d_expense_bilingual",
        "annotation_rationale": (
            "中文查询与英文原文的词汇不重合，可作为多语语义检索需求的失败切片。"
        ),
    },
    {
        "case_id": "total_assets_zh",
        "question": "截至2024年9月28日，苹果的总资产是多少？",
        "language": "zh-CN",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0034_b0019",
        "evidence_span": "Total assets $ 364,980 $ 352,583",
        "evidence_annotation": (
            "资产负债表总资产行按2024、2023顺序展示，单位为百万美元。"
        ),
        "negative_block": "block_document_apple_2024_10k_p0035_b0028",
        "negative_span": (
            "Total shareholders’ equity, ending balances $ 56,950 $ 62,146 $ 50,672"
        ),
        "negative_type": "same_period_wrong_metric",
        "negative_rationale": (
            "期末股东权益是另一项公司总量，并非资产负债表中的总资产。"
        ),
        "tags": ("balance_sheet", "hard_negative", "cross_language"),
        "leakage_group": "balance_sheet_2024",
        "near_duplicate_group": None,
        "annotation_rationale": (
            "验证中文财务指标问题在英文报表中的跨语言召回边界。"
        ),
    },
    {
        "case_id": "employee_count_zh",
        "question": "截至2024年9月28日，苹果约有多少全职等效员工？",
        "language": "zh-CN",
        "query_type": "amount",
        "evidence_block": "block_document_apple_2024_10k_p0007_b0003",
        "evidence_span": (
            "As of September 28, 2024, the Company had approximately 164,000 "
            "full-time equivalent employees."
        ),
        "evidence_annotation": (
            "与英文员工数量问题共享同一稳定句子，用于双语近重复与跨语言切片。"
        ),
        "negative_block": "block_document_apple_2024_10k_p0022_b0004",
        "negative_span": (
            "As of October 18, 2024, there were 23,301 shareholders of record."
        ),
        "negative_type": "scope_confusion",
        "negative_rationale": (
            "股东人数是另一类人员数量，并非员工数量。"
        ),
        "tags": ("human_capital", "hard_negative", "cross_language"),
        "leakage_group": "human_capital_2024",
        "near_duplicate_group": "employee_count_bilingual",
        "annotation_rationale": (
            "与英文近重复必须保持同一 split，同时验证中文查询对英文人力资本原文的召回。"
        ),
    },
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--document-ir", required=True, type=Path)
    parser.add_argument("--chunk-set", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser


def run(arguments: Sequence[str] | None = None) -> None:
    parsed = build_parser().parse_args(arguments)
    document_ir_payload = parsed.document_ir.read_bytes()
    chunk_set_payload = parsed.chunk_set.read_bytes()
    document_ir = parse_document_ir_bytes(document_ir_payload)
    chunk_set = parse_chunk_set_bytes(chunk_set_payload)
    if document_ir.document_id != DOCUMENT_ID or chunk_set.document_id != DOCUMENT_ID:
        raise ValueError("M6 authoring input must be the exact Apple vertical slice.")

    block_index = _build_block_index(document_ir)
    cases = tuple(
        _build_case(definition, block_index)
        for definition in CASE_DEFINITIONS
    )
    dataset = GoldDataset(
        schema_version="1.0",
        dataset_id="finance-hard-negative-foundation",
        dataset_version="finance-hard-negative-foundation-v1",
        created_on=date(2026, 8, 2),
        annotation_policy_version="stable-evidence-v1",
        lifecycle="FOUNDATION",
        scope="single_public_filing",
        split_policy="development_only_single_document_fixture",
        source_documents=(
            DatasetSourceDocument(
                document_id=DOCUMENT_ID,
                company_code=COMPANY_CODE,
                title="Apple Inc. 2024 Form 10-K",
                source_hash=document_ir.source_hash,
                document_ir_hash=_sha256(document_ir_payload),
                parser_fingerprint=document_ir.parser_fingerprint,
                chunk_set_hash=_sha256(chunk_set_payload),
                chunk_config_fingerprint=chunk_set.chunk_config_fingerprint,
            ),
        ),
        cases=cases,
        smoke_case_ids=tuple(case.case_id for case in cases),
        case_count=len(cases),
        hard_negative_count=sum(
            len(case.hard_negatives) for case in cases
        ),
        stable_evidence_labels=True,
        production_candidate_selection_eligible=False,
        limitations=(
            "Only one public company and one annual report are represented.",
            "All cases are development cases; no held-out production-selection claim is valid.",
            "The Dataset is a 20-case foundation, not the PRD's eventual 200-case Gold Dataset.",
        ),
    )
    validation = validate_dataset_artifacts(
        dataset,
        document_irs={DOCUMENT_ID: document_ir},
        chunk_sets={DOCUMENT_ID: chunk_set},
    )
    output = parsed.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(canonical_gold_dataset_bytes(dataset))
    print(validation.model_dump_json(indent=2))


def _build_case(
    definition: CaseDefinition,
    block_index: dict[str, tuple[int, int, str]],
) -> GoldQueryCase:
    evidence = _build_span(
        block_index,
        block_id=definition["evidence_block"],
        span=definition["evidence_span"],
    )
    negative = _build_span(
        block_index,
        block_id=definition["negative_block"],
        span=definition["negative_span"],
    )
    evidence_id = f"evidence_{definition['case_id']}"
    return GoldQueryCase(
        case_id=definition["case_id"],
        question=definition["question"],
        language=definition["language"],
        query_type=definition["query_type"],
        expected_status="ANSWERABLE",
        split="development",
        query_filters=GoldQueryFilters(company_codes=(COMPANY_CODE,)),
        relevant_document_ids=(DOCUMENT_ID,),
        required_evidence=(
            GoldEvidence(
                evidence_id=evidence_id,
                document_id=DOCUMENT_ID,
                block_id=definition["evidence_block"],
                page_index=evidence[0],
                page_number=evidence[1],
                start_char=evidence[2],
                end_char=evidence[3],
                span=evidence[4],
                relevance_grade=3,
                annotation=definition["evidence_annotation"],
            ),
        ),
        hard_negatives=(
            HardNegative(
                negative_id=f"negative_{definition['case_id']}",
                negative_type=definition["negative_type"],
                rationale=definition["negative_rationale"],
                confusable_with_evidence_ids=(evidence_id,),
                document_id=DOCUMENT_ID,
                block_id=definition["negative_block"],
                page_index=negative[0],
                page_number=negative[1],
                start_char=negative[2],
                end_char=negative[3],
                span=negative[4],
            ),
        ),
        tags=definition["tags"],
        leakage_group=definition["leakage_group"],
        near_duplicate_group=definition["near_duplicate_group"],
        annotation_rationale=definition["annotation_rationale"],
    )


def _build_block_index(
    document_ir: DocumentIR,
) -> dict[str, tuple[int, int, str]]:
    return {
        block.block_id: (page.page_index, page.page_number, block.text)
        for page in document_ir.pages
        for block in page.blocks
        if block.block_type == "text" and block.text is not None
    }


def _build_span(
    block_index: dict[str, tuple[int, int, str]],
    *,
    block_id: str,
    span: str,
) -> tuple[int, int, int, int, str]:
    page_index, page_number, text = block_index[block_id]
    normalized_text, starts, ends = _normalize_with_source_offsets(text)
    normalized_span = " ".join(span.split())
    if normalized_text.count(normalized_span) != 1:
        raise ValueError(
            f"Expected one whitespace-normalized occurrence in {block_id}, "
            f"found {normalized_text.count(normalized_span)}."
        )
    normalized_start = normalized_text.index(normalized_span)
    normalized_end = normalized_start + len(normalized_span)
    start = starts[normalized_start]
    end = ends[normalized_end - 1]
    return page_index, page_number, start, end, text[start:end]


def _normalize_with_source_offsets(
    text: str,
) -> tuple[str, list[int], list[int]]:
    normalized: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    index = 0
    while index < len(text):
        if text[index].isspace():
            run_start = index
            while index < len(text) and text[index].isspace():
                index += 1
            normalized.append(" ")
            starts.append(run_start)
            ends.append(index)
            continue
        normalized.append(text[index])
        starts.append(index)
        index += 1
        ends.append(index)
    return "".join(normalized), starts, ends


def _sha256(payload: bytes) -> str:
    import hashlib

    return hashlib.sha256(payload).hexdigest()


if __name__ == "__main__":
    run()
