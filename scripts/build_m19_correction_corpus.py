"""Author and verify the frozen TransUnion correction corpus from local artifacts."""

from __future__ import annotations

import argparse
import hashlib
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from alphalens_core.chunks import parse_chunk_set_bytes
from alphalens_core.documents import (
    DocumentManifest,
    DocumentManifestCatalog,
    parse_document_ir_bytes,
)
from alphalens_core.temporal import (
    CorrectionCorpus,
    CorrectionDocument,
    CorrectionDocumentRole,
    CorrectionEvidenceLocator,
    CorrectionFieldAlias,
    CorrectionItem,
    CorrectionRelation,
    CorrectionResolutionConfig,
    UnchangedField,
    canonical_correction_config_bytes,
    canonical_correction_corpus_bytes,
)

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_DIRECTORY = ROOT / "data" / "manifests"
RAW_DIRECTORY = ROOT / "data" / "raw" / "documents"
OUTPUT_PATH = ROOT / "data" / "corpora" / "transunion-correction-foundation-v1.json"
CONFIG_PATH = ROOT / "configs" / "temporal" / "correction-aware-temporal-v1.json"

ORIGINAL_MANIFEST = "transunion-2023-q3-10q.original-v1.json"
CORRECTION_MANIFEST = "transunion-2023-q3-10qa.correction-v1.json"
SUPPLEMENT_MANIFEST = "transunion-2024-q3-10q.supplement-v1.json"

ORIGINAL_DOCUMENT = "document_transunion_2023_q3_10q_original"
CORRECTION_DOCUMENT = "document_transunion_2023_q3_10qa_correction"
SUPPLEMENT_DOCUMENT = "document_transunion_2024_q3_10q_supplement"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build the canonical M19 TransUnion correction corpus."
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write the canonical corpus; otherwise verify the committed file.",
    )
    return parser


def main() -> None:
    arguments = build_parser().parse_args()
    corpus = build_corpus()
    config = build_config(corpus)
    payload = canonical_correction_corpus_bytes(corpus)
    config_payload = canonical_correction_config_bytes(config)
    if arguments.write:
        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_PATH.write_bytes(payload)
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_bytes(config_payload)
        print(f"Wrote {OUTPUT_PATH}")
        print(f"Wrote {CONFIG_PATH}")
    else:
        if not OUTPUT_PATH.is_file():
            raise SystemExit(f"Committed corpus is missing: {OUTPUT_PATH}")
        if OUTPUT_PATH.read_bytes() != payload:
            raise SystemExit("Committed correction corpus does not match artifacts")
        if not CONFIG_PATH.is_file():
            raise SystemExit(f"Committed config is missing: {CONFIG_PATH}")
        if CONFIG_PATH.read_bytes() != config_payload:
            raise SystemExit("Committed correction config does not match corpus")
        print(f"Verified {OUTPUT_PATH}")
        print(f"Verified {CONFIG_PATH}")
    print(
        {
            "corpus_fingerprint": corpus.fingerprint,
            "config_fingerprint": config.fingerprint,
            "documents": len(corpus.documents),
            "evidence": len(corpus.evidence),
            "relations": len(corpus.relations),
            "correction_items": len(corpus.correction_items),
        }
    )


def build_config(corpus: CorrectionCorpus) -> CorrectionResolutionConfig:
    return CorrectionResolutionConfig(
        schema_version="1.0",
        config_version="correction-aware-temporal-v1",
        corpus_id=corpus.corpus_id,
        corpus_version=corpus.corpus_version,
        corpus_fingerprint=corpus.fingerprint,
        supported_company_codes=("TRU",),
        supported_report_periods=("2023-Q3",),
        default_field_path=(
            "financials.goodwill_impairment.three_months_ended_2023_09_30"
        ),
        allowed_relation_types=(
            "CORRECTS",
            "SUPERSEDES",
            "SUPPLEMENTS",
            "CANCELS",
            "REFERENCES",
        ),
        require_explicit_as_of=True,
        no_silent_merge=True,
        maximum_documents=3,
        deterministic_field_router=True,
        answer_model_enabled=False,
        production_approved=False,
        limitations=(
            "The router is bounded to TransUnion Q3 2023 accepted fields.",
            "No answer model or automatic arbitrary-table correction extraction runs.",
        ),
    )


def build_corpus() -> CorrectionCorpus:
    catalog = DocumentManifestCatalog(MANIFEST_DIRECTORY)
    manifest_names = (ORIGINAL_MANIFEST, CORRECTION_MANIFEST, SUPPLEMENT_MANIFEST)
    manifests = {name: catalog.load_manifest(name) for name in manifest_names}
    artifacts = {
        manifest.document.document_id: load_artifacts(manifest.document.document_id)
        for manifest in manifests.values()
    }

    document_roles: tuple[tuple[str, CorrectionDocumentRole], ...] = (
        (ORIGINAL_MANIFEST, "ORIGINAL"),
        (CORRECTION_MANIFEST, "CORRECTION"),
        (SUPPLEMENT_MANIFEST, "SUPPLEMENT"),
    )
    documents = tuple(
        build_document(
            manifests[name],
            artifacts[manifests[name].document.document_id],
            role=role,
        )
        for name, role in document_roles
    )

    evidence = (
        build_locator(
            artifacts[ORIGINAL_DOCUMENT],
            evidence_id="evidence_tru_original_revenue",
            page_number=5,
            block_id=f"block_{ORIGINAL_DOCUMENT}_p0005_b0002",
            required_terms=("Revenue", "968.7"),
        ),
        build_locator(
            artifacts[ORIGINAL_DOCUMENT],
            evidence_id="evidence_tru_original_income_table",
            page_number=5,
            block_id=f"block_{ORIGINAL_DOCUMENT}_p0005_b0003",
            required_terms=("Goodwill impairment", "495.0", "1,286.0", "(317.3)"),
        ),
        build_locator(
            artifacts[ORIGINAL_DOCUMENT],
            evidence_id="evidence_tru_original_net_income",
            page_number=5,
            block_id=f"block_{ORIGINAL_DOCUMENT}_p0005_b0005",
            required_terms=("Net income (loss) attributable to TransUnion", "(399.8)"),
        ),
        build_locator(
            artifacts[CORRECTION_DOCUMENT],
            evidence_id="evidence_tru_correction_error",
            page_number=3,
            block_id=f"block_{CORRECTION_DOCUMENT}_p0003_b0003",
            required_terms=("overstatement of $81.0 million", "goodwill impairment"),
        ),
        build_locator(
            artifacts[CORRECTION_DOCUMENT],
            evidence_id="evidence_tru_correction_scope",
            page_number=3,
            block_id=f"block_{CORRECTION_DOCUMENT}_p0003_b0005",
            required_terms=("neither updates nor modifies", "Original Q3 2023 10-Q"),
        ),
        build_locator(
            artifacts[CORRECTION_DOCUMENT],
            evidence_id="evidence_tru_correction_income_table",
            page_number=12,
            block_id=f"block_{CORRECTION_DOCUMENT}_p0012_b0001",
            required_terms=("As Reported", "As Restated", "495.0", "414.0"),
        ),
        build_locator(
            artifacts[CORRECTION_DOCUMENT],
            evidence_id="evidence_tru_correction_net_income",
            page_number=12,
            block_id=f"block_{CORRECTION_DOCUMENT}_p0012_b0002",
            required_terms=("Net income (loss) attributable to", "(399.8)", "(318.8)"),
        ),
        build_locator(
            artifacts[SUPPLEMENT_DOCUMENT],
            evidence_id="evidence_tru_supplement_comparative_table",
            page_number=33,
            block_id=f"block_{SUPPLEMENT_DOCUMENT}_p0033_b0010",
            required_terms=("Goodwill impairment", "414.0"),
        ),
    )
    correction_effective = datetime(2024, 1, 22, tzinfo=UTC)
    supplement_effective = datetime(2024, 10, 24, tzinfo=UTC)
    relation_id = "relation_tru_2024_10qa_corrects_2023_q3_10q"
    relations = (
        CorrectionRelation(
            relation_id=relation_id,
            relation_type="CORRECTS",
            scope="FIELD_LEVEL",
            source_document_id=CORRECTION_DOCUMENT,
            target_document_id=ORIGINAL_DOCUMENT,
            effective_at=correction_effective,
            evidence_ids=(
                "evidence_tru_correction_error",
                "evidence_tru_correction_scope",
            ),
            rationale=(
                "Amendment No. 1 identifies an $81.0 million goodwill-impairment "
                "overstatement and explicitly limits the amendment to specified "
                "restated information rather than replacing all original content."
            ),
        ),
        CorrectionRelation(
            relation_id="relation_tru_2024_q3_supplements_2024_10qa",
            relation_type="SUPPLEMENTS",
            scope="FIELD_LEVEL",
            source_document_id=SUPPLEMENT_DOCUMENT,
            target_document_id=CORRECTION_DOCUMENT,
            effective_at=supplement_effective,
            evidence_ids=("evidence_tru_supplement_comparative_table",),
            rationale=(
                "The later Q3 2024 filing presents the Q3 2023 comparative goodwill "
                "impairment as $414.0 million, confirming the restated value."
            ),
        ),
    )
    correction_items = (
        correction_item(
            correction_id="correction_tru_goodwill_impairment_q3_2023",
            relation_id=relation_id,
            field_path="financials.goodwill_impairment.three_months_ended_2023_09_30",
            field_label="Goodwill impairment",
            old_value="495.0",
            new_value="414.0",
            old_evidence_id="evidence_tru_original_income_table",
            new_evidence_id="evidence_tru_correction_income_table",
            effective_at=correction_effective,
        ),
        correction_item(
            correction_id="correction_tru_total_operating_expenses_q3_2023",
            relation_id=relation_id,
            field_path="financials.total_operating_expenses.three_months_ended_2023_09_30",
            field_label="Total operating expenses",
            old_value="1286.0",
            new_value="1205.0",
            old_evidence_id="evidence_tru_original_income_table",
            new_evidence_id="evidence_tru_correction_income_table",
            effective_at=correction_effective,
        ),
        correction_item(
            correction_id="correction_tru_operating_income_loss_q3_2023",
            relation_id=relation_id,
            field_path="financials.operating_income_loss.three_months_ended_2023_09_30",
            field_label="Operating income (loss)",
            old_value="-317.3",
            new_value="-236.3",
            old_evidence_id="evidence_tru_original_income_table",
            new_evidence_id="evidence_tru_correction_income_table",
            effective_at=correction_effective,
        ),
        correction_item(
            correction_id="correction_tru_net_income_attributable_q3_2023",
            relation_id=relation_id,
            field_path=(
                "financials.net_income_loss_attributable_to_transunion."
                "three_months_ended_2023_09_30"
            ),
            field_label="Net income (loss) attributable to TransUnion",
            old_value="-399.8",
            new_value="-318.8",
            old_evidence_id="evidence_tru_original_net_income",
            new_evidence_id="evidence_tru_correction_net_income",
            effective_at=correction_effective,
        ),
    )
    unchanged_fields = (
        UnchangedField(
            field_path="financials.revenue.three_months_ended_2023_09_30",
            field_label="Revenue",
            report_period="2023-Q3",
            unit="USD millions",
            value=Decimal("968.7"),
            evidence_id="evidence_tru_original_revenue",
            rationale=(
                "The amendment does not list Q3 2023 revenue as a corrected field, "
                "so the original revenue Evidence remains citable."
            ),
        ),
    )
    field_aliases = (
        CorrectionFieldAlias(
            field_path=correction_items[0].field_path,
            aliases=("goodwill impairment", "goodwill write-down", "商誉减值"),
        ),
        CorrectionFieldAlias(
            field_path=correction_items[1].field_path,
            aliases=("total operating expenses", "operating expenses", "总营业费用"),
        ),
        CorrectionFieldAlias(
            field_path=correction_items[2].field_path,
            aliases=("operating income", "operating loss", "营业利润", "营业亏损"),
        ),
        CorrectionFieldAlias(
            field_path=correction_items[3].field_path,
            aliases=(
                "net income attributable to transunion",
                "net loss attributable to transunion",
                "归属于 transunion 的净利润",
                "归属于 transunion 的净亏损",
            ),
        ),
        CorrectionFieldAlias(
            field_path=unchanged_fields[0].field_path,
            aliases=("revenue", "sales", "营收", "收入"),
        ),
    )
    return CorrectionCorpus(
        schema_version="1.0",
        corpus_id="transunion_correction_foundation",
        corpus_version="transunion_correction_foundation_v1",
        frozen_on=date(2026, 8, 5),
        company_code="TRU",
        event_id="event_tru_q3_2023_financial_restatement",
        event_type="financial_statement_correction",
        report_period="2023-Q3",
        documents=documents,
        evidence=evidence,
        relations=relations,
        correction_items=correction_items,
        unchanged_fields=unchanged_fields,
        field_aliases=field_aliases,
        conflict_policy="NO_SILENT_MERGE_LATEST_EXPLICIT_V1",
        production_approved=False,
        limitations=(
            "Core correction fields are manually labeled against exact public "
            "PDF Blocks as permitted by PRD 33.4.",
            "The corpus contains one real company correction chain and is not "
            "the M21 final corpus.",
            "No generative answer model or arbitrary table-correction extraction is executed.",
        ),
    )


def correction_item(
    *,
    correction_id: str,
    relation_id: str,
    field_path: str,
    field_label: str,
    old_value: str,
    new_value: str,
    old_evidence_id: str,
    new_evidence_id: str,
    effective_at: datetime,
) -> CorrectionItem:
    old_decimal = Decimal(old_value)
    new_decimal = Decimal(new_value)
    return CorrectionItem(
        correction_id=correction_id,
        relation_id=relation_id,
        field_path=field_path,
        field_label=field_label,
        report_period="2023-Q3",
        unit="USD millions",
        old_value=old_decimal,
        new_value=new_decimal,
        adjustment=new_decimal - old_decimal,
        effective_at=effective_at,
        old_evidence_id=old_evidence_id,
        new_evidence_id=new_evidence_id,
        rationale=(
            f"Amendment No. 1 explicitly restates {field_label} from "
            f"{old_value} to {new_value} USD millions for Q3 2023."
        ),
    )


class ArtifactBundle:
    def __init__(self, document_id: str, document_ir_path: Path, chunk_set_path: Path) -> None:
        self.document_id = document_id
        self.document_ir_path = document_ir_path
        self.chunk_set_path = chunk_set_path
        self.document_ir_payload = document_ir_path.read_bytes()
        self.chunk_set_payload = chunk_set_path.read_bytes()
        self.document_ir = parse_document_ir_bytes(self.document_ir_payload)
        self.chunk_set = parse_chunk_set_bytes(self.chunk_set_payload)


def load_artifacts(document_id: str) -> ArtifactBundle:
    root = RAW_DIRECTORY / document_id / "derived"
    document_ir_path = only_payload(root / "document-ir")
    chunk_set_path = only_payload(root / "chunk-set")
    return ArtifactBundle(document_id, document_ir_path, chunk_set_path)


def only_payload(root: Path) -> Path:
    values = tuple(
        path
        for path in root.rglob("*.json")
        if not path.name.endswith(".metadata.json")
    )
    if len(values) != 1:
        raise SystemExit(f"Expected one artifact below {root}, found {len(values)}")
    return values[0]


def build_document(
    manifest: DocumentManifest,
    artifact: ArtifactBundle,
    *,
    role: CorrectionDocumentRole,
) -> CorrectionDocument:
    document = manifest.document
    if document.report_period is None:
        raise SystemExit("Correction Manifest requires report_period")
    if artifact.document_ir.document_id != document.document_id:
        raise SystemExit("DocumentIR identity conflicts with Manifest")
    if artifact.chunk_set.document_id != document.document_id:
        raise SystemExit("ChunkSet identity conflicts with Manifest")
    return CorrectionDocument(
        manifest_file_name=f"{manifest.manifest_id}.json",
        document_id=document.document_id,
        company_code=document.company_code,
        title=document.title,
        document_type=document.document_type,
        report_period=document.report_period,
        published_date=document.published_date,
        role=role,
        source_sha256=document.source.expected_sha256,
        document_ir_sha256=hashlib.sha256(artifact.document_ir_payload).hexdigest(),
        chunk_set_sha256=hashlib.sha256(artifact.chunk_set_payload).hexdigest(),
    )


def build_locator(
    artifact: ArtifactBundle,
    *,
    evidence_id: str,
    page_number: int,
    block_id: str,
    required_terms: tuple[str, ...],
) -> CorrectionEvidenceLocator:
    page = artifact.document_ir.pages[page_number - 1]
    block = next((value for value in page.blocks if value.block_id == block_id), None)
    if block is None or block.text is None:
        raise SystemExit(f"Evidence Block {block_id} is unavailable")
    if any(value.casefold() not in block.text.casefold() for value in required_terms):
        raise SystemExit(f"Evidence Block {block_id} does not contain required terms")
    children = tuple(
        value
        for value in artifact.chunk_set.children
        if any(span.block_id == block_id for span in value.source_spans)
    )
    if not children:
        raise SystemExit(f"Evidence Block {block_id} has no Child coverage")
    section_path = children[0].section_path
    if any(value.section_path != section_path for value in children):
        raise SystemExit(f"Evidence Block {block_id} crosses section paths")
    return CorrectionEvidenceLocator(
        evidence_id=evidence_id,
        document_id=artifact.document_id,
        block_id=block_id,
        chunk_ids=tuple(value.chunk_id for value in children),
        page_index=page_number - 1,
        page_number=page_number,
        section_path=section_path,
        bbox=(block.bbox,),
        quote=block.text,
    )


if __name__ == "__main__":
    main()
