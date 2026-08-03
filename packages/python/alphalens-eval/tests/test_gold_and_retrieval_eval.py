# ruff: noqa: RUF001
from copy import deepcopy
from datetime import date
from pathlib import Path

import pytest
from alphalens_core.chunks import (
    ChildChunk,
    ChunkSet,
    ChunkSetMetrics,
    ChunkSourceSpan,
    ParentChunk,
    UnicodeBudgetTokenizer,
    build_child_chunk_id,
    build_parent_chunk_id,
    canonical_chunk_set_bytes,
    load_chunk_config,
    source_spans_identity,
    text_sha256,
)
from alphalens_core.documents import (
    BlockIR,
    DocumentIR,
    DocumentPreflight,
    NormalizedRect,
    PageIR,
    PageQuality,
    ParseQualityMetrics,
    ParserQualityWeights,
    build_block_id,
    build_parser_fingerprint,
    canonical_document_ir_bytes,
)
from alphalens_core.temporal import load_temporal_corpus
from alphalens_eval import (
    DatasetSourceDocument,
    EvalReportIntegrityError,
    GoldDataset,
    GoldDatasetIntegrityError,
    GoldEvidence,
    GoldQueryCase,
    GoldQueryFilters,
    HardNegative,
    LexicalBm25Adapter,
    canonical_gold_dataset_bytes,
    canonical_retrieval_eval_report_bytes,
    evaluate_case,
    load_gold_dataset,
    load_lexical_baseline_config,
    load_retrieval_eval_report,
    parse_gold_dataset_bytes,
    parse_retrieval_eval_report_bytes,
    tokenize_lexical_text,
    validate_dataset_artifacts,
    validate_dataset_temporal_corpus,
)
from pydantic import ValidationError

DOCUMENT_ID = "document_eval_fixture"
SOURCE_HASH = "a" * 64


def test_committed_dataset_and_report_are_canonical_and_honest() -> None:
    root = _repository_root()
    dataset = load_gold_dataset(
        root
        / "data"
        / "eval"
        / "gold"
        / "finance-hard-negative-foundation-v1.json"
    )
    report = load_retrieval_eval_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "lexical-bm25-smoke-v1.json"
    )

    assert dataset.fingerprint == (
        "66bf9b2dbb1a69ca3790501ecfe38dc72c12e4db3471d693e52ab654c8d335e0"
    )
    assert dataset.case_count == 20
    assert dataset.hard_negative_count == 20
    assert {case.split for case in dataset.cases} == {"development"}
    assert sum(case.language == "zh-CN" for case in dataset.cases) == 4
    assert dataset.production_candidate_selection_eligible is False
    assert report.dataset_fingerprint == dataset.fingerprint
    assert report.aggregate.case_count == 20
    assert report.production_candidate_models_evaluated is False
    assert report.retrieval_quality_claimable is False
    language_slices = {
        metric_slice.value: metric_slice.metrics
        for metric_slice in report.slices
        if metric_slice.dimension == "language"
    }
    assert language_slices["en"].recall_at_10 == 1
    assert language_slices["zh-CN"].recall_at_10 == 0


def test_committed_temporal_dataset_is_company_and_event_chain_isolated() -> None:
    root = _repository_root()
    dataset = load_gold_dataset(
        root
        / "data"
        / "eval"
        / "gold"
        / "temporal-repurchase-heldout-foundation-v1.json"
    )
    corpus = load_temporal_corpus(
        root
        / "data"
        / "corpora"
        / "temporal-repurchase-foundation-v1.json"
    )

    validation = validate_dataset_temporal_corpus(dataset, corpus=corpus)

    assert dataset.fingerprint == (
        "3a63732407b1dac30cd16cb4b6a71af2e00dbe6e3b4823570c25b2046487421d"
    )
    assert dataset.case_count == 16
    assert dataset.hard_negative_count == 16
    assert len(dataset.source_documents) == 10
    assert sum(case.split == "development" for case in dataset.cases) == 8
    assert sum(case.split == "held_out" for case in dataset.cases) == 8
    assert sum(case.language == "zh-CN" for case in dataset.cases) == 4
    assert validation.source_identity_verified is True
    assert validation.company_split_isolation_verified is True
    assert validation.event_chain_isolation_verified is True
    assert validation.label_split_isolation_verified is True


def test_temporal_dataset_validation_rejects_label_crossing_split() -> None:
    root = _repository_root()
    dataset = load_gold_dataset(
        root
        / "data"
        / "eval"
        / "gold"
        / "temporal-repurchase-heldout-foundation-v1.json"
    )
    corpus = load_temporal_corpus(
        root
        / "data"
        / "corpora"
        / "temporal-repurchase-foundation-v1.json"
    )
    held_out_index = next(
        index
        for index, case in enumerate(dataset.cases)
        if case.split == "held_out"
    )
    held_out_case = dataset.cases[held_out_index]
    negative = held_out_case.hard_negatives[0].model_copy(
        update={
            "document_id": "document_apple_2024_10k",
            "block_id": "block_document_apple_2024_10k_p0022_b0027",
        }
    )
    drifted_case = held_out_case.model_copy(
        update={"hard_negatives": (negative,)}
    )
    cases = list(dataset.cases)
    cases[held_out_index] = drifted_case
    drifted_dataset = dataset.model_copy(update={"cases": tuple(cases)})

    with pytest.raises(
        GoldDatasetIntegrityError,
        match="crosses the case split or event chain",
    ):
        validate_dataset_temporal_corpus(
            drifted_dataset,
            corpus=corpus,
        )


def test_dataset_rejects_cross_split_leakage_group() -> None:
    dataset, _, _ = _fixture_artifacts()
    payload = dataset.model_dump(mode="json")
    second_case = dict(payload["cases"][0])
    second_case["case_id"] = "revenue_case_held_out"
    second_case["question"] = "Which revenue value belongs to the held-out case?"
    second_case["split"] = "held_out"
    second_case["required_evidence"] = [
        {
            **second_case["required_evidence"][0],
            "evidence_id": "evidence_revenue_held_out",
        }
    ]
    second_case["hard_negatives"] = [
        {
            **second_case["hard_negatives"][0],
            "negative_id": "negative_revenue_held_out",
            "confusable_with_evidence_ids": ["evidence_revenue_held_out"],
        }
    ]
    payload["split_policy"] = "group_isolated_v1"
    payload["cases"].append(second_case)
    payload["case_count"] = 2
    payload["hard_negative_count"] = 2
    payload["smoke_case_ids"].append("revenue_case_held_out")

    with pytest.raises(ValidationError, match="crosses Dataset splits"):
        GoldDataset.model_validate(payload)


@pytest.mark.parametrize(
    ("duplicate_kind", "expected_message"),
    (
        ("case", "Dataset case IDs must be unique"),
        ("evidence", "evidence IDs must be globally unique"),
        ("hard_negative", "Hard Negative IDs must be globally unique"),
    ),
)
def test_dataset_rejects_duplicate_global_ids(
    duplicate_kind: str,
    expected_message: str,
) -> None:
    dataset, _, _ = _fixture_artifacts()
    payload = dataset.model_dump(mode="json")
    duplicate_case = deepcopy(payload["cases"][0])
    duplicate_case["question"] = (
        f"Which duplicate identity should be rejected for {duplicate_kind}?"
    )
    if duplicate_kind != "case":
        duplicate_case["case_id"] = f"revenue_case_{duplicate_kind}"
    if duplicate_kind == "evidence":
        duplicate_case["hard_negatives"][0]["negative_id"] = (
            "negative_wrong_metric_evidence"
        )
    if duplicate_kind == "hard_negative":
        duplicate_case["required_evidence"][0]["evidence_id"] = (
            "evidence_revenue_hard_negative"
        )
        duplicate_case["hard_negatives"][0][
            "confusable_with_evidence_ids"
        ] = ["evidence_revenue_hard_negative"]

    payload["cases"].append(duplicate_case)
    payload["case_count"] = 2
    payload["hard_negative_count"] = 2
    payload["smoke_case_ids"].append(duplicate_case["case_id"])

    with pytest.raises(ValidationError, match=expected_message):
        GoldDataset.model_validate(payload)


def test_dataset_rejects_hard_negative_identical_to_evidence() -> None:
    dataset, _, _ = _fixture_artifacts()
    case_payload = dataset.cases[0].model_dump(mode="json")
    evidence_payload = case_payload["required_evidence"][0]
    negative_payload = case_payload["hard_negatives"][0]
    for field in (
        "document_id",
        "block_id",
        "artifact_id",
        "page_index",
        "page_number",
        "start_char",
        "end_char",
        "span",
    ):
        negative_payload[field] = evidence_payload[field]

    with pytest.raises(
        ValidationError,
        match="Hard Negative cannot be identical",
    ):
        GoldQueryCase.model_validate(case_payload)


def test_dataset_artifact_validation_detects_exact_span_drift() -> None:
    dataset, document_ir, chunk_set = _fixture_artifacts()
    validation = validate_dataset_artifacts(
        dataset,
        document_irs={DOCUMENT_ID: document_ir},
        chunk_sets={DOCUMENT_ID: chunk_set},
    )
    assert validation.document_ir_labels_verified is True
    assert validation.chunk_coverage_verified is True
    assert validation.hard_negative_separation_verified is True

    case = dataset.cases[0]
    evidence = case.required_evidence[0].model_copy(
        update={"span": "Revenue was 101."}
    )
    drifted_case = case.model_copy(update={"required_evidence": (evidence,)})
    drifted_dataset = dataset.model_copy(update={"cases": (drifted_case,)})

    with pytest.raises(
        GoldDatasetIntegrityError,
        match="does not match exact DocumentIR text",
    ):
        validate_dataset_artifacts(
            drifted_dataset,
            document_irs={DOCUMENT_ID: document_ir},
            chunk_sets={DOCUMENT_ID: chunk_set},
        )


def test_dataset_artifact_validation_detects_source_identity_drift() -> None:
    dataset, document_ir, chunk_set = _fixture_artifacts()
    drifted_source = dataset.source_documents[0].model_copy(
        update={"source_hash": "b" * 64}
    )
    drifted_dataset = dataset.model_copy(
        update={"source_documents": (drifted_source,)}
    )

    with pytest.raises(
        GoldDatasetIntegrityError,
        match="DocumentIR identity conflicts",
    ):
        validate_dataset_artifacts(
            drifted_dataset,
            document_irs={DOCUMENT_ID: document_ir},
            chunk_sets={DOCUMENT_ID: chunk_set},
        )


def test_dataset_artifact_validation_detects_chunk_set_identity_drift() -> None:
    dataset, document_ir, chunk_set = _fixture_artifacts()
    drifted_chunk_set = chunk_set.model_copy(
        update={"source_hash": "b" * 64}
    )

    with pytest.raises(
        GoldDatasetIntegrityError,
        match="ChunkSet identity conflicts",
    ):
        validate_dataset_artifacts(
            dataset,
            document_irs={DOCUMENT_ID: document_ir},
            chunk_sets={DOCUMENT_ID: drifted_chunk_set},
        )


def test_dataset_artifact_validation_rejects_uncovered_evidence() -> None:
    dataset, document_ir, chunk_set = _fixture_artifacts()
    uncovered_chunk_set = chunk_set.model_copy(
        update={"children": (chunk_set.children[1],)}
    )
    updated_source = dataset.source_documents[0].model_copy(
        update={
            "chunk_set_hash": _sha256(
                canonical_chunk_set_bytes(uncovered_chunk_set)
            )
        }
    )
    updated_dataset = dataset.model_copy(
        update={"source_documents": (updated_source,)}
    )

    with pytest.raises(
        GoldDatasetIntegrityError,
        match="is not covered by any current Child",
    ):
        validate_dataset_artifacts(
            updated_dataset,
            document_irs={DOCUMENT_ID: document_ir},
            chunk_sets={DOCUMENT_ID: uncovered_chunk_set},
        )


def test_dataset_artifact_validation_rejects_shared_child_hard_negative() -> None:
    dataset, document_ir, chunk_set = _fixture_artifacts()
    case = dataset.cases[0]
    evidence = case.required_evidence[0]
    negative_span = "Revenue."
    negative_start = evidence.span.rindex(negative_span)
    negative = case.hard_negatives[0].model_copy(
        update={
            "document_id": evidence.document_id,
            "block_id": evidence.block_id,
            "page_index": evidence.page_index,
            "page_number": evidence.page_number,
            "start_char": negative_start,
            "end_char": negative_start + len(negative_span),
            "span": negative_span,
        }
    )
    drifted_case = case.model_copy(update={"hard_negatives": (negative,)})
    drifted_dataset = dataset.model_copy(update={"cases": (drifted_case,)})

    with pytest.raises(
        GoldDatasetIntegrityError,
        match="shares current Child coverage",
    ):
        validate_dataset_artifacts(
            drifted_dataset,
            document_irs={DOCUMENT_ID: document_ir},
            chunk_sets={DOCUMENT_ID: chunk_set},
        )


def test_dataset_parser_rejects_noncanonical_bytes() -> None:
    dataset, _, _ = _fixture_artifacts()
    payload = canonical_gold_dataset_bytes(dataset)

    with pytest.raises(GoldDatasetIntegrityError, match="not canonical"):
        parse_gold_dataset_bytes(payload + b"\n")


def test_dataset_parser_rejects_invalid_schema() -> None:
    with pytest.raises(GoldDatasetIntegrityError, match=r"schema 1\.0"):
        parse_gold_dataset_bytes(b"{}\n")


def test_lexical_adapter_and_metrics_are_deterministic() -> None:
    dataset, _, chunk_set = _fixture_artifacts()
    config = load_lexical_baseline_config(
        _repository_root()
        / "configs"
        / "eval"
        / "lexical-bm25-smoke-v1.json"
    )
    adapter = LexicalBm25Adapter(
        config=config,
        chunk_sets={DOCUMENT_ID: chunk_set},
        company_codes={DOCUMENT_ID: "TEST"},
    )

    query = "What was revenue metric 100 80?"
    first = adapter.retrieve(query, company_codes=("TEST",))
    second = adapter.retrieve(query, company_codes=("TEST",))

    assert first == second
    assert len(first) == 2
    assert first[0].page_number == 1
    assert "Revenue was 100." in first[0].content_excerpt
    metrics = evaluate_case(dataset.cases[0], first)
    assert metrics.first_relevant_rank == 1
    assert metrics.recall_at_5 == 1
    assert metrics.reciprocal_rank == 1
    assert metrics.hard_negative_outranked_positive is False

    reversed_results = tuple(
        result.model_copy(update={"rank": index})
        for index, result in enumerate(reversed(first[:2]), start=1)
    )
    reversed_metrics = evaluate_case(dataset.cases[0], reversed_results)
    assert reversed_metrics.hard_negative_outranked_positive is True
    assert "HARD_NEGATIVE_OUTRANKED" in reversed_metrics.failure_codes

    negative_only = (
        first[1].model_copy(update={"rank": 1}),
    )
    negative_only_metrics = evaluate_case(dataset.cases[0], negative_only)
    assert negative_only_metrics.first_relevant_rank is None
    assert negative_only_metrics.first_hard_negative_rank == 1
    assert negative_only_metrics.hard_negative_outranked_positive is True


def test_metrics_do_not_double_count_duplicate_retrieved_evidence() -> None:
    dataset, _, chunk_set = _fixture_artifacts()
    config = load_lexical_baseline_config(
        _repository_root()
        / "configs"
        / "eval"
        / "lexical-bm25-smoke-v1.json"
    )
    adapter = LexicalBm25Adapter(
        config=config,
        chunk_sets={DOCUMENT_ID: chunk_set},
        company_codes={DOCUMENT_ID: "TEST"},
    )
    first_result = adapter.retrieve(
        "What was revenue metric 100 80?",
        company_codes=("TEST",),
    )[0]
    duplicate_results = (
        first_result,
        first_result.model_copy(update={"rank": 2}),
    )

    metrics = evaluate_case(dataset.cases[0], duplicate_results)

    assert metrics.covered_evidence_at_5 == 1
    assert metrics.covered_evidence_at_10 == 1
    assert metrics.recall_at_5 == 1
    assert metrics.ndcg_at_10 == 1


def test_empty_retrieval_results_are_explicit_zero_failures() -> None:
    dataset, _, _ = _fixture_artifacts()

    metrics = evaluate_case(dataset.cases[0], ())

    assert metrics.returned_result_count == 0
    assert metrics.recall_at_5 == 0
    assert metrics.recall_at_10 == 0
    assert metrics.reciprocal_rank == 0
    assert metrics.ndcg_at_10 == 0
    assert metrics.hard_negative_outranked_positive is False
    assert metrics.failure_codes == (
        "NO_RESULTS",
        "MISS_AT_5",
        "NO_RELEVANT_IN_TOP_10",
    )


def test_tokenizer_exposes_cjk_and_normalizes_english_inflections() -> None:
    tokens = tokenize_lexical_text("Services increased；苹果回购")

    assert "service" in tokens
    assert "increase" in tokens
    assert "苹果" in tokens
    assert "回购" in tokens


def test_report_parser_rejects_run_identity_drift() -> None:
    report = load_retrieval_eval_report(
        _repository_root()
        / "data"
        / "eval"
        / "runs"
        / "lexical-bm25-smoke-v1.json"
    )
    drifted = report.model_copy(update={"run_id": "f" * 64})
    payload = canonical_retrieval_eval_report_bytes(drifted)

    with pytest.raises(EvalReportIntegrityError, match=r"schema 1\.0"):
        parse_retrieval_eval_report_bytes(payload)


def test_report_parser_rejects_invalid_and_noncanonical_bytes() -> None:
    with pytest.raises(EvalReportIntegrityError, match=r"schema 1\.0"):
        parse_retrieval_eval_report_bytes(b"{}\n")

    report = load_retrieval_eval_report(
        _repository_root()
        / "data"
        / "eval"
        / "runs"
        / "lexical-bm25-smoke-v1.json"
    )
    payload = canonical_retrieval_eval_report_bytes(report)
    with pytest.raises(EvalReportIntegrityError, match="not canonical"):
        parse_retrieval_eval_report_bytes(payload + b"\n")


def _fixture_artifacts() -> tuple[GoldDataset, DocumentIR, ChunkSet]:
    config = load_chunk_config(
        _repository_root()
        / "configs"
        / "chunking"
        / "parent-child-v1.json"
    )
    parser_fingerprint = build_parser_fingerprint(
        parser_name="PyMuPDF",
        parser_version="1.28.0",
        parser_config_version="pymupdf-v1",
    )
    first_text = "Revenue was 100. Revenue."
    second_text = "Wrong metric was 80."
    first_block_id = build_block_id(
        document_id=DOCUMENT_ID,
        page_index=0,
        source_block_number=0,
    )
    second_block_id = build_block_id(
        document_id=DOCUMENT_ID,
        page_index=0,
        source_block_number=1,
    )
    first_bbox = NormalizedRect(x0=0.1, y0=0.1, x1=0.9, y1=0.2)
    second_bbox = NormalizedRect(x0=0.1, y0=0.3, x1=0.9, y1=0.4)
    document_ir = DocumentIR(
        schema_version="1.0",
        document_id=DOCUMENT_ID,
        source_hash=SOURCE_HASH,
        parser_name="PyMuPDF",
        parser_version="1.28.0",
        parser_config_version="pymupdf-v1",
        parser_fingerprint=parser_fingerprint,
        coordinate_system="normalized_top_left",
        parse_status="PARSED",
        preflight=DocumentPreflight(
            page_count=1,
            needs_password=False,
            pdf_page_label_rule_count=0,
            has_pdf_page_labels=False,
        ),
        pages=(
            PageIR(
                page_index=0,
                page_number=1,
                page_label=None,
                width=612,
                height=792,
                source_rotation=0,
                blocks=(
                    BlockIR(
                        block_id=first_block_id,
                        block_type="text",
                        text=first_text,
                        section_path=("Fixture",),
                        bbox=first_bbox,
                        reading_order=0,
                        source_block_number=0,
                    ),
                    BlockIR(
                        block_id=second_block_id,
                        block_type="text",
                        text=second_text,
                        section_path=("Fixture",),
                        bbox=second_bbox,
                        reading_order=1,
                        source_block_number=1,
                    ),
                ),
                quality=PageQuality(
                    extraction_succeeded=True,
                    failure_code=None,
                    text_character_count=len(first_text) + len(second_text),
                    text_block_count=2,
                    image_block_count=0,
                    invalid_bbox_count=0,
                    unsupported_block_count=0,
                    low_text=False,
                ),
            ),
        ),
        artifacts=(),
        parse_quality=1,
        quality_weights=ParserQualityWeights(
            page_success=0.4,
            text_coverage=0.4,
            bbox_validity=0.2,
        ),
        quality_metrics=ParseQualityMetrics(
            semantic_accuracy_evaluated=False,
            page_success_ratio=1,
            text_coverage_ratio=1,
            bbox_validity_ratio=1,
            failed_page_count=0,
            low_text_page_count=0,
            total_text_characters=len(first_text) + len(second_text),
            text_block_count=2,
            image_block_count=0,
            invalid_bbox_count=0,
            unsupported_block_count=0,
        ),
    )
    document_ir_hash = _sha256(canonical_document_ir_bytes(document_ir))
    first_span = ChunkSourceSpan(
        block_id=first_block_id,
        page_index=0,
        page_number=1,
        start_char=0,
        end_char=len(first_text),
        bbox=first_bbox,
        overlap_from_previous=False,
    )
    second_span = ChunkSourceSpan(
        block_id=second_block_id,
        page_index=0,
        page_number=1,
        start_char=0,
        end_char=len(second_text),
        bbox=second_bbox,
        overlap_from_previous=False,
    )
    parent_content = f"{first_text}\n\n{second_text}"
    parent_id = build_parent_chunk_id(
        document_ir_hash=document_ir_hash,
        chunk_config_fingerprint=config.fingerprint,
        ordinal=0,
        content_hash=text_sha256(parent_content),
        source_identity=source_spans_identity((first_span, second_span)),
    )
    child_ids = (
        build_child_chunk_id(
            document_ir_hash=document_ir_hash,
            chunk_config_fingerprint=config.fingerprint,
            ordinal=0,
            content_hash=text_sha256(first_text),
            source_identity=source_spans_identity((first_span,)),
        ),
        build_child_chunk_id(
            document_ir_hash=document_ir_hash,
            chunk_config_fingerprint=config.fingerprint,
            ordinal=1,
            content_hash=text_sha256(second_text),
            source_identity=source_spans_identity((second_span,)),
        ),
    )
    prefix = "\n".join(
        (
            "公司：Test Company",
            "文档：Eval Fixture",
            "发布日期：2026-01-01",
            "章节：Fixture",
            "内容：",
        )
    )
    tokenizer = UnicodeBudgetTokenizer(config.tokenizer)
    children = tuple(
        ChildChunk(
            chunk_id=child_id,
            ordinal=ordinal,
            parent_chunk_id=parent_id,
            section_path=("Fixture",),
            page_index=0,
            page_number=1,
            content_type="paragraph",
            content=content,
            content_hash=text_sha256(content),
            context_prefix=prefix,
            context_prefix_version=config.contextual_prefix.version,
            contextualized_content_hash=text_sha256(f"{prefix}\n{content}"),
            token_count=tokenizer.count(content),
            contextualized_token_count=tokenizer.count(
                f"{prefix}\n{content}"
            ),
            token_count_exact=False,
            primary_block_id=span.block_id,
            source_block_ids=(span.block_id,),
            source_spans=(span,),
            rects=(span.bbox,),
            forced_split=False,
        )
        for ordinal, (child_id, content, span) in enumerate(
            (
                (child_ids[0], first_text, first_span),
                (child_ids[1], second_text, second_span),
            )
        )
    )
    parent_units = tokenizer.count(parent_content)
    child_units = [tokenizer.count(child.content) for child in children]
    contextualized_units = [
        tokenizer.count(f"{child.context_prefix}\n{child.content}")
        for child in children
    ]
    source_characters = sum(
        not character.isspace()
        for character in f"{first_text}{second_text}"
    )
    chunk_set = ChunkSet(
        schema_version="1.0",
        document_id=DOCUMENT_ID,
        source_hash=SOURCE_HASH,
        document_ir_hash=document_ir_hash,
        chunk_config_version=config.config_version,
        chunk_config_fingerprint=config.fingerprint,
        strategy=config.strategy,
        tokenizer_name=config.tokenizer.name,
        tokenizer_version=config.tokenizer.version,
        exact_model_tokens=False,
        context_prefix_version=config.contextual_prefix.version,
        excluded_boilerplate_block_ids=(),
        parents=(
            ParentChunk(
                parent_chunk_id=parent_id,
                ordinal=0,
                section_path=("Fixture",),
                content_type="section",
                content=parent_content,
                content_hash=text_sha256(parent_content),
                token_count=parent_units,
                token_count_exact=False,
                page_start=1,
                page_end=1,
                source_spans=(first_span, second_span),
                child_chunk_ids=child_ids,
            ),
        ),
        children=children,
        metrics=ChunkSetMetrics(
            source_text_block_count=2,
            included_text_block_count=2,
            excluded_boilerplate_block_count=0,
            ignored_image_block_count=0,
            parent_count=1,
            child_count=2,
            recursive_split_count=0,
            forced_overlap_child_count=0,
            undersized_child_count=2,
            minimum_parent_units=parent_units,
            average_parent_units=parent_units,
            maximum_parent_units=parent_units,
            minimum_child_units=min(child_units),
            average_child_units=sum(child_units) / len(child_units),
            maximum_child_units=max(child_units),
            maximum_contextualized_child_units=max(contextualized_units),
            source_non_whitespace_characters=source_characters,
            represented_non_whitespace_characters=source_characters,
            represented_source_character_ratio=1,
            exact_model_tokens=False,
        ),
    )
    chunk_set_hash = _sha256(canonical_chunk_set_bytes(chunk_set))
    case = GoldQueryCase(
        case_id="revenue_case",
        question="What was revenue 100?",
        language="en",
        query_type="amount",
        expected_status="ANSWERABLE",
        split="development",
        query_filters=GoldQueryFilters(company_codes=("TEST",)),
        relevant_document_ids=(DOCUMENT_ID,),
        required_evidence=(
            GoldEvidence(
                evidence_id="evidence_revenue",
                document_id=DOCUMENT_ID,
                block_id=first_block_id,
                artifact_id=None,
                page_index=0,
                page_number=1,
                start_char=0,
                end_char=len(first_text),
                span=first_text,
                relevance_grade=3,
                annotation="Exact revenue sentence for the synthetic fixture.",
            ),
        ),
        hard_negatives=(
            HardNegative(
                negative_id="negative_wrong_metric",
                negative_type="same_period_wrong_metric",
                rationale="The value belongs to a different metric.",
                confusable_with_evidence_ids=("evidence_revenue",),
                document_id=DOCUMENT_ID,
                block_id=second_block_id,
                artifact_id=None,
                page_index=0,
                page_number=1,
                start_char=0,
                end_char=len(second_text),
                span=second_text,
            ),
        ),
        tags=("finance", "hard_negative"),
        leakage_group="fixture_revenue",
        near_duplicate_group=None,
        annotation_rationale="Synthetic case used to verify stable evidence metrics.",
    )
    dataset = GoldDataset(
        schema_version="1.0",
        dataset_id="fixture_dataset",
        dataset_version="fixture_dataset_v1",
        created_on=date(2026, 8, 2),
        annotation_policy_version="stable-evidence-v1",
        lifecycle="FOUNDATION",
        scope="single_public_filing",
        split_policy="development_only_single_document_fixture",
        source_documents=(
            DatasetSourceDocument(
                document_id=DOCUMENT_ID,
                company_code="TEST",
                title="Eval Fixture",
                source_hash=SOURCE_HASH,
                document_ir_hash=document_ir_hash,
                parser_fingerprint=parser_fingerprint,
                chunk_set_hash=chunk_set_hash,
                chunk_config_fingerprint=config.fingerprint,
            ),
        ),
        cases=(case,),
        smoke_case_ids=(case.case_id,),
        case_count=1,
        hard_negative_count=1,
        stable_evidence_labels=True,
        production_candidate_selection_eligible=False,
        limitations=("Synthetic unit-test fixture only.",),
    )
    return dataset, document_ir, chunk_set


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[4]


def _sha256(payload: bytes) -> str:
    import hashlib

    return hashlib.sha256(payload).hexdigest()
