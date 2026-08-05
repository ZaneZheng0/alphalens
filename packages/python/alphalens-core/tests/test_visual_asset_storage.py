"""Tests for immutable visual PNG storage."""

import hashlib

import pytest
from alphalens_core.multimodal import (
    LocalVisualAssetStore,
    VisualAssetStoreIntegrityError,
    build_visual_asset_object_key,
)


def test_local_visual_asset_store_is_idempotent_and_streamable(tmp_path) -> None:
    store = LocalVisualAssetStore(tmp_path)
    payload = b"\x89PNG\r\n\x1a\nvisual-fixture"
    identity = _identity(payload)

    first = store.put_bytes(payload=payload, **identity)
    second = store.put_bytes(payload=payload, **identity)

    assert first.created
    assert not second.created
    assert first.stored_asset == second.stored_asset
    assert b"".join(store.iter_bytes(identity["object_key"])) == payload
    assert b"".join(
        store.iter_bytes(identity["object_key"], offset=8, length=6)
    ) == payload[8:14]


def test_local_visual_asset_store_rejects_tampered_bytes(tmp_path) -> None:
    store = LocalVisualAssetStore(tmp_path)
    payload = b"\x89PNG\r\n\x1a\nvisual-fixture"
    identity = _identity(payload)
    write = store.put_bytes(payload=payload, **identity)
    target = tmp_path.joinpath(*write.stored_asset.object_key.split("/"))
    target.write_bytes(b"\x89PNG\r\n\x1a\ntampered")

    with pytest.raises(VisualAssetStoreIntegrityError):
        store.stat(identity["object_key"])


def test_local_visual_asset_store_rejects_unsafe_object_key(tmp_path) -> None:
    store = LocalVisualAssetStore(tmp_path)
    payload = b"\x89PNG\r\n\x1a\nvisual-fixture"
    identity = _identity(payload)
    identity["object_key"] = "../escape.png"

    with pytest.raises(VisualAssetStoreIntegrityError):
        store.put_bytes(payload=payload, **identity)


def _identity(payload: bytes) -> dict[str, str | int]:
    artifact_id = "artifact_document_apple_2024_10k_p0023_chart_00"
    document_id = "document_apple_2024_10k"
    source_sha256 = "1" * 64
    document_ir_sha256 = "2" * 64
    renderer_fingerprint = "3" * 64
    asset_sha256 = hashlib.sha256(payload).hexdigest()
    return {
        "object_key": build_visual_asset_object_key(
            document_id=document_id,
            source_sha256=source_sha256,
            document_ir_sha256=document_ir_sha256,
            renderer_fingerprint=renderer_fingerprint,
            artifact_id=artifact_id,
            asset_sha256=asset_sha256,
        ),
        "artifact_id": artifact_id,
        "document_id": document_id,
        "source_sha256": source_sha256,
        "document_ir_sha256": document_ir_sha256,
        "renderer_fingerprint": renderer_fingerprint,
        "width_px": 100,
        "height_px": 80,
    }
