"""Deterministic non-production lexical retrieval Adapter for Eval plumbing."""

import hashlib
import json
import math
import unicodedata
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal

from alphalens_core.chunks import CHILD_CHUNK_ID_PATTERN, ChunkSet
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

_ENGLISH_MINIMAL_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "as",
        "at",
        "be",
        "by",
        "did",
        "do",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "the",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "why",
        "with",
    }
)


class LexicalConfigError(ValueError):
    """Raised when a committed lexical baseline config cannot be trusted."""


class RetrievalModel(BaseModel):
    """Base class for immutable strict retrieval values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class LexicalBaselineConfig(RetrievalModel):
    """Complete versioned identity of the dependency-free BM25 smoke Adapter."""

    schema_version: Literal["1.0"]
    config_version: Literal["lexical-bm25-smoke-v1"]
    adapter: Literal["lexical_bm25"]
    text_field: Literal["contextualized_content"]
    tokenizer_version: Literal["unicode-word-cjk-bigram-enlight-v1"]
    stop_word_profile: Literal["english-minimal-v1"]
    query_term_frequency: Literal["binary"]
    k1: float = Field(gt=0, le=5)
    b: float = Field(ge=0, le=1)
    top_k: int = Field(ge=10, le=100)
    minimum_score: float = Field(ge=0)
    score_precision_decimals: Literal[12]
    production_retriever: Literal[False]
    semantic_model_used: Literal[False]
    production_candidate_models_evaluated: Literal[False]
    retrieval_quality_claimable: Literal[False]
    purpose: Literal["PIPELINE_SMOKE"]

    @property
    def fingerprint(self) -> str:
        """Return the full-content configuration identity."""

        return hashlib.sha256(canonical_lexical_config_bytes(self)).hexdigest()


class RetrievedSourceSpan(RetrievalModel):
    """Compact stable source range carried into an Eval report."""

    block_id: str
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=1)


class RankedRetrievalResult(RetrievalModel):
    """One deterministic ranked Child result."""

    rank: int = Field(ge=1)
    score: float
    chunk_id: str = Field(pattern=CHILD_CHUNK_ID_PATTERN)
    parent_chunk_id: str
    document_id: str
    company_code: str
    page_number: int = Field(ge=1)
    section_path: tuple[str, ...] = Field(min_length=1)
    source_spans: tuple[RetrievedSourceSpan, ...] = Field(min_length=1)
    content_excerpt: str = Field(min_length=1, max_length=320)

    @model_validator(mode="after")
    def validate_score(self) -> "RankedRetrievalResult":
        if not math.isfinite(self.score):
            raise ValueError("retrieval score must be finite")
        return self


class _CorpusRecord:
    """Internal immutable lexical corpus entry."""

    __slots__ = (
        "chunk_id",
        "company_code",
        "document_id",
        "document_length",
        "page_number",
        "parent_chunk_id",
        "section_path",
        "source_spans",
        "term_frequencies",
        "text",
    )

    def __init__(
        self,
        *,
        chunk_id: str,
        parent_chunk_id: str,
        document_id: str,
        company_code: str,
        page_number: int,
        section_path: tuple[str, ...],
        source_spans: tuple[RetrievedSourceSpan, ...],
        text: str,
        term_frequencies: Counter[str],
    ) -> None:
        self.chunk_id = chunk_id
        self.parent_chunk_id = parent_chunk_id
        self.document_id = document_id
        self.company_code = company_code
        self.page_number = page_number
        self.section_path = section_path
        self.source_spans = source_spans
        self.text = text
        self.term_frequencies = term_frequencies
        self.document_length = sum(term_frequencies.values())


class LexicalBm25Adapter:
    """Ranks canonical Child content without reading any Gold labels."""

    def __init__(
        self,
        *,
        config: LexicalBaselineConfig,
        chunk_sets: Mapping[str, ChunkSet],
        company_codes: Mapping[str, str],
    ) -> None:
        if set(chunk_sets) != set(company_codes):
            raise ValueError(
                "ChunkSet and company-code document identities must match."
            )
        self._config = config
        self._records = self._build_records(chunk_sets, company_codes)
        if not self._records:
            raise ValueError("lexical corpus must contain at least one Child")
        self._average_document_length = math.fsum(
            record.document_length for record in self._records
        ) / len(self._records)
        self._document_frequencies = self._build_document_frequencies(
            self._records
        )

    @property
    def config(self) -> LexicalBaselineConfig:
        return self._config

    def retrieve(
        self,
        question: str,
        *,
        company_codes: Sequence[str],
    ) -> tuple[RankedRetrievalResult, ...]:
        """Return positive-score results with deterministic tie breaking."""

        query_terms = tuple(dict.fromkeys(tokenize_lexical_text(question)))
        if not query_terms:
            return ()
        allowed_companies = set(company_codes)
        scores: list[tuple[float, _CorpusRecord]] = []
        for record in self._records:
            if record.company_code not in allowed_companies:
                continue
            score = self._score_record(record, query_terms)
            if score > self._config.minimum_score:
                scores.append((score, record))
        scores.sort(key=lambda item: (-item[0], item[1].chunk_id))

        results: list[RankedRetrievalResult] = []
        for rank, (score, record) in enumerate(
            scores[: self._config.top_k],
            start=1,
        ):
            results.append(
                RankedRetrievalResult(
                    rank=rank,
                    score=round(
                        score,
                        self._config.score_precision_decimals,
                    ),
                    chunk_id=record.chunk_id,
                    parent_chunk_id=record.parent_chunk_id,
                    document_id=record.document_id,
                    company_code=record.company_code,
                    page_number=record.page_number,
                    section_path=record.section_path,
                    source_spans=record.source_spans,
                    content_excerpt=_content_excerpt(record.text),
                )
            )
        return tuple(results)

    def _score_record(
        self,
        record: _CorpusRecord,
        query_terms: tuple[str, ...],
    ) -> float:
        score = 0.0
        total_documents = len(self._records)
        length_ratio = (
            record.document_length / self._average_document_length
            if self._average_document_length > 0
            else 0
        )
        for term in query_terms:
            term_frequency = record.term_frequencies.get(term, 0)
            if term_frequency == 0:
                continue
            document_frequency = self._document_frequencies[term]
            inverse_document_frequency = math.log(
                1
                + (
                    total_documents
                    - document_frequency
                    + 0.5
                )
                / (document_frequency + 0.5)
            )
            denominator = term_frequency + self._config.k1 * (
                1 - self._config.b + self._config.b * length_ratio
            )
            score += inverse_document_frequency * (
                term_frequency * (self._config.k1 + 1)
            ) / denominator
        return score

    @staticmethod
    def _build_records(
        chunk_sets: Mapping[str, ChunkSet],
        company_codes: Mapping[str, str],
    ) -> tuple[_CorpusRecord, ...]:
        records: list[_CorpusRecord] = []
        for document_id in sorted(chunk_sets):
            chunk_set = chunk_sets[document_id]
            if chunk_set.document_id != document_id:
                raise ValueError("ChunkSet mapping key conflicts with document_id")
            for child in chunk_set.children:
                text = f"{child.context_prefix}\n{child.content}"
                records.append(
                    _CorpusRecord(
                        chunk_id=child.chunk_id,
                        parent_chunk_id=child.parent_chunk_id,
                        document_id=document_id,
                        company_code=company_codes[document_id],
                        page_number=child.page_number,
                        section_path=child.section_path,
                        source_spans=tuple(
                            RetrievedSourceSpan(
                                block_id=source_span.block_id,
                                page_index=source_span.page_index,
                                page_number=source_span.page_number,
                                start_char=source_span.start_char,
                                end_char=source_span.end_char,
                            )
                            for source_span in child.source_spans
                        ),
                        text=text,
                        term_frequencies=Counter(
                            tokenize_lexical_text(text)
                        ),
                    )
                )
        return tuple(records)

    @staticmethod
    def _build_document_frequencies(
        records: tuple[_CorpusRecord, ...],
    ) -> Counter[str]:
        frequencies: Counter[str] = Counter()
        for record in records:
            frequencies.update(record.term_frequencies)
        return Counter(
            {
                term: sum(
                    term in record.term_frequencies
                    for record in records
                )
                for term in frequencies
            }
        )


def load_lexical_baseline_config(path: Path) -> LexicalBaselineConfig:
    """Load one strict committed lexical baseline configuration."""

    resolved_path = path.expanduser().resolve()
    if not resolved_path.is_file():
        raise LexicalConfigError(
            f"Lexical baseline config {resolved_path} does not exist."
        )
    try:
        payload = json.loads(resolved_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise LexicalConfigError(
            f"Lexical baseline config {resolved_path} is not valid UTF-8 JSON."
        ) from error
    try:
        return LexicalBaselineConfig.model_validate(payload)
    except ValidationError as error:
        raise LexicalConfigError(
            f"Lexical baseline config {resolved_path} does not satisfy schema 1.0."
        ) from error


def canonical_lexical_config_bytes(
    config: LexicalBaselineConfig,
) -> bytes:
    """Serialize the full baseline config for stable fingerprinting."""

    payload = json.dumps(
        config.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def tokenize_lexical_text(text: str) -> tuple[str, ...]:
    """Tokenize Latin words and CJK unigram/bigrams deterministically."""

    normalized = unicodedata.normalize("NFKC", text).casefold()
    tokens: list[str] = []
    word_buffer: list[str] = []
    cjk_buffer: list[str] = []

    def flush_word() -> None:
        if not word_buffer:
            return
        token = _light_english_stem("".join(word_buffer))
        if token and token not in _ENGLISH_MINIMAL_STOP_WORDS:
            tokens.append(token)
        word_buffer.clear()

    def flush_cjk() -> None:
        if not cjk_buffer:
            return
        tokens.extend(cjk_buffer)
        tokens.extend(
            "".join(cjk_buffer[index : index + 2])
            for index in range(len(cjk_buffer) - 1)
        )
        cjk_buffer.clear()

    for character in normalized:
        if _is_cjk(character):
            flush_word()
            cjk_buffer.append(character)
        elif character.isalnum():
            flush_cjk()
            word_buffer.append(character)
        else:
            flush_word()
            flush_cjk()
    flush_word()
    flush_cjk()
    return tuple(tokens)


def corpus_identity(
    chunk_sets: Mapping[str, ChunkSet],
) -> str:
    """Hash exact canonical ChunkSet bytes in document-ID order."""

    payload = {
        document_id: hashlib.sha256(
            _canonical_chunk_set_bytes(chunk_sets[document_id])
        ).hexdigest()
        for document_id in sorted(chunk_sets)
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _canonical_chunk_set_bytes(chunk_set: ChunkSet) -> bytes:
    payload = json.dumps(
        chunk_set.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def _light_english_stem(token: str) -> str:
    if len(token) <= 3 or token.isdigit():
        return token
    if token.endswith("ies") and len(token) > 4:
        return f"{token[:-3]}y"
    if token.endswith("ed") and len(token) > 4:
        if token[:-1].endswith("e"):
            return token[:-1]
        return token[:-2]
    if token.endswith("ing") and len(token) > 5:
        return token[:-3]
    if token.endswith(("sses", "xes", "zes", "ches", "shes")) and len(token) > 4:
        return token[:-2]
    if token.endswith("s") and not token.endswith("ss") and len(token) > 3:
        return token[:-1]
    return token


def _is_cjk(character: str) -> bool:
    code_point = ord(character)
    return (
        0x3400 <= code_point <= 0x4DBF
        or 0x4E00 <= code_point <= 0x9FFF
        or 0xF900 <= code_point <= 0xFAFF
        or 0x20000 <= code_point <= 0x2FA1F
    )


def _content_excerpt(text: str) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= 320:
        return normalized
    return f"{normalized[:319]}…"
