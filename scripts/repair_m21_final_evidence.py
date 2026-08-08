# pyright: reportPrivateUsage=false
"""Repair M21 repurchase labels from frozen DocumentIR and ChunkSet artifacts.

This is an explicit pre-final-holdback data-quality migration. It never fetches
network data, reparses a source, rechunks text, or changes a vector. It replaces
only source-derived repurchase Evidence metadata after validating the exact
DocumentIR and Child coverage already frozen by M21.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

from alphalens_core.documents import (
    build_document_ir_object_key,
    parse_document_ir_bytes,
)
from alphalens_core.final_corpus import (
    FinalCorpusDocument,
    canonical_final_corpus_manifest_bytes,
    parse_final_corpus_manifest_bytes,
    validate_final_corpus_manifest,
)
from alphalens_worker.final_corpus import FinalCorpusBuildError
from alphalens_worker.final_corpus import builder as final_builder
from alphalens_worker.final_index import load_final_chunk_set

_ROOT = Path(__file__).resolve().parents[1]
_CORPUS_PATH = _ROOT / "data" / "corpora" / "alphalens-final-corpus-v1.json"
_RAW_ROOT = _ROOT / "data" / "raw"
_EXPECTED_DEFECTIVE_CORPUS_FINGERPRINT = (
    "7b3ebc970d1582dfde9483077094d4e2f77653c9f50c6e0ccd19b00f546c7aeb"
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--write",
        action="store_true",
        help="Atomically replace only the defective corpus/record Evidence metadata.",
    )
    arguments = parser.parse_args()
    corpus_payload = _CORPUS_PATH.read_bytes()
    corpus = parse_final_corpus_manifest_bytes(corpus_payload)
    validate_final_corpus_manifest(corpus)

    documents: list[FinalCorpusDocument] = []
    changed: list[tuple[FinalCorpusDocument, FinalCorpusDocument]] = []
    scores: list[int] = []
    for document in corpus.documents:
        if "share_repurchase" not in document.event_types:
            documents.append(document)
            continue
        document_ir = parse_document_ir_bytes(_document_ir_path(document).read_bytes())
        chunk_set = load_final_chunk_set(raw_root=_RAW_ROOT, document=document)
        anchor = final_builder._find_repurchase_anchor(
            document_ir,
            chunk_set=chunk_set,
            report_date=document.report_date,
        )
        current = tuple(
            value
            for value in document.evidence_anchors
            if value.evidence_kind == "repurchase"
        )
        if len(current) != 1:
            raise FinalCorpusBuildError(
                "repurchase_evidence_cardinality_invalid",
                f"Expected one repurchase Evidence anchor for {document.document_id}.",
            )
        anchors = tuple(
            anchor if value.evidence_kind == "repurchase" else value
            for value in document.evidence_anchors
        )
        repaired = document.model_copy(update={"evidence_anchors": anchors})
        final_builder._verify_evidence_anchors(
            document=repaired,
            document_ir=document_ir,
            chunk_set=chunk_set,
            chunk_set_source_block_ids={
                block_id
                for child in chunk_set.children
                for block_id in child.source_block_ids
            },
        )
        scores.append(
            final_builder._repurchase_evidence_score(
                anchor.quote,
                report_date=document.report_date,
            )
        )
        documents.append(repaired)
        if repaired != document:
            changed.append((document, repaired))

    repaired_corpus = corpus.model_copy(update={"documents": tuple(documents)})
    validate_final_corpus_manifest(repaired_corpus)
    repaired_payload = canonical_final_corpus_manifest_bytes(repaired_corpus)
    if not changed:
        if repaired_payload != corpus_payload:
            raise FinalCorpusBuildError(
                "repurchase_evidence_canonical_conflict",
                "No Evidence changed but canonical corpus bytes differ.",
            )
        status = "M21_EVIDENCE_ALREADY_REPAIRED"
    elif not arguments.write:
        status = "M21_EVIDENCE_REPAIR_PREVIEW"
    else:
        if corpus.fingerprint != _EXPECTED_DEFECTIVE_CORPUS_FINGERPRINT:
            raise FinalCorpusBuildError(
                "repurchase_evidence_repair_base_conflict",
                "The M21 Evidence repair may only replace the audited defective corpus.",
            )
        _write_repair(
            old_corpus_payload=corpus_payload,
            new_corpus_payload=repaired_payload,
            changed=changed,
            old_fingerprint=corpus.fingerprint,
        )
        status = "M21_EVIDENCE_REPAIRED"

    print(
        json.dumps(
            {
                "status": status,
                "old_corpus_fingerprint": corpus.fingerprint,
                "new_corpus_fingerprint": repaired_corpus.fingerprint,
                "repurchase_document_count": len(scores),
                "changed_document_count": len(changed),
                "minimum_evidence_score": min(scores),
                "maximum_evidence_score": max(scores),
                "network_access": False,
                "document_ir_changed": False,
                "chunk_set_changed": False,
                "vector_changed": False,
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


def _document_ir_path(document: FinalCorpusDocument) -> Path:
    if document.source.source_kind == "sec_inline_xbrl_html":
        return (
            _RAW_ROOT
            / "final-corpus-v1"
            / "documents"
            / document.document_id
            / "document-ir"
            / f"{document.document_ir_sha256}.json"
        )
    return _RAW_ROOT / build_document_ir_object_key(
        document.document_id,
        document.source.source_sha256,
        document.parser_fingerprint,
    )


def _write_repair(
    *,
    old_corpus_payload: bytes,
    new_corpus_payload: bytes,
    changed: list[tuple[FinalCorpusDocument, FinalCorpusDocument]],
    old_fingerprint: str,
) -> None:
    backup_root = _ROOT / ".tmp" / "m21-evidence-repair" / old_fingerprint
    _backup_file(_CORPUS_PATH, backup_root / _CORPUS_PATH.name)
    replacements: list[tuple[Path, bytes]] = []
    for old_document, new_document in changed:
        if old_document.source.source_kind != "sec_inline_xbrl_html":
            continue
        record_path = (
            _RAW_ROOT
            / "final-corpus-v1"
            / "documents"
            / old_document.document_id
            / "record.json"
        )
        current = FinalCorpusDocument.model_validate_json(
            record_path.read_text(encoding="utf-8")
        )
        if current != old_document:
            raise FinalCorpusBuildError(
                "repurchase_evidence_record_conflict",
                f"Cached record drifted for {old_document.document_id}.",
            )
        relative = record_path.relative_to(_RAW_ROOT / "final-corpus-v1")
        _backup_file(record_path, backup_root / relative)
        replacements.append(
            (record_path, final_builder._canonical_json_bytes(new_document.model_dump(mode="json")))
        )
    if _CORPUS_PATH.read_bytes() != old_corpus_payload:
        raise FinalCorpusBuildError(
            "repurchase_evidence_repair_race",
            "The final corpus changed during Evidence repair preparation.",
        )
    for path, payload in replacements:
        _atomic_replace(path, payload)
    _atomic_replace(_CORPUS_PATH, new_corpus_payload)


def _backup_file(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file():
        if destination.read_bytes() != source.read_bytes():
            raise FinalCorpusBuildError(
                "repurchase_evidence_backup_conflict",
                f"Evidence repair backup conflicts at {destination}.",
            )
        return
    if destination.exists():
        raise FinalCorpusBuildError(
            "repurchase_evidence_backup_conflict",
            f"Evidence repair backup path is not a file: {destination}.",
        )
    shutil.copy2(source, destination)


def _atomic_replace(path: Path, payload: bytes) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("xb") as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)


if __name__ == "__main__":
    main()
