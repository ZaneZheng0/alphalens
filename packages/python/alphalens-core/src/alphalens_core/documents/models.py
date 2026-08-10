"""Frozen contracts for public-document manifests and immutable source objects."""

from datetime import date, datetime
from pathlib import PurePath
from typing import Literal

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

DOCUMENT_ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{2,127}$"
MANIFEST_ID_PATTERN = r"^[a-z0-9][a-z0-9._-]{2,127}$"
SHA256_PATTERN = r"^[0-9a-f]{64}$"
HOST_PATTERN = r"^[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$"


def build_source_object_key(document_id: str, sha256: str) -> str:
    """Build the only supported object key for an immutable source PDF."""

    return f"documents/{document_id}/source/{sha256}.pdf"


class DocumentDomainModel(BaseModel):
    """Base model for immutable document-domain values."""

    model_config = ConfigDict(frozen=True)


class DocumentSource(DocumentDomainModel):
    """Trusted acquisition metadata committed in a versioned manifest."""

    name: str = Field(min_length=1, max_length=200)
    url: AnyHttpUrl
    allowed_host: str = Field(pattern=HOST_PATTERN)
    media_type: Literal["application/pdf"] = "application/pdf"
    expected_sha256: str = Field(pattern=SHA256_PATTERN)
    expected_size_bytes: int = Field(ge=1)
    file_name: str = Field(min_length=5, max_length=180)

    @field_validator("allowed_host")
    @classmethod
    def normalize_allowed_host(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("file_name")
    @classmethod
    def validate_file_name(cls, value: str) -> str:
        stripped = value.strip()
        if (
            PurePath(stripped).name != stripped
            or "/" in stripped
            or "\\" in stripped
            or not stripped.lower().endswith(".pdf")
        ):
            raise ValueError("file_name must be a path-free PDF filename")
        return stripped

    @model_validator(mode="after")
    def validate_source_boundary(self) -> "DocumentSource":
        if self.url.scheme != "https":
            raise ValueError("document sources must use HTTPS")
        if self.url.host is None or self.url.host.lower() != self.allowed_host:
            raise ValueError("source URL host must match allowed_host exactly")
        if self.url.username is not None or self.url.password is not None:
            raise ValueError("source URL credentials are forbidden")
        if self.url.port not in (None, 443):
            raise ValueError("document sources may only use the default HTTPS port")
        if self.url.fragment is not None:
            raise ValueError("source URL fragments are forbidden")
        return self


class DocumentManifestEntry(DocumentDomainModel):
    """Document metadata used by ingestion, APIs, and fixture projection."""

    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    company_name: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=500)
    document_type: str = Field(min_length=1, max_length=80)
    event_type: str | None = Field(default=None, max_length=80)
    published_date: date
    report_period: str | None = Field(default=None, max_length=80)
    event_date: date | None = None
    source: DocumentSource


class CitationFixtureLocator(DocumentDomainModel):
    """Optional server-maintained locator retained for the deterministic fixture."""

    citation_id: str = Field(min_length=1, max_length=160)
    section: str = Field(min_length=1, max_length=300)
    pdf_page_number: int = Field(ge=1)
    printed_page_label: str = Field(min_length=1, max_length=40)


class FixtureCapabilityScope(DocumentDomainModel):
    """Honest disclosure of capabilities that the fixture did not execute."""

    retrieval_performed: Literal[False] = False
    model_called: Literal[False] = False
    source_pdf_committed_to_git: Literal[False] = False


class DocumentManifest(DocumentDomainModel):
    """Versioned manifest for one immutable public document."""

    schema_version: Literal["1.0"]
    manifest_id: str = Field(pattern=MANIFEST_ID_PATTERN)
    verified_at: date
    document: DocumentManifestEntry
    citation_locator: CitationFixtureLocator | None = None
    scope: FixtureCapabilityScope = Field(default_factory=FixtureCapabilityScope)


class StoredDocumentObject(DocumentDomainModel):
    """Trusted metadata attached to an immutable source object."""

    object_key: str
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    sha256: str = Field(pattern=SHA256_PATTERN)
    size_bytes: int = Field(ge=1)
    content_type: Literal["application/pdf"]
    stored_at: datetime
    etag: str | None = None

    @model_validator(mode="after")
    def validate_object_identity(self) -> "StoredDocumentObject":
        expected_key = build_source_object_key(self.document_id, self.sha256)
        if self.object_key != expected_key:
            raise ValueError("object_key does not match document_id and sha256")
        if self.stored_at.tzinfo is None or self.stored_at.utcoffset() is None:
            raise ValueError("stored_at must include a timezone")
        return self


class StoredObjectWriteResult(DocumentDomainModel):
    """Result of an idempotent immutable object write."""

    stored_object: StoredDocumentObject
    created: bool
