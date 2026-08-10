# ruff: noqa: RUF001
import json
from pathlib import Path

import pytest
from alphalens_core.chunks import (
    ChildChunk,
    ChunkConfigError,
    ChunkSet,
    ChunkSetMetrics,
    ChunkSetStoreIntegrityError,
    ChunkSourceSpan,
    LocalChunkSetStore,
    ParentChunk,
    UnicodeBudgetTokenizer,
    build_child_chunk_id,
    build_chunk_set_object_key,
    build_parent_chunk_id,
    canonical_chunk_set_bytes,
    chunk_set_sha256,
    load_chunk_config,
    parse_chunk_set_bytes,
    source_spans_identity,
    text_sha256,
)
from alphalens_core.documents import NormalizedRect

DOCUMENT_ID = "document_chunk_fixture"
DOCUMENT_IR_SHA256 = "b" * 64
SOURCE_SHA256 = "a" * 64


def test_versioned_parent_child_config_has_full_content_fingerprint() -> None:
    repository_root = Path(__file__).resolve().parents[4]

    config = load_chunk_config(repository_root / "configs" / "chunking" / "parent-child-v1.json")

    assert config.config_version == "parent-child-v1"
    assert config.strategy == "structure_aware_parent_child"
    assert config.tokenizer.exact_model_tokens is False
    assert config.child.maximum_units == 700
    assert config.parent.maximum_units == 2500
    assert config.fingerprint == "31e07fd44cc95818b6d90100b3a3a89e20cfbe42f0824de647aa649758a7d7e8"


def test_chunk_config_rejects_invalid_boundaries(tmp_path: Path) -> None:
    repository_root = Path(__file__).resolve().parents[4]
    source = json.loads(
        (repository_root / "configs" / "chunking" / "parent-child-v1.json").read_text(
            encoding="utf-8"
        )
    )
    source["child"]["target_units"] = 900
    config_path = tmp_path / "invalid.json"
    config_path.write_text(json.dumps(source), encoding="utf-8")

    with pytest.raises(ChunkConfigError):
        load_chunk_config(config_path)


def test_unicode_budget_is_deterministic_without_claiming_model_tokens() -> None:
    repository_root = Path(__file__).resolve().parents[4]
    config = load_chunk_config(repository_root / "configs" / "chunking" / "parent-child-v1.json")
    tokenizer = UnicodeBudgetTokenizer(config.tokenizer)

    assert tokenizer.count("abcd") == 1
    assert tokenizer.count("abcde") == 2
    assert tokenizer.count("Alpha Lens 2024") == 4
    assert tokenizer.count("你好，Alpha!") == 6
    assert tokenizer.count(" \n\t ") == 0
    assert tokenizer.config.exact_model_tokens is False


def test_canonical_chunk_set_round_trips_byte_for_byte() -> None:
    chunk_set = _chunk_set("AlphaLens deterministic context")

    first_payload = canonical_chunk_set_bytes(chunk_set)
    second_payload = canonical_chunk_set_bytes(parse_chunk_set_bytes(first_payload))

    assert first_payload == second_payload
    assert first_payload.endswith(b"\n")
    assert chunk_set_sha256(first_payload) == chunk_set_sha256(second_payload)


def test_local_chunk_set_store_is_idempotent_and_detects_conflicts(
    tmp_path: Path,
) -> None:
    repository_root = Path(__file__).resolve().parents[4]
    config = load_chunk_config(repository_root / "configs" / "chunking" / "parent-child-v1.json")
    store = LocalChunkSetStore(tmp_path / "objects")
    first_payload = canonical_chunk_set_bytes(_chunk_set("First deterministic context"))
    conflicting_payload = canonical_chunk_set_bytes(_chunk_set("Conflicting deterministic context"))
    object_key = build_chunk_set_object_key(
        DOCUMENT_ID,
        DOCUMENT_IR_SHA256,
        config.fingerprint,
    )

    first = store.put_bytes(
        object_key=object_key,
        payload=first_payload,
        document_id=DOCUMENT_ID,
        document_ir_sha256=DOCUMENT_IR_SHA256,
        chunk_config_fingerprint=config.fingerprint,
    )
    second = store.put_bytes(
        object_key=object_key,
        payload=first_payload,
        document_id=DOCUMENT_ID,
        document_ir_sha256=DOCUMENT_IR_SHA256,
        chunk_config_fingerprint=config.fingerprint,
    )

    assert first.created is True
    assert second.created is False
    assert store.read_bytes(object_key) == first_payload

    with pytest.raises(ChunkSetStoreIntegrityError, match="conflict"):
        store.put_bytes(
            object_key=object_key,
            payload=conflicting_payload,
            document_id=DOCUMENT_ID,
            document_ir_sha256=DOCUMENT_IR_SHA256,
            chunk_config_fingerprint=config.fingerprint,
        )

    stored_path = store.root / Path(*object_key.split("/"))
    stored_path.write_bytes(b"{}\n")
    with pytest.raises(ChunkSetStoreIntegrityError, match="do not match"):
        store.stat(object_key)


def _chunk_set(content: str) -> ChunkSet:
    repository_root = Path(__file__).resolve().parents[4]
    config = load_chunk_config(repository_root / "configs" / "chunking" / "parent-child-v1.json")
    span = ChunkSourceSpan(
        block_id="block_document_chunk_fixture_p0001_b0000",
        page_index=0,
        page_number=1,
        start_char=0,
        end_char=len(content),
        bbox=NormalizedRect(x0=0.1, y0=0.1, x1=0.9, y1=0.2),
        overlap_from_previous=False,
    )
    source_identity = source_spans_identity((span,))
    content_hash = text_sha256(content)
    parent_id = build_parent_chunk_id(
        document_ir_hash=DOCUMENT_IR_SHA256,
        chunk_config_fingerprint=config.fingerprint,
        ordinal=0,
        content_hash=content_hash,
        source_identity=source_identity,
    )
    child_id = build_child_chunk_id(
        document_ir_hash=DOCUMENT_IR_SHA256,
        chunk_config_fingerprint=config.fingerprint,
        ordinal=0,
        content_hash=content_hash,
        source_identity=source_identity,
    )
    prefix = "\n".join(
        (
            "公司：AlphaLens",
            "文档：Chunk Fixture",
            "发布日期：2026-01-01",
            "章节：Fixture",
            "内容：",
        )
    )
    tokenizer = UnicodeBudgetTokenizer(config.tokenizer)
    child = ChildChunk(
        chunk_id=child_id,
        ordinal=0,
        parent_chunk_id=parent_id,
        section_path=("Fixture",),
        page_index=0,
        page_number=1,
        content_type="paragraph",
        content=content,
        content_hash=content_hash,
        context_prefix=prefix,
        context_prefix_version=config.contextual_prefix.version,
        contextualized_content_hash=text_sha256(f"{prefix}\n{content}"),
        token_count=tokenizer.count(content),
        contextualized_token_count=tokenizer.count(f"{prefix}\n{content}"),
        token_count_exact=False,
        primary_block_id=span.block_id,
        source_block_ids=(span.block_id,),
        source_spans=(span,),
        rects=(span.bbox,),
        forced_split=False,
    )
    parent = ParentChunk(
        parent_chunk_id=parent_id,
        ordinal=0,
        section_path=("Fixture",),
        content_type="section",
        content=content,
        content_hash=content_hash,
        token_count=tokenizer.count(content),
        token_count_exact=False,
        page_start=1,
        page_end=1,
        source_spans=(span,),
        child_chunk_ids=(child_id,),
    )
    non_whitespace = sum(not character.isspace() for character in content)
    return ChunkSet(
        schema_version="1.0",
        document_id=DOCUMENT_ID,
        source_hash=SOURCE_SHA256,
        document_ir_hash=DOCUMENT_IR_SHA256,
        chunk_config_version=config.config_version,
        chunk_config_fingerprint=config.fingerprint,
        strategy=config.strategy,
        tokenizer_name=config.tokenizer.name,
        tokenizer_version=config.tokenizer.version,
        exact_model_tokens=False,
        context_prefix_version=config.contextual_prefix.version,
        excluded_boilerplate_block_ids=(),
        parents=(parent,),
        children=(child,),
        metrics=ChunkSetMetrics(
            source_text_block_count=1,
            included_text_block_count=1,
            excluded_boilerplate_block_count=0,
            ignored_image_block_count=0,
            parent_count=1,
            child_count=1,
            recursive_split_count=0,
            forced_overlap_child_count=0,
            undersized_child_count=1,
            minimum_parent_units=tokenizer.count(content),
            average_parent_units=tokenizer.count(content),
            maximum_parent_units=tokenizer.count(content),
            minimum_child_units=tokenizer.count(content),
            average_child_units=tokenizer.count(content),
            maximum_child_units=tokenizer.count(content),
            maximum_contextualized_child_units=tokenizer.count(f"{prefix}\n{content}"),
            source_non_whitespace_characters=non_whitespace,
            represented_non_whitespace_characters=non_whitespace,
            represented_source_character_ratio=1,
            exact_model_tokens=False,
        ),
    )
