"""Validate and project committed retrieval Eval artifacts."""

from collections import Counter
from pathlib import Path
from typing import Literal, cast

from alphalens_core.embeddings import EmbeddingCandidateRegistry
from alphalens_core.temporal import (
    TemporalCorpusError,
    TemporalCorpusManifest,
    load_temporal_corpus,
)
from alphalens_eval import (
    AggregateRetrievalMetrics,
    EmbeddingModelSelectionConfig,
    EmbeddingModelSelectionReport,
    EmbeddingSelectionError,
    EmbeddingSelectionIntegrityError,
    EvalReportError,
    GoldDataset,
    GoldDatasetError,
    GoldQueryCase,
    RetrievalEvalReport,
    evaluate_case,
    evaluate_foundation_gate,
    load_embedding_selection_config,
    load_embedding_selection_report,
    load_gold_dataset,
    load_retrieval_eval_report,
    select_foundation_candidate,
    validate_dataset_temporal_corpus,
    validate_embedding_selection_report_config,
)
from alphalens_eval.report import CaseRetrievalMetrics

from alphalens_api.evaluations.schemas import (
    EmbeddingSelectionArtifactDetail,
    EmbeddingSelectionCandidateDetail,
    EmbeddingSelectionCapabilityBoundaryDetail,
    EmbeddingSelectionDecisionDetail,
    EmbeddingSelectionFoundationDetail,
    EmbeddingSelectionLexicalReferenceDetail,
    EmbeddingSelectionObservationDetail,
    EmbeddingSelectionPolicyDetail,
    EmbeddingSelectionRuntimeProfileDetail,
    EmbeddingSelectionSourceDetail,
    EvaluationCountDetail,
    RetrievalEvalBaselineDetail,
    RetrievalEvalCandidateGateDetail,
    RetrievalEvalDatasetDetail,
    RetrievalEvalFoundationDetail,
    RetrievalEvalLanguageSliceDetail,
    RetrievalMetricDetail,
)


class RetrievalEvalFoundationIntegrityError(RuntimeError):
    """Raised when committed Dataset, report, or candidate gate drift."""


class EmbeddingSelectionFoundationIntegrityError(RuntimeError):
    """Raised with a stable public code when one M8 identity drifts."""

    def __init__(
        self,
        *,
        code: str,
        public_message: str,
        internal_message: str,
    ) -> None:
        super().__init__(internal_message)
        self.code = code
        self.public_message = public_message


class RetrievalEvalFoundationService:
    """Expose a compact projection only after complete identity validation."""

    def __init__(
        self,
        *,
        dataset_path: Path,
        report_path: Path,
        candidate_registry: EmbeddingCandidateRegistry,
    ) -> None:
        self._dataset_path = dataset_path
        self._report_path = report_path
        self._candidate_registry = candidate_registry

    def get_foundation(self) -> RetrievalEvalFoundationDetail:
        """Load, cross-check, and project the committed M6 artifacts."""

        try:
            dataset = load_gold_dataset(self._dataset_path)
            report = load_retrieval_eval_report(self._report_path)
        except (GoldDatasetError, EvalReportError) as error:
            raise RetrievalEvalFoundationIntegrityError(
                "Retrieval Eval Dataset or report cannot be verified."
            ) from error

        registry = self._candidate_registry
        if (
            report.dataset_id != dataset.dataset_id
            or report.dataset_version != dataset.dataset_version
            or report.dataset_fingerprint != dataset.fingerprint
            or report.dataset_split_policy != dataset.split_policy
            or tuple(case.case_id for case in report.cases)
            != tuple(case.case_id for case in dataset.cases)
        ):
            raise RetrievalEvalFoundationIntegrityError(
                "Retrieval Eval report conflicts with the committed Dataset."
            )
        recomputed_cases = tuple(
            evaluate_case(dataset_case, report_case.results)
            for dataset_case, report_case in zip(
                dataset.cases,
                report.cases,
                strict=True,
            )
        )
        if recomputed_cases != report.cases:
            raise RetrievalEvalFoundationIntegrityError(
                "Retrieval Eval case metrics conflict with stable Gold labels."
            )
        expected_sources = tuple(
            (
                source.document_id,
                source.source_hash,
                source.document_ir_hash,
                source.chunk_set_hash,
                source.chunk_config_fingerprint,
            )
            for source in dataset.source_documents
        )
        report_sources = tuple(
            (
                source.document_id,
                source.source_hash,
                source.document_ir_hash,
                source.chunk_set_hash,
                source.chunk_config_fingerprint,
            )
            for source in report.source_identities
        )
        if report_sources != expected_sources:
            raise RetrievalEvalFoundationIntegrityError(
                "Retrieval Eval report conflicts with source artifact identities."
            )
        if (
            not registry.gold_dataset_available
            or registry.gold_dataset_id != dataset.dataset_id
            or registry.gold_dataset_version != dataset.dataset_version
            or registry.gold_dataset_fingerprint != dataset.fingerprint
            or registry.gold_dataset_status
            != "FOUNDATION_DEVELOPMENT_ONLY"
            or registry.selection_eligible
            or registry.production_candidate_evaluation_completed
            or registry.selected_candidate_id is not None
        ):
            raise RetrievalEvalFoundationIntegrityError(
                "Embedding candidate gate conflicts with the Eval Dataset."
            )
        if (
            report.production_candidate_models_evaluated
            or report.retrieval_quality_claimable
            or report.selection_eligible_dataset
            or report.retriever.production_retriever
            or report.retriever.semantic_model_used
        ):
            raise RetrievalEvalFoundationIntegrityError(
                "M6 report contains an unsupported production-quality claim."
            )
        if dataset.split_policy != "development_only_single_document_fixture":
            raise RetrievalEvalFoundationIntegrityError(
                "M6 API supports only the development-only foundation Dataset."
            )

        language_slices = tuple(
            RetrievalEvalLanguageSliceDetail(
                language=cast(
                    Literal["en", "zh-CN"],
                    metric_slice.value,
                ),
                metrics=_metric_detail(metric_slice.metrics),
            )
            for metric_slice in report.slices
            if metric_slice.dimension == "language"
        )
        if tuple(item.language for item in language_slices) != ("en", "zh-CN"):
            raise RetrievalEvalFoundationIntegrityError(
                "M6 report must expose deterministic English and Chinese slices."
            )

        language_counts = Counter(case.language for case in dataset.cases)
        split_counts = Counter(case.split for case in dataset.cases)
        return RetrievalEvalFoundationDetail(
            status="FOUNDATION_READY",
            dataset=RetrievalEvalDatasetDetail(
                dataset_id=dataset.dataset_id,
                dataset_version=dataset.dataset_version,
                fingerprint=dataset.fingerprint,
                lifecycle=dataset.lifecycle,
                scope="single_public_filing",
                split_policy=dataset.split_policy,
                case_count=len(dataset.cases),
                smoke_case_count=len(dataset.smoke_case_ids),
                hard_negative_count=sum(
                    len(case.hard_negatives) for case in dataset.cases
                ),
                language_counts=tuple(
                    EvaluationCountDetail(label=label, count=count)
                    for label, count in sorted(language_counts.items())
                ),
                split_counts=tuple(
                    EvaluationCountDetail(label=label, count=count)
                    for label, count in sorted(split_counts.items())
                ),
                stable_evidence_labels=True,
                production_candidate_selection_eligible=False,
            ),
            baseline=RetrievalEvalBaselineDetail(
                run_id=report.run_id,
                executed_on=report.executed_on,
                purpose=report.purpose,
                adapter=report.retriever.adapter,
                config_version=report.retriever.config_version,
                config_fingerprint=report.retriever.fingerprint,
                top_k=report.retriever.top_k,
                metrics=_metric_detail(report.aggregate),
                production_retriever=False,
                semantic_model_used=False,
                production_candidate_models_evaluated=False,
                retrieval_quality_claimable=False,
            ),
            language_slices=language_slices,
            candidate_gate=RetrievalEvalCandidateGateDetail(
                registry_version=registry.registry_version,
                registry_fingerprint=registry.fingerprint,
                selection_status=registry.selection_status,
                selected_candidate_id=None,
                gold_dataset_available=True,
                gold_dataset_status=registry.gold_dataset_status,
                selection_eligible=False,
                production_candidate_evaluation_completed=False,
                candidate_model_ids=tuple(
                    candidate.model_id for candidate in registry.candidates
                ),
            ),
            limitations=tuple(
                dict.fromkeys((*dataset.limitations, *report.limitations))
            ),
        )


class EmbeddingSelectionFoundationService:
    """Cross-validate and project the immutable M8 selection result."""

    def __init__(
        self,
        *,
        config_path: Path,
        report_path: Path,
        lexical_reference_path: Path,
        dataset_path: Path,
        corpus_path: Path,
    ) -> None:
        self._config_path = config_path
        self._report_path = report_path
        self._lexical_reference_path = lexical_reference_path
        self._dataset_path = dataset_path
        self._corpus_path = corpus_path

    def get_foundation(self) -> EmbeddingSelectionFoundationDetail:
        """Return M8 only after config, labels, metrics, and gates agree."""

        config = self._load_config()
        report = self._load_report()
        lexical_reference = self._load_lexical_reference()
        dataset = self._load_dataset()
        corpus = self._load_corpus()

        self._validate_gate_derivations(report=report, config=config)
        try:
            validate_embedding_selection_report_config(report, config)
        except EmbeddingSelectionIntegrityError as error:
            raise _embedding_selection_error(
                code="embedding_selection_config_report_drift",
                public_message=(
                    "冻结配置与候选模型评测报告的身份无法相互验证。"
                ),
                internal_message=(
                    "M8 report conflicts with its frozen experiment config."
                ),
            ) from error

        try:
            temporal_validation = validate_dataset_temporal_corpus(
                dataset,
                corpus=corpus,
            )
        except (GoldDatasetError, TemporalCorpusError) as error:
            raise _embedding_selection_error(
                code="embedding_selection_dataset_drift",
                public_message=(
                    "M8 Dataset 与冻结时序语料的来源或 Split 身份发生漂移。"
                ),
                internal_message=(
                    "M8 Dataset does not match the frozen temporal corpus."
                ),
            ) from error

        if (
            config.dataset.dataset_id != dataset.dataset_id
            or config.dataset.dataset_version != dataset.dataset_version
            or config.dataset.dataset_fingerprint != dataset.fingerprint
            or report.dataset != config.dataset
            or config.corpus.corpus_id != corpus.corpus_id
            or config.corpus.corpus_version != corpus.corpus_version
            or config.corpus.corpus_fingerprint != corpus.fingerprint
            or report.corpus != config.corpus
        ):
            raise _embedding_selection_error(
                code="embedding_selection_dataset_drift",
                public_message=(
                    "M8 Dataset、Corpus、配置与报告的身份发生漂移。"
                ),
                internal_message=(
                    "M8 source identities conflict across committed artifacts."
                ),
            )

        self._validate_lexical_reference(
            report=report,
            config=config,
            dataset=dataset,
            lexical_reference=lexical_reference,
        )
        self._validate_candidate_cases(
            report=report,
            config=config,
            dataset=dataset,
            corpus_document_count=corpus.document_count,
        )

        child_counts = {
            candidate.observation.child_count
            for candidate in report.candidates
        }
        if len(child_counts) != 1:
            raise _embedding_selection_error(
                code="embedding_selection_runtime_drift",
                public_message="两个候选模型使用的 Child 语料规模不一致。",
                internal_message=(
                    "Candidate runtime observations disagree on child count."
                ),
            )
        child_count = next(iter(child_counts))
        selected_candidate_id = report.decision.selected_candidate_id
        candidate_config_by_id = {
            candidate.candidate_id: candidate
            for candidate in config.candidates
        }
        candidates = tuple(
            EmbeddingSelectionCandidateDetail(
                candidate_id=cast(
                    Literal["bge-m3", "qwen3-embedding-0.6b"],
                    candidate.candidate_id,
                ),
                model_id=candidate.model_id,
                model_revision=candidate.model_revision,
                tokenizer_revision=candidate.tokenizer_revision,
                candidate_config_fingerprint=(
                    candidate.candidate_config_fingerprint
                ),
                runtime_fingerprint=candidate.runtime.runtime_fingerprint,
                pooling=candidate_config_by_id[candidate.candidate_id].pooling,
                query_instruction_applied=(
                    candidate_config_by_id[
                        candidate.candidate_id
                    ].query_instruction
                    is not None
                ),
                runtime_identity_verified=True,
                development=_metric_detail(candidate.development.metrics),
                held_out=_metric_detail(candidate.held_out.metrics),
                held_out_chinese_recall_at_10=(
                    candidate.gate.held_out_chinese_recall_at_10
                ),
                gate_status=(
                    "PASSED" if candidate.gate.passed else "FAILED"
                ),
                gate_passed=candidate.gate.passed,
                gate_failure_reasons=candidate.gate.failure_reasons,
                selected_for_indexing=(
                    candidate.candidate_id == selected_candidate_id
                ),
                observation=EmbeddingSelectionObservationDetail(
                    document_count=candidate.observation.document_count,
                    child_count=candidate.observation.child_count,
                    maximum_document_tokens=(
                        candidate.observation.maximum_document_tokens
                    ),
                    maximum_query_tokens=(
                        candidate.observation.maximum_query_tokens
                    ),
                    truncated_input_count=0,
                    embedding_seconds=candidate.observation.embedding_seconds,
                    query_embedding_seconds=(
                        candidate.observation.query_embedding_seconds
                    ),
                    retrieval_seconds=(
                        candidate.observation.retrieval_seconds
                    ),
                    contexts_per_second=(
                        candidate.observation.contexts_per_second
                    ),
                    cache_created_document_count=(
                        candidate.observation.cache_created_document_count
                    ),
                    cache_reused_document_count=(
                        candidate.observation.cache_reused_document_count
                    ),
                ),
            )
            for candidate in report.candidates
        )

        first_candidate_config = config.candidates[0]
        return EmbeddingSelectionFoundationDetail(
            status="EMBEDDING_SELECTION_RECORDED",
            artifact=EmbeddingSelectionArtifactDetail(
                report_id=report.report_id,
                report_version=report.report_version,
                run_id=report.run_id,
                report_fingerprint=report.fingerprint,
                executed_on=report.executed_on,
                experiment_commit=report.experiment_commit,
                config_version=config.config_version,
                config_fingerprint=config.fingerprint,
                lexical_reference_run_id=report.lexical_reference_run_id,
            ),
            source=EmbeddingSelectionSourceDetail(
                corpus_id=corpus.corpus_id,
                corpus_version=corpus.corpus_version,
                corpus_fingerprint=corpus.fingerprint,
                dataset_id=dataset.dataset_id,
                dataset_version=dataset.dataset_version,
                dataset_fingerprint=dataset.fingerprint,
                split_policy="company_event_chain_isolated_v1",
                document_count=corpus.document_count,
                child_count=child_count,
                case_count=dataset.case_count,
                development_case_count=(
                    temporal_validation.development_case_count
                ),
                held_out_case_count=(
                    temporal_validation.held_out_case_count
                ),
            ),
            runtime_profile=EmbeddingSelectionRuntimeProfileDetail(
                backend=config.runtime.backend,
                execution_provider=config.runtime.execution_provider,
                quantization=config.runtime.quantization,
                target_isa_profile=config.runtime.target_isa_profile,
                dimensions=first_candidate_config.dimensions,
                maximum_input_tokens=first_candidate_config.max_length,
                batch_size=config.runtime.batch_size,
                top_k=config.runtime.top_k,
                normalized=config.runtime.normalized,
            ),
            lexical_reference=EmbeddingSelectionLexicalReferenceDetail(
                run_id=lexical_reference.run_id,
                adapter=lexical_reference.retriever.adapter,
                metrics=_metric_detail(lexical_reference.aggregate),
                production_retriever=False,
                semantic_model_used=False,
                candidate_gate_participant=False,
            ),
            candidates=candidates,
            selection_policy=EmbeddingSelectionPolicyDetail(
                primary_metric=config.selection_policy.primary_metric,
                tie_breakers=config.selection_policy.tie_breakers,
                minimum_held_out_recall_at_10=(
                    config.selection_policy.minimum_held_out_recall_at_10
                ),
                maximum_held_out_zero_hit_case_count=(
                    config.selection_policy
                    .maximum_held_out_zero_hit_case_count
                ),
                maximum_held_out_hard_negative_outrank_rate=(
                    config.selection_policy
                    .maximum_held_out_hard_negative_outrank_rate
                ),
                minimum_held_out_zh_recall_at_10=(
                    config.selection_policy
                    .minimum_held_out_zh_recall_at_10
                ),
                exact_tie_result=config.selection_policy.exact_tie_result,
            ),
            decision=EmbeddingSelectionDecisionDetail(
                status=report.decision.status,
                selected_candidate_id=selected_candidate_id,
                passing_candidate_ids=report.decision.passing_candidate_ids,
                production_approved=False,
                retrieval_quality_claimable=False,
                rationale=report.decision.rationale,
            ),
            capability_boundary=(
                EmbeddingSelectionCapabilityBoundaryDetail(
                    foundation_model_selection_completed=True,
                    foundation_indexing_candidate_selected=(
                        selected_candidate_id is not None
                    ),
                    production_approved=False,
                    retrieval_quality_claimable=False,
                    final_test_available=False,
                    adversarial_split_available=False,
                    product_retrieval_available=False,
                    reranker_evaluated=False,
                    online_latency_measured=False,
                    runtime_observation_scope=(
                        "single_local_cpu_cache_build"
                    ),
                )
            ),
            limitations=tuple(
                dict.fromkeys(
                    (
                        *report.limitations,
                        *lexical_reference.limitations,
                    )
                )
            ),
        )

    def _load_config(self) -> EmbeddingModelSelectionConfig:
        try:
            return load_embedding_selection_config(self._config_path)
        except EmbeddingSelectionError as error:
            raise _embedding_selection_error(
                code="embedding_selection_config_artifact_error",
                public_message="M8 冻结配置缺失、损坏或不是规范化 JSON。",
                internal_message="M8 config artifact cannot be verified.",
            ) from error

    def _load_report(self) -> EmbeddingModelSelectionReport:
        try:
            return load_embedding_selection_report(self._report_path)
        except EmbeddingSelectionError as error:
            raise _embedding_selection_error(
                code="embedding_selection_report_artifact_error",
                public_message="M8 候选模型评测报告缺失、损坏或身份无效。",
                internal_message="M8 selection report cannot be verified.",
            ) from error

    def _load_lexical_reference(self) -> RetrievalEvalReport:
        try:
            return load_retrieval_eval_report(
                self._lexical_reference_path
            )
        except EvalReportError as error:
            raise _embedding_selection_error(
                code="embedding_selection_lexical_artifact_error",
                public_message="M8 词法参考报告缺失、损坏或身份无效。",
                internal_message="M8 lexical reference cannot be verified.",
            ) from error

    def _load_dataset(self) -> GoldDataset:
        try:
            return load_gold_dataset(self._dataset_path)
        except GoldDatasetError as error:
            raise _embedding_selection_error(
                code="embedding_selection_dataset_artifact_error",
                public_message="M8 held-out Dataset 缺失、损坏或身份无效。",
                internal_message="M8 held-out Dataset cannot be verified.",
            ) from error

    def _load_corpus(self) -> TemporalCorpusManifest:
        try:
            return load_temporal_corpus(self._corpus_path)
        except TemporalCorpusError as error:
            raise _embedding_selection_error(
                code="embedding_selection_corpus_artifact_error",
                public_message="M8 冻结时序语料缺失、损坏或身份无效。",
                internal_message="M8 temporal corpus cannot be verified.",
            ) from error

    @staticmethod
    def _validate_gate_derivations(
        *,
        report: EmbeddingModelSelectionReport,
        config: EmbeddingModelSelectionConfig,
    ) -> None:
        for candidate in report.candidates:
            expected_gate = evaluate_foundation_gate(
                policy=config.selection_policy,
                held_out=candidate.held_out,
                runtime_identity_verified=(
                    candidate.runtime.runtime_identity_verified
                ),
                truncated_input_count=(
                    candidate.observation.truncated_input_count
                ),
            )
            if candidate.gate != expected_gate:
                raise _embedding_selection_error(
                    code="embedding_selection_gate_drift",
                    public_message=(
                        "候选模型门禁结果与预注册阈值重新计算结果不一致。"
                    ),
                    internal_message=(
                        f"M8 gate drifted for {candidate.candidate_id!r}."
                    ),
                )
        if report.decision != select_foundation_candidate(report.candidates):
            raise _embedding_selection_error(
                code="embedding_selection_gate_drift",
                public_message="M8 最终决策无法由候选门禁与 Tie Breaker 复算。",
                internal_message="M8 selection decision cannot be reproduced.",
            )

    @staticmethod
    def _validate_lexical_reference(
        *,
        report: EmbeddingModelSelectionReport,
        config: EmbeddingModelSelectionConfig,
        dataset: GoldDataset,
        lexical_reference: RetrievalEvalReport,
    ) -> None:
        expected_sources = tuple(
            (
                source.document_id,
                source.source_hash,
                source.document_ir_hash,
                source.chunk_set_hash,
                source.chunk_config_fingerprint,
            )
            for source in dataset.source_documents
        )
        observed_sources = tuple(
            (
                source.document_id,
                source.source_hash,
                source.document_ir_hash,
                source.chunk_set_hash,
                source.chunk_config_fingerprint,
            )
            for source in lexical_reference.source_identities
        )
        if (
            lexical_reference.run_id
            != report.lexical_reference_run_id
            or lexical_reference.executed_on != report.executed_on
            or lexical_reference.dataset_id != dataset.dataset_id
            or lexical_reference.dataset_version != dataset.dataset_version
            or lexical_reference.dataset_fingerprint != dataset.fingerprint
            or lexical_reference.dataset_split_policy
            != dataset.split_policy
            or lexical_reference.retriever.top_k != config.runtime.top_k
            or observed_sources != expected_sources
            or tuple(case.case_id for case in lexical_reference.cases)
            != tuple(case.case_id for case in dataset.cases)
        ):
            raise _embedding_selection_error(
                code="embedding_selection_lexical_reference_drift",
                public_message=(
                    "词法参考与 M8 Report、Dataset 或 Source 身份不一致。"
                ),
                internal_message=(
                    "M8 lexical reference conflicts with committed sources."
                ),
            )
        _validate_report_cases(
            dataset_cases=dataset.cases,
            report_cases=lexical_reference.cases,
            dataset=dataset,
            error_code="embedding_selection_lexical_reference_drift",
            public_message=(
                "词法参考的逐 Case 指标无法由稳定 Evidence 标签复算。"
            ),
        )

    @staticmethod
    def _validate_candidate_cases(
        *,
        report: EmbeddingModelSelectionReport,
        config: EmbeddingModelSelectionConfig,
        dataset: GoldDataset,
        corpus_document_count: int,
    ) -> None:
        development_cases = tuple(
            case for case in dataset.cases if case.split == "development"
        )
        held_out_cases = tuple(
            case for case in dataset.cases if case.split == "held_out"
        )
        config_by_id = {
            candidate.candidate_id: candidate
            for candidate in config.candidates
        }
        for candidate in report.candidates:
            candidate_config = config_by_id[candidate.candidate_id]
            if (
                candidate.observation.document_count
                != corpus_document_count
                or candidate.observation.maximum_document_tokens
                > candidate_config.max_length
                or candidate.observation.maximum_query_tokens
                > candidate_config.max_length
            ):
                raise _embedding_selection_error(
                    code="embedding_selection_runtime_drift",
                    public_message=(
                        "候选模型 Runtime 观察与冻结 Corpus 或 Token 上限不一致。"
                    ),
                    internal_message=(
                        f"M8 runtime observation drifted for "
                        f"{candidate.candidate_id!r}."
                    ),
                )
            _validate_report_cases(
                dataset_cases=development_cases,
                report_cases=candidate.development.cases,
                dataset=dataset,
                error_code="embedding_selection_metric_drift",
                public_message=(
                    "Development 指标无法由稳定 Evidence 标签复算。"
                ),
            )
            _validate_report_cases(
                dataset_cases=held_out_cases,
                report_cases=candidate.held_out.cases,
                dataset=dataset,
                error_code="embedding_selection_metric_drift",
                public_message=(
                    "Held-out 指标无法由稳定 Evidence 标签复算。"
                ),
            )


def _validate_report_cases(
    *,
    dataset_cases: tuple[GoldQueryCase, ...],
    report_cases: tuple[CaseRetrievalMetrics, ...],
    dataset: GoldDataset,
    error_code: str,
    public_message: str,
) -> None:
    if tuple(case.case_id for case in report_cases) != tuple(
        case.case_id for case in dataset_cases
    ):
        raise _embedding_selection_error(
            code=error_code,
            public_message=public_message,
            internal_message="M8 report case order conflicts with Dataset.",
        )
    source_company_by_document = {
        source.document_id: source.company_code
        for source in dataset.source_documents
    }
    for dataset_case, report_case in zip(
        dataset_cases,
        report_cases,
        strict=True,
    ):
        allowed_companies = set(dataset_case.query_filters.company_codes)
        for result in report_case.results:
            source_company = source_company_by_document.get(
                result.document_id
            )
            if (
                source_company is None
                or result.company_code != source_company
                or result.company_code not in allowed_companies
            ):
                raise _embedding_selection_error(
                    code=error_code,
                    public_message=public_message,
                    internal_message=(
                        f"Case {dataset_case.case_id!r} crossed its "
                        "company filter."
                    ),
                )
        if evaluate_case(dataset_case, report_case.results) != report_case:
            raise _embedding_selection_error(
                code=error_code,
                public_message=public_message,
                internal_message=(
                    f"Case metrics drifted for {dataset_case.case_id!r}."
                ),
            )


def _embedding_selection_error(
    *,
    code: str,
    public_message: str,
    internal_message: str,
) -> EmbeddingSelectionFoundationIntegrityError:
    return EmbeddingSelectionFoundationIntegrityError(
        code=code,
        public_message=public_message,
        internal_message=internal_message,
    )


def _metric_detail(
    metrics: AggregateRetrievalMetrics,
) -> RetrievalMetricDetail:
    return RetrievalMetricDetail(
        case_count=metrics.case_count,
        recall_at_5=metrics.recall_at_5,
        recall_at_10=metrics.recall_at_10,
        mrr=metrics.mrr,
        ndcg_at_10=metrics.ndcg_at_10,
        hard_negative_case_count=metrics.hard_negative_case_count,
        hard_negative_outrank_rate=metrics.hard_negative_outrank_rate,
        zero_hit_case_count=metrics.zero_hit_case_count,
        failure_case_count=metrics.failure_case_count,
    )
