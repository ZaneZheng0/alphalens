"""Deterministic structure-aware Parent-Child ChunkSet builder."""

import math
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from alphalens_core.chunks import (
    ChildChunk,
    ChunkConfig,
    ChunkSet,
    ChunkSetMetrics,
    ChunkSourceSpan,
    ParentChunk,
    UnicodeBudgetTokenizer,
    build_child_chunk_id,
    build_parent_chunk_id,
    source_spans_identity,
    text_sha256,
)
from alphalens_core.documents import (
    BlockIR,
    DocumentIR,
    NormalizedRect,
)

_PART_HEADING_PATTERN = re.compile(
    r"^PART\s+(?:[IVXLC]+|\d+)$",
    re.IGNORECASE,
)
_ITEM_HEADING_PATTERN = re.compile(
    r"^Item\s+\d+[A-Za-z]?(?:\.\d+)?[A-Za-z]?(?:[.\s:\u2014\u2013-].*)?$",
    re.IGNORECASE,
)
_WORD_PATTERN = re.compile(r"[A-Za-z][A-Za-z\u2019'-]*")
_DIGIT_PATTERN = re.compile(r"\d")
_WHITESPACE_PATTERN = re.compile(r"\s+")
_PARAGRAPH_BOUNDARY_PATTERN = re.compile(r"\n[ \t]*\n+")
_LINE_BOUNDARY_PATTERN = re.compile(r"\n+")
_SENTENCE_BOUNDARY_PATTERN = re.compile(r"[.!?\u3002\uff01\uff1f;\uff1b](?=\s|$)")
_CLAUSE_BOUNDARY_PATTERN = re.compile(r"[,\uff0c:\uff1a](?=\s|$)")
_ANY_WHITESPACE_BOUNDARY_PATTERN = re.compile(r"\s+")
_LOWERCASE_CONNECTORS = frozenset(
    {
        "a",
        "an",
        "and",
        "as",
        "at",
        "by",
        "for",
        "from",
        "in",
        "of",
        "on",
        "or",
        "the",
        "to",
        "with",
    }
)


class ChunkBuildError(RuntimeError):
    """Finite machine-readable failure from deterministic ChunkSet construction."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class _ChunkSourceMetadata(Protocol):
    @property
    def expected_sha256(self) -> str: ...


class ChunkDocumentMetadata(Protocol):
    """Minimum trusted metadata required to build deterministic context."""

    @property
    def document_id(self) -> str: ...

    @property
    def document_type(self) -> str: ...

    @property
    def company_name(self) -> str: ...

    @property
    def title(self) -> str: ...

    @property
    def published_date(self) -> date: ...

    @property
    def source(self) -> _ChunkSourceMetadata: ...


@dataclass(frozen=True)
class _TextBlock:
    block_id: str
    text: str
    parser_section_path: tuple[str, ...]
    page_index: int
    page_number: int
    bbox: NormalizedRect


@dataclass(frozen=True)
class _SectionedBlock:
    block_id: str
    text: str
    section_path: tuple[str, ...]
    page_index: int
    page_number: int
    bbox: NormalizedRect


@dataclass(frozen=True)
class _SourceSlice:
    block_id: str
    block_text: str
    section_path: tuple[str, ...]
    page_index: int
    page_number: int
    bbox: NormalizedRect
    start_char: int
    end_char: int
    forced_split: bool = False
    overlap_from_previous: bool = False

    @property
    def text(self) -> str:
        return self.block_text[self.start_char : self.end_char]


@dataclass(frozen=True)
class _ParentCandidate:
    ordinal: int
    parent_chunk_id: str
    section_path: tuple[str, ...]
    slices: tuple[_SourceSlice, ...]
    content: str
    token_count: int


@dataclass(frozen=True)
class _ChildCandidate:
    parent_ordinal: int
    slices: tuple[_SourceSlice, ...]
    content: str
    token_count: int
    forced_split: bool


class ParentChildChunkBuilder:
    """Build deterministic context units from parser-independent DocumentIR."""

    def __init__(self, config: ChunkConfig) -> None:
        self._config = config
        self._tokenizer = UnicodeBudgetTokenizer(config.tokenizer)

    @property
    def config(self) -> ChunkConfig:
        return self._config

    def build(
        self,
        document_ir: DocumentIR,
        *,
        document_ir_sha256: str,
        document: ChunkDocumentMetadata,
    ) -> ChunkSet:
        """Build one canonical ChunkSet or fail before emitting partial output."""

        if document.document_type not in self._config.supported_document_types:
            raise ChunkBuildError(
                "unsupported_document_type",
                (
                    f"Chunk config {self._config.config_version!r} does not support "
                    f"document type {document.document_type!r}."
                ),
            )
        if (
            document_ir.document_id != document.document_id
            or document_ir.source_hash != document.source.expected_sha256
        ):
            raise ChunkBuildError(
                "document_ir_identity_conflict",
                "DocumentIR conflicts with the trusted Manifest identity.",
            )

        text_blocks, ignored_image_block_count = _flatten_blocks(document_ir)
        excluded_ids = self._detect_boilerplate(text_blocks)
        included_blocks = tuple(
            block for block in text_blocks if block.block_id not in excluded_ids
        )
        if not included_blocks:
            raise ChunkBuildError(
                "no_chunkable_text",
                "No non-boilerplate text Blocks are available for chunking.",
            )

        sectioned_blocks = self._assign_section_paths(included_blocks)
        parent_slice_groups, parent_split_count = self._build_parent_slice_groups(sectioned_blocks)
        parent_candidates = self._build_parent_candidates(
            parent_slice_groups,
            document_ir_sha256=document_ir_sha256,
        )
        (
            children,
            child_ids_by_parent,
            child_split_count,
        ) = self._build_children(
            parent_candidates,
            document_ir_sha256=document_ir_sha256,
            document=document,
        )
        parents = tuple(
            ParentChunk(
                parent_chunk_id=candidate.parent_chunk_id,
                ordinal=candidate.ordinal,
                section_path=candidate.section_path,
                content=candidate.content,
                content_hash=text_sha256(candidate.content),
                token_count=candidate.token_count,
                token_count_exact=False,
                page_start=min(item.page_number for item in candidate.slices),
                page_end=max(item.page_number for item in candidate.slices),
                source_spans=tuple(
                    _source_span(item, overlap_from_previous=False) for item in candidate.slices
                ),
                child_chunk_ids=tuple(child_ids_by_parent[candidate.ordinal]),
            )
            for candidate in parent_candidates
        )

        source_character_count = sum(
            _non_whitespace_character_count(block.text) for block in included_blocks
        )
        represented_character_count = _represented_character_count(
            included_blocks,
            children,
        )
        if represented_character_count != source_character_count:
            raise ChunkBuildError(
                "source_coverage_incomplete",
                ("Child source spans do not cover every included non-whitespace source character."),
            )

        parent_counts = [parent.token_count for parent in parents]
        child_counts = [child.token_count for child in children]
        contextualized_counts = [child.contextualized_token_count for child in children]
        metrics = ChunkSetMetrics(
            source_text_block_count=len(text_blocks),
            included_text_block_count=len(included_blocks),
            excluded_boilerplate_block_count=len(excluded_ids),
            ignored_image_block_count=ignored_image_block_count,
            parent_count=len(parents),
            child_count=len(children),
            recursive_split_count=parent_split_count + child_split_count,
            forced_overlap_child_count=sum(
                any(span.overlap_from_previous for span in child.source_spans) for child in children
            ),
            undersized_child_count=sum(
                count < self._config.child.minimum_units for count in child_counts
            ),
            minimum_parent_units=min(parent_counts),
            average_parent_units=round(sum(parent_counts) / len(parent_counts), 6),
            maximum_parent_units=max(parent_counts),
            minimum_child_units=min(child_counts),
            average_child_units=round(sum(child_counts) / len(child_counts), 6),
            maximum_child_units=max(child_counts),
            maximum_contextualized_child_units=max(contextualized_counts),
            source_non_whitespace_characters=source_character_count,
            represented_non_whitespace_characters=represented_character_count,
            represented_source_character_ratio=round(
                represented_character_count / source_character_count,
                6,
            ),
            exact_model_tokens=False,
        )

        return ChunkSet(
            schema_version="1.0",
            document_id=document_ir.document_id,
            source_hash=document_ir.source_hash,
            document_ir_hash=document_ir_sha256,
            chunk_config_version=self._config.config_version,
            chunk_config_fingerprint=self._config.fingerprint,
            strategy=self._config.strategy,
            tokenizer_name=self._config.tokenizer.name,
            tokenizer_version=self._config.tokenizer.version,
            exact_model_tokens=False,
            context_prefix_version=self._config.contextual_prefix.version,
            excluded_boilerplate_block_ids=tuple(
                block.block_id for block in text_blocks if block.block_id in excluded_ids
            ),
            parents=parents,
            children=children,
            metrics=metrics,
        )

    def _detect_boilerplate(
        self,
        text_blocks: Sequence[_TextBlock],
    ) -> frozenset[str]:
        config = self._config.boilerplate
        pages_by_pattern: dict[str, set[int]] = defaultdict(set)
        pattern_by_block_id: dict[str, str] = {}

        for block in text_blocks:
            in_top_band = block.bbox.y1 <= config.top_band_end
            in_bottom_band = block.bbox.y0 >= config.bottom_band_start
            if not (in_top_band or in_bottom_band):
                continue

            normalized = _normalize_boilerplate_text(block.text)
            non_whitespace_length = _non_whitespace_character_count(normalized)
            alphabetic_length = sum(character.isalpha() for character in normalized)
            if (
                non_whitespace_length < config.minimum_normalized_characters
                or alphabetic_length < config.minimum_alphabetic_characters
            ):
                continue
            pages_by_pattern[normalized].add(block.page_index)
            pattern_by_block_id[block.block_id] = normalized

        repeated_patterns = {
            pattern
            for pattern, pages in pages_by_pattern.items()
            if len(pages) >= config.minimum_repeated_pages
        }
        return frozenset(
            block_id
            for block_id, pattern in pattern_by_block_id.items()
            if pattern in repeated_patterns
        )

    def _assign_section_paths(
        self,
        blocks: Sequence[_TextBlock],
    ) -> tuple[_SectionedBlock, ...]:
        root = (self._config.structure.fallback_root_label,)
        current_path = root
        sectioned: list[_SectionedBlock] = []

        for index, block in enumerate(blocks):
            parser_path = tuple(
                value.strip() for value in block.parser_section_path if value.strip()
            )
            if parser_path:
                current_path = parser_path
            else:
                following_text = blocks[index + 1].text if index + 1 < len(blocks) else None
                heading_kind = self._heading_kind(block.text, following_text)
                if heading_kind is not None:
                    heading = _normalize_heading_text(block.text)
                    current_path = _updated_heading_path(
                        current_path,
                        root=root,
                        heading=heading,
                        kind=heading_kind,
                    )

            sectioned.append(
                _SectionedBlock(
                    block_id=block.block_id,
                    text=block.text,
                    section_path=current_path,
                    page_index=block.page_index,
                    page_number=block.page_number,
                    bbox=block.bbox,
                )
            )
        return tuple(sectioned)

    def _heading_kind(
        self,
        text: str,
        following_text: str | None,
    ) -> str | None:
        normalized = _normalize_heading_text(text)
        config = self._config.structure
        if not normalized:
            return None
        non_empty_lines = tuple(line.strip() for line in text.splitlines() if line.strip())
        if _PART_HEADING_PATTERN.fullmatch(normalized):
            return "part"
        if _ITEM_HEADING_PATTERN.fullmatch(normalized):
            if len(non_empty_lines) >= 3 and non_empty_lines[-1].isdigit():
                return None
            return "item"
        if (
            len(non_empty_lines) > config.heading_maximum_lines
            or len(normalized) > config.heading_maximum_characters
            or len(normalized.split()) > config.heading_maximum_words
            or self._tokenizer.count(normalized) > config.heading_maximum_units
        ):
            return None
        if any(symbol in normalized for symbol in ("\u2610", "\u2611", "\u2612")):
            return None
        if following_text is None or (
            self._tokenizer.count(following_text) < config.following_text_minimum_units
        ):
            return None
        if normalized[-1] in ".,;:!?\u3002\uff1b\uff1a\uff01\uff1f":
            return None
        if normalized[0].islower() or normalized[0].isdigit():
            return None
        if _contains_cjk(normalized):
            return "generic"

        words = _WORD_PATTERN.findall(normalized)
        if not words:
            return None
        significant_words = [word for word in words if word.casefold() not in _LOWERCASE_CONNECTORS]
        if not significant_words:
            return None
        title_like_count = sum(word[0].isupper() or word.isupper() for word in significant_words)
        if title_like_count / len(significant_words) < 0.75:
            return None
        return "generic"

    def _build_parent_slice_groups(
        self,
        blocks: Sequence[_SectionedBlock],
    ) -> tuple[tuple[tuple[_SourceSlice, ...], ...], int]:
        groups: list[tuple[_SourceSlice, ...]] = []
        recursive_split_count = 0

        for section_run in _contiguous_section_runs(blocks):
            prepared: list[_SourceSlice] = []
            for block in section_run:
                original = _slice_from_block(block)
                pieces = self._split_source_slice(
                    original,
                    target_units=self._config.parent.target_units,
                    maximum_units=self._config.parent.maximum_units,
                    overlap_units=0,
                )
                recursive_split_count += max(0, len(pieces) - 1)
                prepared.extend(pieces)
            groups.extend(
                self._pack_slices(
                    prepared,
                    minimum_units=self._config.parent.minimum_units,
                    target_units=self._config.parent.target_units,
                    maximum_units=self._config.parent.maximum_units,
                )
            )
        return tuple(groups), recursive_split_count

    def _build_parent_candidates(
        self,
        groups: Sequence[tuple[_SourceSlice, ...]],
        *,
        document_ir_sha256: str,
    ) -> tuple[_ParentCandidate, ...]:
        candidates: list[_ParentCandidate] = []
        for ordinal, slices in enumerate(groups):
            content = _joined_content(slices)
            token_count = self._tokenizer.count(content)
            if token_count > self._config.parent.maximum_units:
                raise ChunkBuildError(
                    "parent_budget_exceeded",
                    "A Parent exceeds the configured maximum budget.",
                )
            source_spans = tuple(_source_span(item, overlap_from_previous=False) for item in slices)
            content_hash = text_sha256(content)
            candidates.append(
                _ParentCandidate(
                    ordinal=ordinal,
                    parent_chunk_id=build_parent_chunk_id(
                        document_ir_hash=document_ir_sha256,
                        chunk_config_fingerprint=self._config.fingerprint,
                        ordinal=ordinal,
                        content_hash=content_hash,
                        source_identity=source_spans_identity(source_spans),
                    ),
                    section_path=slices[0].section_path,
                    slices=slices,
                    content=content,
                    token_count=token_count,
                )
            )
        return tuple(candidates)

    def _build_children(
        self,
        parents: Sequence[_ParentCandidate],
        *,
        document_ir_sha256: str,
        document: ChunkDocumentMetadata,
    ) -> tuple[tuple[ChildChunk, ...], dict[int, list[str]], int]:
        child_candidates: list[_ChildCandidate] = []
        recursive_split_count = 0

        for parent in parents:
            for page_slices in _contiguous_page_runs(parent.slices):
                pending_normal: list[_SourceSlice] = []

                for source_slice in page_slices:
                    source_units = self._tokenizer.count(source_slice.text)
                    if source_units > self._config.child.maximum_units or source_slice.forced_split:
                        self._flush_pending_children(
                            child_candidates,
                            parent_ordinal=parent.ordinal,
                            pending=pending_normal,
                        )
                        pieces = self._split_source_slice(
                            source_slice,
                            target_units=self._config.child.target_units,
                            maximum_units=self._config.child.maximum_units,
                            overlap_units=(
                                self._config.child.forced_split_overlap_units
                                if source_units > self._config.child.maximum_units
                                else 0
                            ),
                        )
                        recursive_split_count += max(0, len(pieces) - 1)
                        for piece in pieces:
                            child_candidates.append(
                                _child_candidate(
                                    parent.ordinal,
                                    (piece,),
                                    self._tokenizer,
                                )
                            )
                    else:
                        pending_normal.append(source_slice)
                self._flush_pending_children(
                    child_candidates,
                    parent_ordinal=parent.ordinal,
                    pending=pending_normal,
                )

        children: list[ChildChunk] = []
        child_ids_by_parent: dict[int, list[str]] = defaultdict(list)
        parent_by_ordinal = {parent.ordinal: parent for parent in parents}

        for ordinal, candidate in enumerate(child_candidates):
            parent = parent_by_ordinal[candidate.parent_ordinal]
            source_spans = tuple(_source_span(item) for item in candidate.slices)
            content_hash = text_sha256(candidate.content)
            chunk_id = build_child_chunk_id(
                document_ir_hash=document_ir_sha256,
                chunk_config_fingerprint=self._config.fingerprint,
                ordinal=ordinal,
                content_hash=content_hash,
                source_identity=source_spans_identity(source_spans),
            )
            context_prefix = self._context_prefix(
                document=document,
                section_path=parent.section_path,
            )
            contextualized_content = f"{context_prefix}\n{candidate.content}"
            source_block_ids = tuple(dict.fromkeys(item.block_id for item in candidate.slices))
            rects = _ordered_unique_rects(candidate.slices)
            child = ChildChunk(
                chunk_id=chunk_id,
                ordinal=ordinal,
                parent_chunk_id=parent.parent_chunk_id,
                section_path=parent.section_path,
                page_index=candidate.slices[0].page_index,
                page_number=candidate.slices[0].page_number,
                content_type="paragraph",
                content=candidate.content,
                content_hash=content_hash,
                context_prefix=context_prefix,
                context_prefix_version=self._config.contextual_prefix.version,
                contextualized_content_hash=text_sha256(contextualized_content),
                token_count=candidate.token_count,
                contextualized_token_count=self._tokenizer.count(contextualized_content),
                token_count_exact=False,
                primary_block_id=source_block_ids[0],
                source_block_ids=source_block_ids,
                source_spans=source_spans,
                rects=rects,
                forced_split=candidate.forced_split,
            )
            children.append(child)
            child_ids_by_parent[candidate.parent_ordinal].append(chunk_id)

        if any(not child_ids_by_parent[parent.ordinal] for parent in parents):
            raise ChunkBuildError(
                "parent_without_children",
                "Every Parent must own at least one page-local Child.",
            )
        return tuple(children), child_ids_by_parent, recursive_split_count

    def _flush_pending_children(
        self,
        destination: list[_ChildCandidate],
        *,
        parent_ordinal: int,
        pending: list[_SourceSlice],
    ) -> None:
        if not pending:
            return
        for packed in self._pack_slices(
            pending,
            minimum_units=self._config.child.minimum_units,
            target_units=self._config.child.target_units,
            maximum_units=self._config.child.maximum_units,
        ):
            destination.append(_child_candidate(parent_ordinal, packed, self._tokenizer))
        pending.clear()

    def _pack_slices(
        self,
        slices: Sequence[_SourceSlice],
        *,
        minimum_units: int,
        target_units: int,
        maximum_units: int,
    ) -> tuple[tuple[_SourceSlice, ...], ...]:
        if not slices:
            return ()

        packed: list[list[_SourceSlice]] = []
        current: list[_SourceSlice] = []
        current_units = 0

        for source_slice in slices:
            if self._tokenizer.count(source_slice.text) > maximum_units:
                raise ChunkBuildError(
                    "unsplit_source_span",
                    "A source span reached the packer above its configured maximum.",
                )
            tentative = [*current, source_slice]
            tentative_units = self._tokenizer.count(_joined_content(tentative))
            should_append = not current or (
                tentative_units <= maximum_units
                and (current_units < minimum_units or current_units < target_units)
            )
            if should_append:
                current = tentative
                current_units = tentative_units
                continue

            packed.append(current)
            current = [source_slice]
            current_units = self._tokenizer.count(source_slice.text)

        if current:
            packed.append(current)

        if len(packed) >= 2:
            tail_units = self._tokenizer.count(_joined_content(packed[-1]))
            merged = [*packed[-2], *packed[-1]]
            merged_units = self._tokenizer.count(_joined_content(merged))
            if tail_units < minimum_units and merged_units <= maximum_units:
                packed[-2] = merged
                packed.pop()

        return tuple(tuple(group) for group in packed)

    def _split_source_slice(
        self,
        source_slice: _SourceSlice,
        *,
        target_units: int,
        maximum_units: int,
        overlap_units: int,
    ) -> tuple[_SourceSlice, ...]:
        if self._tokenizer.count(source_slice.text) <= maximum_units:
            return (source_slice,)

        pieces: list[_SourceSlice] = []
        cursor = source_slice.start_char
        final_end = source_slice.end_char
        overlap_from_previous = source_slice.overlap_from_previous

        while self._tokenizer.count(source_slice.block_text[cursor:final_end]) > maximum_units:
            maximum_end = self._maximum_prefix_end(
                source_slice.block_text,
                start=cursor,
                end=final_end,
                budget_units=maximum_units,
            )
            target_end = self._maximum_prefix_end(
                source_slice.block_text,
                start=cursor,
                end=maximum_end,
                budget_units=target_units,
            )
            split_end = self._preferred_boundary(
                source_slice.block_text,
                start=cursor,
                target_end=target_end,
                maximum_end=maximum_end,
                target_units=target_units,
                maximum_units=maximum_units,
            )
            piece_start, piece_end = _trim_source_range(
                source_slice.block_text,
                cursor,
                split_end,
            )
            if piece_end <= piece_start:
                raise ChunkBuildError(
                    "recursive_split_stalled",
                    "Recursive source-span splitting did not make progress.",
                )
            pieces.append(
                _SourceSlice(
                    block_id=source_slice.block_id,
                    block_text=source_slice.block_text,
                    section_path=source_slice.section_path,
                    page_index=source_slice.page_index,
                    page_number=source_slice.page_number,
                    bbox=source_slice.bbox,
                    start_char=piece_start,
                    end_char=piece_end,
                    forced_split=True,
                    overlap_from_previous=overlap_from_previous,
                )
            )

            if overlap_units:
                next_cursor = self._overlap_start(
                    source_slice.block_text,
                    piece_start=piece_start,
                    piece_end=piece_end,
                    overlap_units=overlap_units,
                )
            else:
                next_cursor = split_end
            next_cursor, _ = _trim_source_range(
                source_slice.block_text,
                next_cursor,
                final_end,
            )
            if next_cursor <= cursor:
                raise ChunkBuildError(
                    "recursive_split_stalled",
                    "Recursive source-span overlap did not advance the cursor.",
                )
            cursor = next_cursor
            overlap_from_previous = overlap_units > 0

        final_start, trimmed_final_end = _trim_source_range(
            source_slice.block_text,
            cursor,
            final_end,
        )
        if trimmed_final_end > final_start:
            pieces.append(
                _SourceSlice(
                    block_id=source_slice.block_id,
                    block_text=source_slice.block_text,
                    section_path=source_slice.section_path,
                    page_index=source_slice.page_index,
                    page_number=source_slice.page_number,
                    bbox=source_slice.bbox,
                    start_char=final_start,
                    end_char=trimmed_final_end,
                    forced_split=True,
                    overlap_from_previous=overlap_from_previous,
                )
            )

        if len(pieces) < 2 or any(
            self._tokenizer.count(piece.text) > maximum_units for piece in pieces
        ):
            raise ChunkBuildError(
                "recursive_split_invalid",
                "Recursive source-span splitting violated its maximum budget.",
            )
        return tuple(pieces)

    def _maximum_prefix_end(
        self,
        text: str,
        *,
        start: int,
        end: int,
        budget_units: int,
    ) -> int:
        low = start + 1
        high = end
        best = start
        while low <= high:
            middle = (low + high) // 2
            if self._tokenizer.count(text[start:middle]) <= budget_units:
                best = middle
                low = middle + 1
            else:
                high = middle - 1
        if best <= start:
            raise ChunkBuildError(
                "budget_boundary_unavailable",
                "No positive source prefix fits the configured budget.",
            )
        return best

    def _preferred_boundary(
        self,
        text: str,
        *,
        start: int,
        target_end: int,
        maximum_end: int,
        target_units: int,
        maximum_units: int,
    ) -> int:
        minimum_preferred_units = max(1, math.floor(target_units * 0.6))
        boundary_patterns = (
            _PARAGRAPH_BOUNDARY_PATTERN,
            _LINE_BOUNDARY_PATTERN,
            _SENTENCE_BOUNDARY_PATTERN,
            _CLAUSE_BOUNDARY_PATTERN,
            _ANY_WHITESPACE_BOUNDARY_PATTERN,
        )
        search_text = text[start:maximum_end]

        for pattern in boundary_patterns:
            candidates: list[tuple[int, int]] = []
            for match in pattern.finditer(search_text):
                candidate = start + match.end()
                candidate_units = self._tokenizer.count(text[start:candidate])
                if minimum_preferred_units <= candidate_units <= maximum_units:
                    candidates.append((candidate, candidate_units))
            if candidates:
                return min(
                    candidates,
                    key=lambda value: (
                        abs(value[1] - target_units),
                        0 if value[0] >= target_end else 1,
                        -value[0],
                    ),
                )[0]
        return target_end if target_end > start else maximum_end

    def _overlap_start(
        self,
        text: str,
        *,
        piece_start: int,
        piece_end: int,
        overlap_units: int,
    ) -> int:
        low = piece_start + 1
        high = piece_end
        best = piece_end
        while low <= high:
            middle = (low + high) // 2
            if self._tokenizer.count(text[middle:piece_end]) <= overlap_units:
                best = middle
                high = middle - 1
            else:
                low = middle + 1
        return best

    def _context_prefix(
        self,
        *,
        document: ChunkDocumentMetadata,
        section_path: tuple[str, ...],
    ) -> str:
        config = self._config.contextual_prefix
        section = " / ".join(section_path)
        separator = "\uff1a"
        return "\n".join(
            (
                f"{config.company_label}{separator}{document.company_name}",
                f"{config.document_label}{separator}{document.title}",
                (f"{config.published_date_label}{separator}{document.published_date.isoformat()}"),
                f"{config.section_label}{separator}{section}",
                f"{config.content_label}{separator}",
            )
        )


def _flatten_blocks(document_ir: DocumentIR) -> tuple[tuple[_TextBlock, ...], int]:
    text_blocks: list[_TextBlock] = []
    image_block_count = 0
    for page in document_ir.pages:
        for block in page.blocks:
            if block.block_type == "image":
                image_block_count += 1
                continue
            text = _required_text(block)
            text_blocks.append(
                _TextBlock(
                    block_id=block.block_id,
                    text=text,
                    parser_section_path=block.section_path,
                    page_index=page.page_index,
                    page_number=page.page_number,
                    bbox=block.bbox,
                )
            )
    return tuple(text_blocks), image_block_count


def _required_text(block: BlockIR) -> str:
    if block.block_type != "text" or block.text is None:
        raise ChunkBuildError(
            "document_ir_text_contract_invalid",
            "A text Block is missing its canonical text.",
        )
    return block.text


def _normalize_boilerplate_text(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value).casefold()
    normalized = _DIGIT_PATTERN.sub("#", normalized)
    return _WHITESPACE_PATTERN.sub(" ", normalized).strip()


def _normalize_heading_text(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value)
    return _WHITESPACE_PATTERN.sub(" ", normalized).strip()


def _contains_cjk(value: str) -> bool:
    return any(
        "\u3400" <= character <= "\u4dbf" or "\u4e00" <= character <= "\u9fff"
        for character in value
    )


def _updated_heading_path(
    current: tuple[str, ...],
    *,
    root: tuple[str, ...],
    heading: str,
    kind: str,
) -> tuple[str, ...]:
    if kind == "part":
        return (heading,)
    if kind == "item":
        if current and _PART_HEADING_PATTERN.fullmatch(current[0]):
            return (*current[:1], heading)
        return (heading,)

    if current == root:
        return (heading,)
    if current and _PART_HEADING_PATTERN.fullmatch(current[0]):
        if len(current) >= 2 and _ITEM_HEADING_PATTERN.fullmatch(current[1]):
            return (*current[:2], heading)
        return (*current[:1], heading)
    if current and _ITEM_HEADING_PATTERN.fullmatch(current[0]):
        return (*current[:1], heading)
    return (*current[:-1], heading) if len(current) > 1 else (heading,)


def _slice_from_block(block: _SectionedBlock) -> _SourceSlice:
    start, end = _trim_source_range(block.text, 0, len(block.text))
    return _SourceSlice(
        block_id=block.block_id,
        block_text=block.text,
        section_path=block.section_path,
        page_index=block.page_index,
        page_number=block.page_number,
        bbox=block.bbox,
        start_char=start,
        end_char=end,
    )


def _trim_source_range(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _contiguous_section_runs(
    blocks: Sequence[_SectionedBlock],
) -> tuple[tuple[_SectionedBlock, ...], ...]:
    runs: list[list[_SectionedBlock]] = []
    for block in blocks:
        if not runs or runs[-1][-1].section_path != block.section_path:
            runs.append([block])
        else:
            runs[-1].append(block)
    return tuple(tuple(run) for run in runs)


def _contiguous_page_runs(
    slices: Sequence[_SourceSlice],
) -> tuple[tuple[_SourceSlice, ...], ...]:
    runs: list[list[_SourceSlice]] = []
    for source_slice in slices:
        if not runs or runs[-1][-1].page_index != source_slice.page_index:
            runs.append([source_slice])
        else:
            runs[-1].append(source_slice)
    return tuple(tuple(run) for run in runs)


def _joined_content(slices: Iterable[_SourceSlice]) -> str:
    return "\n\n".join(source_slice.text for source_slice in slices)


def _source_span(
    source_slice: _SourceSlice,
    *,
    overlap_from_previous: bool | None = None,
) -> ChunkSourceSpan:
    return ChunkSourceSpan(
        block_id=source_slice.block_id,
        page_index=source_slice.page_index,
        page_number=source_slice.page_number,
        start_char=source_slice.start_char,
        end_char=source_slice.end_char,
        bbox=source_slice.bbox,
        overlap_from_previous=(
            source_slice.overlap_from_previous
            if overlap_from_previous is None
            else overlap_from_previous
        ),
    )


def _child_candidate(
    parent_ordinal: int,
    slices: tuple[_SourceSlice, ...],
    tokenizer: UnicodeBudgetTokenizer,
) -> _ChildCandidate:
    content = _joined_content(slices)
    return _ChildCandidate(
        parent_ordinal=parent_ordinal,
        slices=slices,
        content=content,
        token_count=tokenizer.count(content),
        forced_split=any(item.forced_split for item in slices),
    )


def _ordered_unique_rects(
    slices: Sequence[_SourceSlice],
) -> tuple[NormalizedRect, ...]:
    rects: list[NormalizedRect] = []
    identities: set[tuple[float, float, float, float]] = set()
    for source_slice in slices:
        identity = (
            source_slice.bbox.x0,
            source_slice.bbox.y0,
            source_slice.bbox.x1,
            source_slice.bbox.y1,
        )
        if identity not in identities:
            identities.add(identity)
            rects.append(source_slice.bbox)
    return tuple(rects)


def _represented_character_count(
    blocks: Sequence[_TextBlock],
    children: Sequence[ChildChunk],
) -> int:
    ranges_by_block: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for child in children:
        for span in child.source_spans:
            ranges_by_block[span.block_id].append((span.start_char, span.end_char))

    represented = 0
    for block in blocks:
        ranges = sorted(ranges_by_block.get(block.block_id, ()))
        if not ranges:
            continue
        merged: list[list[int]] = []
        for start, end in ranges:
            if not merged or start > merged[-1][1]:
                merged.append([start, end])
            else:
                merged[-1][1] = max(merged[-1][1], end)
        for start, end in merged:
            represented += _non_whitespace_character_count(block.text[start:end])
    return represented


def _non_whitespace_character_count(value: str) -> int:
    return sum(not character.isspace() for character in value)
