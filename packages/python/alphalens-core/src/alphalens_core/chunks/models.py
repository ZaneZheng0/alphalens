"""Deterministic Parent-Child chunk contracts and versioned configuration."""

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from alphalens_core.documents.ir import BLOCK_ID_PATTERN, NormalizedRect
from alphalens_core.documents.models import DOCUMENT_ID_PATTERN, SHA256_PATTERN

CHUNK_CONFIG_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{1,79}$"
PARENT_CHUNK_ID_PATTERN = r"^parent_[0-9a-f]{32}$"
CHILD_CHUNK_ID_PATTERN = r"^chunk_[0-9a-f]{32}$"


class ChunkConfigError(ValueError):
    """Raised when committed ChunkConfig cannot be trusted."""


class ChunkSetIntegrityError(ValueError):
    """Raised when serialized ChunkSet violates its deterministic contract."""


class ChunkModel(BaseModel):
    """Base model for immutable chunk-domain values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class BudgetTokenizerConfig(ChunkModel):
    """Model-independent boundary budget used before embedding selection."""

    name: Literal["unicode-budget"]
    version: Literal["1.0"]
    exact_model_tokens: Literal[False]
    ascii_characters_per_unit: int = Field(ge=1, le=16)


class ChildChunkConfig(ChunkModel):
    """Annual-report Child sizing and forced-split overlap."""

    minimum_units: int = Field(ge=1)
    target_units: int = Field(ge=1)
    maximum_units: int = Field(ge=1)
    forced_split_overlap_units: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_child_sizes(self) -> "ChildChunkConfig":
        if not (self.minimum_units <= self.target_units <= self.maximum_units):
            raise ValueError("child units must satisfy minimum <= target <= maximum")
        if self.forced_split_overlap_units >= self.minimum_units:
            raise ValueError("forced Child overlap must be smaller than minimum Child units")
        return self


class ParentChunkConfig(ChunkModel):
    """Annual-report Parent sizing."""

    minimum_units: int = Field(ge=1)
    target_units: int = Field(ge=1)
    maximum_units: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_parent_sizes(self) -> "ParentChunkConfig":
        if not (self.minimum_units <= self.target_units <= self.maximum_units):
            raise ValueError("parent units must satisfy minimum <= target <= maximum")
        return self


class ContextualPrefixConfig(ChunkModel):
    """Versioned deterministic metadata-prefix labels."""

    version: str = Field(pattern=CHUNK_CONFIG_ID_PATTERN)
    company_label: str = Field(min_length=1, max_length=40)
    document_label: str = Field(min_length=1, max_length=40)
    published_date_label: str = Field(min_length=1, max_length=40)
    section_label: str = Field(min_length=1, max_length=40)
    content_label: str = Field(min_length=1, max_length=40)


class StructureChunkConfig(ChunkModel):
    """Deterministic fallback heading limits."""

    fallback_root_label: str = Field(min_length=1, max_length=120)
    heading_maximum_units: int = Field(ge=1, le=500)
    heading_maximum_characters: int = Field(ge=1, le=1_000)
    heading_maximum_lines: int = Field(ge=1, le=10)
    heading_maximum_words: int = Field(ge=1, le=100)
    following_text_minimum_units: int = Field(ge=1, le=1_000)


class BoilerplateChunkConfig(ChunkModel):
    """Coordinate and repetition rules for conservative boilerplate removal."""

    top_band_end: float = Field(ge=0, le=0.25)
    bottom_band_start: float = Field(ge=0.75, le=1)
    minimum_repeated_pages: int = Field(ge=2)
    minimum_normalized_characters: int = Field(ge=1, le=500)
    minimum_alphabetic_characters: int = Field(ge=1, le=500)

    @model_validator(mode="after")
    def validate_bands(self) -> "BoilerplateChunkConfig":
        if self.top_band_end >= self.bottom_band_start:
            raise ValueError("boilerplate coordinate bands must not overlap")
        return self


class ChunkConfig(ChunkModel):
    """Complete versioned Parent-Child configuration."""

    schema_version: Literal["1.0"]
    config_version: str = Field(pattern=CHUNK_CONFIG_ID_PATTERN)
    strategy: Literal["structure_aware_parent_child"]
    supported_document_types: tuple[str, ...] = Field(min_length=1)
    tokenizer: BudgetTokenizerConfig
    child: ChildChunkConfig
    parent: ParentChunkConfig
    contextual_prefix: ContextualPrefixConfig
    structure: StructureChunkConfig
    boilerplate: BoilerplateChunkConfig

    @model_validator(mode="after")
    def validate_document_types(self) -> "ChunkConfig":
        normalized = tuple(document_type.strip() for document_type in self.supported_document_types)
        if any(not document_type for document_type in normalized):
            raise ValueError("supported document types cannot be blank")
        if len(set(normalized)) != len(normalized):
            raise ValueError("supported document types must be unique")
        if self.parent.maximum_units <= self.child.maximum_units:
            raise ValueError("Parent maximum must exceed Child maximum")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_chunk_config_bytes(self)).hexdigest()


class ChunkSourceSpan(ChunkModel):
    """Stable character range in one canonical DocumentIR text Block."""

    block_id: str = Field(pattern=BLOCK_ID_PATTERN)
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=1)
    bbox: NormalizedRect
    overlap_from_previous: bool = False

    @model_validator(mode="after")
    def validate_span(self) -> "ChunkSourceSpan":
        if self.page_number != self.page_index + 1:
            raise ValueError("source-span page_number must equal page_index + 1")
        if self.end_char <= self.start_char:
            raise ValueError("source span must have positive character length")
        return self


class ParentChunk(ChunkModel):
    """Section-scale context restored after Child retrieval."""

    parent_chunk_id: str = Field(pattern=PARENT_CHUNK_ID_PATTERN)
    ordinal: int = Field(ge=0)
    section_path: tuple[str, ...] = Field(min_length=1)
    content_type: Literal["section"] = "section"
    content: str = Field(min_length=1)
    content_hash: str = Field(pattern=SHA256_PATTERN)
    token_count: int = Field(ge=1)
    token_count_exact: Literal[False] = False
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    source_spans: tuple[ChunkSourceSpan, ...] = Field(min_length=1)
    child_chunk_ids: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_parent(self) -> "ParentChunk":
        if self.page_end < self.page_start:
            raise ValueError("Parent page range is reversed")
        if self.content_hash != text_sha256(self.content):
            raise ValueError("Parent content_hash does not match content")
        span_page_numbers = [span.page_number for span in self.source_spans]
        if self.page_start != min(span_page_numbers) or self.page_end != max(span_page_numbers):
            raise ValueError("Parent page range must match its source spans")
        if len(self.child_chunk_ids) != len(set(self.child_chunk_ids)):
            raise ValueError("Parent child_chunk_ids must be unique")
        if any(not _matches_child_id(child_id) for child_id in self.child_chunk_ids):
            raise ValueError("Parent references an invalid Child ID")
        return self


class ChildChunk(ChunkModel):
    """Page-local retrieval unit with deterministic context prefix."""

    chunk_id: str = Field(pattern=CHILD_CHUNK_ID_PATTERN)
    ordinal: int = Field(ge=0)
    parent_chunk_id: str = Field(pattern=PARENT_CHUNK_ID_PATTERN)
    section_path: tuple[str, ...] = Field(min_length=1)
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    content_type: Literal["paragraph"] = "paragraph"
    content: str = Field(min_length=1)
    content_hash: str = Field(pattern=SHA256_PATTERN)
    context_prefix: str = Field(min_length=1)
    context_prefix_version: str = Field(pattern=CHUNK_CONFIG_ID_PATTERN)
    contextualized_content_hash: str = Field(pattern=SHA256_PATTERN)
    token_count: int = Field(ge=1)
    contextualized_token_count: int = Field(ge=1)
    token_count_exact: Literal[False] = False
    primary_block_id: str = Field(pattern=BLOCK_ID_PATTERN)
    source_block_ids: tuple[str, ...] = Field(min_length=1)
    source_spans: tuple[ChunkSourceSpan, ...] = Field(min_length=1)
    rects: tuple[NormalizedRect, ...] = Field(min_length=1)
    forced_split: bool

    @model_validator(mode="after")
    def validate_child(self) -> "ChildChunk":
        if self.page_number != self.page_index + 1:
            raise ValueError("Child page_number must equal page_index + 1")
        if self.content_hash != text_sha256(self.content):
            raise ValueError("Child content_hash does not match content")
        expected_contextualized_hash = text_sha256(f"{self.context_prefix}\n{self.content}")
        if self.contextualized_content_hash != expected_contextualized_hash:
            raise ValueError("Child contextualized_content_hash does not match prefix/content")
        span_block_ids = tuple(dict.fromkeys(span.block_id for span in self.source_spans))
        if span_block_ids != self.source_block_ids:
            raise ValueError("Child source_block_ids must match ordered source spans")
        if self.primary_block_id != self.source_block_ids[0]:
            raise ValueError("Child primary_block_id must be its first source Block")
        if any(
            span.page_index != self.page_index or span.page_number != self.page_number
            for span in self.source_spans
        ):
            raise ValueError("Child source spans must remain on one page")
        expected_rects = tuple(
            dict.fromkeys(
                (
                    span.bbox.x0,
                    span.bbox.y0,
                    span.bbox.x1,
                    span.bbox.y1,
                )
                for span in self.source_spans
            )
        )
        actual_rects = tuple((rect.x0, rect.y0, rect.x1, rect.y1) for rect in self.rects)
        if actual_rects != expected_rects:
            raise ValueError("Child rects must match ordered unique source-span BBoxes")
        if self.contextualized_token_count < self.token_count:
            raise ValueError("contextualized token count cannot be smaller than content count")
        if not self.forced_split and any(span.overlap_from_previous for span in self.source_spans):
            raise ValueError("Only forced-split Children may contain overlap")
        return self


class ChunkSetMetrics(ChunkModel):
    """Deterministic structure and coverage observations."""

    source_text_block_count: int = Field(ge=0)
    included_text_block_count: int = Field(ge=0)
    excluded_boilerplate_block_count: int = Field(ge=0)
    ignored_image_block_count: int = Field(ge=0)
    parent_count: int = Field(ge=1)
    child_count: int = Field(ge=1)
    recursive_split_count: int = Field(ge=0)
    forced_overlap_child_count: int = Field(ge=0)
    undersized_child_count: int = Field(ge=0)
    minimum_parent_units: int = Field(ge=1)
    average_parent_units: float = Field(ge=1)
    maximum_parent_units: int = Field(ge=1)
    minimum_child_units: int = Field(ge=1)
    average_child_units: float = Field(ge=1)
    maximum_child_units: int = Field(ge=1)
    maximum_contextualized_child_units: int = Field(ge=1)
    source_non_whitespace_characters: int = Field(ge=1)
    represented_non_whitespace_characters: int = Field(ge=1)
    represented_source_character_ratio: float = Field(ge=0, le=1)
    exact_model_tokens: Literal[False] = False

    @model_validator(mode="after")
    def validate_coverage(self) -> "ChunkSetMetrics":
        expected_ratio = round(
            self.represented_non_whitespace_characters / self.source_non_whitespace_characters,
            6,
        )
        if not math.isclose(
            self.represented_source_character_ratio,
            expected_ratio,
            abs_tol=1e-7,
        ):
            raise ValueError("represented source-character ratio does not match counts")
        return self


class ChunkSet(ChunkModel):
    """Canonical Parent-Child artifact generated from one DocumentIR."""

    schema_version: Literal["1.0"]
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    source_hash: str = Field(pattern=SHA256_PATTERN)
    document_ir_hash: str = Field(pattern=SHA256_PATTERN)
    chunk_config_version: str = Field(pattern=CHUNK_CONFIG_ID_PATTERN)
    chunk_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    strategy: Literal["structure_aware_parent_child"]
    tokenizer_name: Literal["unicode-budget"]
    tokenizer_version: Literal["1.0"]
    exact_model_tokens: Literal[False] = False
    context_prefix_version: str = Field(pattern=CHUNK_CONFIG_ID_PATTERN)
    excluded_boilerplate_block_ids: tuple[str, ...]
    parents: tuple[ParentChunk, ...] = Field(min_length=1)
    children: tuple[ChildChunk, ...] = Field(min_length=1)
    metrics: ChunkSetMetrics

    @model_validator(mode="after")
    def validate_chunk_graph(self) -> "ChunkSet":
        parent_ids = [parent.parent_chunk_id for parent in self.parents]
        child_ids = [child.chunk_id for child in self.children]
        if len(parent_ids) != len(set(parent_ids)):
            raise ValueError("Parent IDs must be unique")
        if len(child_ids) != len(set(child_ids)):
            raise ValueError("Child IDs must be unique")
        if [parent.ordinal for parent in self.parents] != list(range(len(self.parents))):
            raise ValueError("Parent ordinals must be contiguous and zero-based")
        if [child.ordinal for child in self.children] != list(range(len(self.children))):
            raise ValueError("Child ordinals must be contiguous and zero-based")
        if len(self.excluded_boilerplate_block_ids) != len(
            set(self.excluded_boilerplate_block_ids)
        ):
            raise ValueError("Excluded boilerplate Block IDs must be unique")
        if any(
            re.fullmatch(BLOCK_ID_PATTERN, block_id) is None
            for block_id in self.excluded_boilerplate_block_ids
        ):
            raise ValueError("Excluded boilerplate contains an invalid Block ID")

        children_by_parent: dict[str, list[str]] = {parent_id: [] for parent_id in parent_ids}
        for child in self.children:
            if child.parent_chunk_id not in children_by_parent:
                raise ValueError("Child references an unknown Parent")
            children_by_parent[child.parent_chunk_id].append(child.chunk_id)
        for parent in self.parents:
            if tuple(children_by_parent[parent.parent_chunk_id]) != parent.child_chunk_ids:
                raise ValueError("Parent/Child links are not bidirectionally stable")

        if self.metrics.parent_count != len(self.parents):
            raise ValueError("metrics.parent_count does not match Parents")
        if self.metrics.child_count != len(self.children):
            raise ValueError("metrics.child_count does not match Children")
        if self.metrics.excluded_boilerplate_block_count != len(
            self.excluded_boilerplate_block_ids
        ):
            raise ValueError("excluded boilerplate count does not match excluded IDs")
        return self


def load_chunk_config(path: Path) -> ChunkConfig:
    """Load one server-configured ChunkConfig as strict UTF-8 JSON."""

    resolved_path = path.expanduser().resolve()
    if not resolved_path.is_file():
        raise ChunkConfigError(f"Chunk config {resolved_path} does not exist.")
    try:
        payload = json.loads(resolved_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ChunkConfigError(f"Chunk config {resolved_path} is not valid UTF-8 JSON.") from error
    try:
        return ChunkConfig.model_validate(payload)
    except ValidationError as error:
        raise ChunkConfigError(
            f"Chunk config {resolved_path} does not satisfy schema 1.0."
        ) from error


def canonical_chunk_config_bytes(config: ChunkConfig) -> bytes:
    """Serialize complete ChunkConfig for full-content fingerprinting."""

    payload = json.dumps(
        config.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def canonical_chunk_set_bytes(chunk_set: ChunkSet) -> bytes:
    """Serialize ChunkSet into stable UTF-8 bytes with no runtime timestamp."""

    payload = json.dumps(
        chunk_set.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def parse_chunk_set_bytes(payload: bytes) -> ChunkSet:
    """Validate UTF-8, schema, and canonical serialization of stored ChunkSet."""

    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ChunkSetIntegrityError("ChunkSet is not valid UTF-8.") from error
    try:
        chunk_set = ChunkSet.model_validate_json(decoded)
    except ValidationError as error:
        raise ChunkSetIntegrityError("ChunkSet does not satisfy schema 1.0.") from error
    if canonical_chunk_set_bytes(chunk_set) != payload:
        raise ChunkSetIntegrityError("ChunkSet bytes are valid JSON but are not canonical.")
    return chunk_set


def chunk_set_sha256(payload: bytes) -> str:
    """Return the byte-level identity of canonical ChunkSet JSON."""

    return hashlib.sha256(payload).hexdigest()


def text_sha256(value: str) -> str:
    """Hash normalized text exactly as stored in a chunk artifact."""

    return hashlib.sha256(value.encode()).hexdigest()


def build_parent_chunk_id(
    *,
    document_ir_hash: str,
    chunk_config_fingerprint: str,
    ordinal: int,
    content_hash: str,
    source_identity: str,
) -> str:
    """Build a configuration-dependent stable Parent ID."""

    return _build_node_id(
        "parent",
        document_ir_hash=document_ir_hash,
        chunk_config_fingerprint=chunk_config_fingerprint,
        ordinal=ordinal,
        content_hash=content_hash,
        source_identity=source_identity,
    )


def build_child_chunk_id(
    *,
    document_ir_hash: str,
    chunk_config_fingerprint: str,
    ordinal: int,
    content_hash: str,
    source_identity: str,
) -> str:
    """Build a configuration-dependent stable Child ID."""

    return _build_node_id(
        "chunk",
        document_ir_hash=document_ir_hash,
        chunk_config_fingerprint=chunk_config_fingerprint,
        ordinal=ordinal,
        content_hash=content_hash,
        source_identity=source_identity,
    )


def source_spans_identity(spans: tuple[ChunkSourceSpan, ...]) -> str:
    """Return an unambiguous ordered source-span identity string."""

    return "\n".join(
        (
            f"{span.block_id}:{span.page_index}:"
            f"{span.start_char}:{span.end_char}:"
            f"{int(span.overlap_from_previous)}"
        )
        for span in spans
    )


def _build_node_id(
    prefix: Literal["parent", "chunk"],
    *,
    document_ir_hash: str,
    chunk_config_fingerprint: str,
    ordinal: int,
    content_hash: str,
    source_identity: str,
) -> str:
    if ordinal < 0:
        raise ValueError("Chunk ordinal must be non-negative")
    identity = (
        f"{document_ir_hash}\n"
        f"{chunk_config_fingerprint}\n"
        f"{prefix}\n"
        f"{ordinal}\n"
        f"{content_hash}\n"
        f"{source_identity}\n"
    ).encode()
    return f"{prefix}_{hashlib.sha256(identity).hexdigest()[:32]}"


def _matches_child_id(value: str) -> bool:
    return re.fullmatch(CHILD_CHUNK_ID_PATTERN, value) is not None
