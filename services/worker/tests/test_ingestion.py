import hashlib
import json
import urllib.error
from collections.abc import Iterable
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path

import pytest
from alphalens_core.documents import (
    DocumentManifestCatalog,
    DocumentSource,
    LocalDocumentObjectStore,
)
from alphalens_worker.ingestion.service import DocumentIngestionService
from alphalens_worker.ingestion.source import (
    ControlledDocumentDownloader,
    SourceAcquisitionError,
    SourcePolicy,
)


class FakeResponse:
    def __init__(
        self,
        payload: bytes,
        *,
        url: str,
        content_type: str = "application/pdf",
        status: int = 200,
    ) -> None:
        self.status = status
        self.headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(payload)),
        }
        self._payload = payload
        self._url = url
        self._offset = 0

    def read(self, amount: int = -1) -> bytes:
        if self._offset >= len(self._payload):
            return b""
        if amount < 0:
            amount = len(self._payload) - self._offset
        chunk = self._payload[self._offset : self._offset + amount]
        self._offset += len(chunk)
        return chunk

    def geturl(self) -> str:
        return self._url


class FakeOpenUrl:
    def __init__(
        self,
        responses: Iterable[FakeResponse | BaseException],
    ) -> None:
        self._responses = iter(responses)
        self.calls = 0

    def __call__(
        self,
        request: object,
        timeout_seconds: float,
    ) -> AbstractContextManager[FakeResponse]:
        del request, timeout_seconds
        self.calls += 1
        response = next(self._responses)
        if isinstance(response, BaseException):
            raise response
        return nullcontext(response)


def test_ingestion_stores_verified_pdf_and_skips_repeat_download(
    tmp_path: Path,
) -> None:
    payload = b"%PDF-1.7\nAlphaLens controlled ingestion\n"
    manifest_name = _write_manifest(tmp_path / "manifests", payload)
    source_url = "https://example.com/report.pdf"
    open_url = FakeOpenUrl([FakeResponse(payload, url=source_url)])
    store = LocalDocumentObjectStore(tmp_path / "objects")
    service = DocumentIngestionService(
        catalog=DocumentManifestCatalog(tmp_path / "manifests"),
        object_store=store,
        downloader=_build_downloader(open_url),
        staging_directory=tmp_path / "staging",
    )

    first = service.acquire(manifest_name)
    second = service.acquire(manifest_name)

    assert first.status == "STORED"
    assert second.status == "ALREADY_PRESENT"
    assert first.object_key == second.object_key
    assert first.source_hash == f"sha256:{hashlib.sha256(payload).hexdigest()}"
    assert open_url.calls == 1
    assert list((tmp_path / "staging").iterdir()) == []


def test_downloader_retries_one_transport_failure_then_succeeds(
    tmp_path: Path,
) -> None:
    payload = b"%PDF-1.7\nretry fixture"
    source = _source(payload)
    open_url = FakeOpenUrl(
        [
            urllib.error.URLError("temporary"),
            FakeResponse(payload, url=str(source.url)),
        ]
    )
    delays: list[float] = []
    downloader = _build_downloader(
        open_url,
        max_attempts=2,
        retry_sleep=delays.append,
    )

    downloaded = downloader.download(source, staging_directory=tmp_path)

    try:
        assert downloaded.path.read_bytes() == payload
        assert open_url.calls == 2
        assert delays == [1.0]
    finally:
        downloaded.path.unlink(missing_ok=True)


@pytest.mark.parametrize(
    ("payload", "content_type", "expected_code"),
    [
        (b"not-a-pdf", "application/pdf", "source_pdf_magic_invalid"),
        (b"%PDF-1.7\nfixture", "text/html", "source_content_type_invalid"),
    ],
)
def test_downloader_rejects_invalid_source_bytes(
    tmp_path: Path,
    payload: bytes,
    content_type: str,
    expected_code: str,
) -> None:
    source = _source(payload)
    open_url = FakeOpenUrl(
        [
            FakeResponse(
                payload,
                url=str(source.url),
                content_type=content_type,
            )
        ]
    )

    with pytest.raises(SourceAcquisitionError) as raised:
        _build_downloader(open_url).download(source, staging_directory=tmp_path)

    assert raised.value.code == expected_code
    assert list(tmp_path.iterdir()) == []


def test_downloader_rejects_private_resolution_before_network(
    tmp_path: Path,
) -> None:
    payload = b"%PDF-1.7\nfixture"
    source = _source(payload)
    open_url = FakeOpenUrl([FakeResponse(payload, url=str(source.url))])
    downloader = ControlledDocumentDownloader(
        SourcePolicy(allowed_hosts=frozenset({"example.com"}), max_attempts=1),
        open_url=open_url,
        resolve_addresses=lambda _host, _port: ["127.0.0.1"],
        retry_sleep=lambda _delay: None,
    )

    with pytest.raises(SourceAcquisitionError) as raised:
        downloader.download(source, staging_directory=tmp_path)

    assert raised.value.code == "source_address_not_public"
    assert open_url.calls == 0
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("response_url", "expected_sha256", "expected_code"),
    [
        (
            "https://redirected.example/report.pdf",
            None,
            "source_redirect_forbidden",
        ),
        (
            "https://example.com/report.pdf",
            "0" * 64,
            "source_sha256_mismatch",
        ),
    ],
)
def test_downloader_rejects_redirects_and_hash_mismatches(
    tmp_path: Path,
    response_url: str,
    expected_sha256: str | None,
    expected_code: str,
) -> None:
    payload = b"%PDF-1.7\nidentity fixture"
    source = DocumentSource(
        name="Example",
        url="https://example.com/report.pdf",
        allowed_host="example.com",
        expected_sha256=expected_sha256 or hashlib.sha256(payload).hexdigest(),
        expected_size_bytes=len(payload),
        file_name="report.pdf",
    )
    open_url = FakeOpenUrl([FakeResponse(payload, url=response_url)])

    with pytest.raises(SourceAcquisitionError) as raised:
        _build_downloader(open_url).download(source, staging_directory=tmp_path)

    assert raised.value.code == expected_code
    assert list(tmp_path.iterdir()) == []


def test_downloader_enforces_stream_size_limit(tmp_path: Path) -> None:
    payload = b"%PDF-1.7\npayload larger than policy"
    source = _source(payload)
    open_url = FakeOpenUrl([FakeResponse(payload, url=str(source.url))])
    downloader = ControlledDocumentDownloader(
        SourcePolicy(
            allowed_hosts=frozenset({"example.com"}),
            max_bytes=len(payload) - 1,
            timeout_seconds=1,
            max_attempts=1,
        ),
        open_url=open_url,
        resolve_addresses=lambda _host, _port: ["93.184.216.34"],
        retry_sleep=lambda _delay: None,
    )

    with pytest.raises(SourceAcquisitionError) as raised:
        downloader.download(source, staging_directory=tmp_path)

    assert raised.value.code == "source_too_large"
    assert list(tmp_path.iterdir()) == []


def _build_downloader(
    open_url: FakeOpenUrl,
    *,
    max_attempts: int = 1,
    retry_sleep: object | None = None,
) -> ControlledDocumentDownloader:
    sleep = retry_sleep if callable(retry_sleep) else (lambda _delay: None)
    return ControlledDocumentDownloader(
        SourcePolicy(
            allowed_hosts=frozenset({"example.com"}),
            max_bytes=1024,
            timeout_seconds=1,
            max_attempts=max_attempts,
        ),
        open_url=open_url,
        resolve_addresses=lambda _host, _port: ["93.184.216.34"],
        retry_sleep=sleep,
    )


def _source(payload: bytes) -> DocumentSource:
    return DocumentSource(
        name="Example",
        url="https://example.com/report.pdf",
        allowed_host="example.com",
        expected_sha256=hashlib.sha256(payload).hexdigest(),
        expected_size_bytes=len(payload),
        file_name="report.pdf",
    )


def _write_manifest(directory: Path, payload: bytes) -> str:
    directory.mkdir(parents=True)
    manifest_name = "fixture.json"
    (directory / manifest_name).write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "manifest_id": "worker.fixture",
                "verified_at": "2026-07-31",
                "document": {
                    "document_id": "document_worker_fixture",
                    "company_code": "TEST",
                    "company_name": "Test Company",
                    "title": "Worker Fixture",
                    "document_type": "10-K",
                    "published_date": "2026-01-01",
                    "source": _source(payload).model_dump(mode="json"),
                },
            }
        ),
        encoding="utf-8",
    )
    return manifest_name
