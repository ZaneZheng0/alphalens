"""Allowlisted, size-bounded, byte-verified PDF acquisition."""

import hashlib
import ipaddress
import os
import socket
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass
from http.client import HTTPMessage
from pathlib import Path
from typing import IO, Protocol, cast
from urllib.parse import urlsplit

from alphalens_core.documents import DocumentSource

DOWNLOAD_CHUNK_SIZE = 1024 * 1024


class SourceAcquisitionError(RuntimeError):
    """Actionable failure raised by the controlled source boundary."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


class _SourceResponse(Protocol):
    status: int
    headers: Mapping[str, str]

    def read(self, amount: int = -1) -> bytes: ...

    def geturl(self) -> str: ...


class _OpenUrl(Protocol):
    def __call__(
        self,
        request: urllib.request.Request,
        timeout_seconds: float,
    ) -> AbstractContextManager[_SourceResponse]: ...


class _RejectRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        del req, fp, code, msg, headers, newurl
        return None


_NO_REDIRECT_OPENER = urllib.request.build_opener(_RejectRedirects())


def _open_without_redirects(
    request: urllib.request.Request,
    timeout_seconds: float,
) -> AbstractContextManager[_SourceResponse]:
    return cast(
        AbstractContextManager[_SourceResponse],
        _NO_REDIRECT_OPENER.open(request, timeout=timeout_seconds),
    )


def _resolve_addresses(host: str, port: int) -> Iterable[str]:
    addresses: set[str] = set()
    for address in socket.getaddrinfo(
        host,
        port,
        type=socket.SOCK_STREAM,
    ):
        resolved_address = address[4][0]
        if isinstance(resolved_address, str):
            addresses.add(resolved_address)
    if not addresses:
        raise SourceAcquisitionError(
            "source_dns_empty",
            "The allowlisted source host did not resolve to an address.",
            retryable=True,
        )
    return sorted(addresses)


@dataclass(frozen=True)
class SourcePolicy:
    """Runtime policy applied in addition to versioned manifest validation."""

    allowed_hosts: frozenset[str]
    max_bytes: int = 64 * 1024 * 1024
    timeout_seconds: float = 45.0
    max_attempts: int = 2

    def __post_init__(self) -> None:
        normalized_hosts = frozenset(
            host.strip().lower() for host in self.allowed_hosts if host.strip()
        )
        if not normalized_hosts:
            raise ValueError("allowed_hosts must not be empty")
        if self.max_bytes < 1:
            raise ValueError("max_bytes must be positive")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if not 1 <= self.max_attempts <= 3:
            raise ValueError("max_attempts must be between 1 and 3")
        object.__setattr__(self, "allowed_hosts", normalized_hosts)


@dataclass(frozen=True)
class DownloadedDocument:
    """Validated temporary PDF produced by the source boundary."""

    path: Path
    sha256: str
    size_bytes: int
    content_type: str


class ControlledDocumentDownloader:
    """Download one manifest-owned PDF without exposing arbitrary networking."""

    def __init__(
        self,
        policy: SourcePolicy,
        *,
        open_url: _OpenUrl = _open_without_redirects,
        resolve_addresses: Callable[[str, int], Iterable[str]] = _resolve_addresses,
        retry_sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._policy = policy
        self._open_url = open_url
        self._resolve_addresses = resolve_addresses
        self._retry_sleep = retry_sleep

    def download(
        self,
        source: DocumentSource,
        *,
        staging_directory: Path,
    ) -> DownloadedDocument:
        """Acquire and validate a source with finite transport retries."""

        self._validate_source_policy(source)
        last_error: SourceAcquisitionError | None = None

        for attempt in range(1, self._policy.max_attempts + 1):
            try:
                return self._download_once(source, staging_directory)
            except SourceAcquisitionError as error:
                last_error = error
                if not error.retryable or attempt == self._policy.max_attempts:
                    raise
                self._retry_sleep(min(float(2 ** (attempt - 1)), 2.0))

        raise SourceAcquisitionError(
            "source_attempts_exhausted",
            "The source could not be acquired within the finite retry limit.",
        ) from last_error

    def _validate_source_policy(self, source: DocumentSource) -> None:
        source_url = str(source.url)
        parsed = urlsplit(source_url)
        host = (parsed.hostname or "").lower()

        if parsed.scheme != "https" or host != source.allowed_host:
            raise SourceAcquisitionError(
                "source_manifest_boundary_invalid",
                "The source no longer satisfies the versioned HTTPS host boundary.",
            )
        if host not in self._policy.allowed_hosts:
            raise SourceAcquisitionError(
                "source_host_not_allowlisted",
                f"Source host {host!r} is not enabled by worker configuration.",
            )

        try:
            addresses = self._resolve_addresses(host, 443)
            parsed_addresses = [ipaddress.ip_address(address) for address in addresses]
        except SourceAcquisitionError:
            raise
        except (OSError, ValueError) as error:
            raise SourceAcquisitionError(
                "source_dns_failed",
                "The allowlisted source host could not be resolved safely.",
                retryable=True,
            ) from error

        if not parsed_addresses or any(not address.is_global for address in parsed_addresses):
            raise SourceAcquisitionError(
                "source_address_not_public",
                "The allowlisted source host resolved to a non-public address.",
            )

    def _download_once(
        self,
        source: DocumentSource,
        staging_directory: Path,
    ) -> DownloadedDocument:
        staging_directory.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix="alphalens-source-",
            suffix=".part",
            dir=staging_directory,
        )
        os.close(descriptor)
        temporary_path = Path(temporary_name)

        try:
            request = urllib.request.Request(
                str(source.url),
                headers={
                    "Accept": "application/pdf",
                    "User-Agent": "AlphaLens-Document-Ingestion/0.1",
                },
                method="GET",
            )
            try:
                response_context = self._open_url(
                    request,
                    self._policy.timeout_seconds,
                )
            except urllib.error.HTTPError as error:
                raise self._map_http_error(error) from error
            except (TimeoutError, urllib.error.URLError, OSError) as error:
                raise SourceAcquisitionError(
                    "source_transport_failed",
                    "The public source could not be reached.",
                    retryable=True,
                ) from error

            try:
                with response_context as response:
                    return self._stream_response(
                        response,
                        source=source,
                        temporary_path=temporary_path,
                    )
            except urllib.error.HTTPError as error:
                raise self._map_http_error(error) from error
            except SourceAcquisitionError:
                raise
            except (TimeoutError, urllib.error.URLError, OSError) as error:
                raise SourceAcquisitionError(
                    "source_stream_failed",
                    "The public source stream ended unexpectedly.",
                    retryable=True,
                ) from error
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise

    def _stream_response(
        self,
        response: _SourceResponse,
        *,
        source: DocumentSource,
        temporary_path: Path,
    ) -> DownloadedDocument:
        status = response.status
        if status != 200:
            raise SourceAcquisitionError(
                "source_http_status_invalid",
                f"Expected HTTP 200 from the source, received {status}.",
                retryable=status >= 500,
            )
        if response.geturl() != str(source.url):
            raise SourceAcquisitionError(
                "source_redirect_forbidden",
                "Source redirects are forbidden by the controlled acquisition policy.",
            )

        raw_content_type = response.headers.get("Content-Type", "")
        content_type = raw_content_type.split(";", maxsplit=1)[0].strip().lower()
        if content_type != source.media_type:
            raise SourceAcquisitionError(
                "source_content_type_invalid",
                f"Expected {source.media_type}, received {content_type or 'missing'}.",
            )

        content_length = self._parse_content_length(
            response.headers.get("Content-Length")
        )
        if content_length is not None:
            if content_length > self._policy.max_bytes:
                raise SourceAcquisitionError(
                    "source_too_large",
                    "Source Content-Length exceeds the configured limit.",
                )
            if content_length != source.expected_size_bytes:
                raise SourceAcquisitionError(
                    "source_size_mismatch",
                    "Source Content-Length does not match the versioned manifest.",
                )

        digest = hashlib.sha256()
        size_bytes = 0
        magic = bytearray()

        with temporary_path.open("wb") as output:
            while chunk := response.read(DOWNLOAD_CHUNK_SIZE):
                size_bytes += len(chunk)
                if size_bytes > self._policy.max_bytes:
                    raise SourceAcquisitionError(
                        "source_too_large",
                        "Source stream exceeds the configured limit.",
                    )
                if len(magic) < 5:
                    magic.extend(chunk[: 5 - len(magic)])
                digest.update(chunk)
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())

        if bytes(magic) != b"%PDF-":
            raise SourceAcquisitionError(
                "source_pdf_magic_invalid",
                "Downloaded bytes do not start with the PDF magic signature.",
            )
        if size_bytes != source.expected_size_bytes:
            raise SourceAcquisitionError(
                "source_size_mismatch",
                "Downloaded byte size does not match the versioned manifest.",
            )

        sha256 = digest.hexdigest()
        if sha256 != source.expected_sha256:
            raise SourceAcquisitionError(
                "source_sha256_mismatch",
                "Downloaded SHA-256 does not match the versioned manifest.",
            )

        return DownloadedDocument(
            path=temporary_path,
            sha256=sha256,
            size_bytes=size_bytes,
            content_type=content_type,
        )

    @staticmethod
    def _parse_content_length(value: str | None) -> int | None:
        if value is None or not value.strip():
            return None
        try:
            parsed = int(value)
        except ValueError as error:
            raise SourceAcquisitionError(
                "source_content_length_invalid",
                "Source Content-Length is not a valid integer.",
            ) from error
        if parsed < 0:
            raise SourceAcquisitionError(
                "source_content_length_invalid",
                "Source Content-Length must be non-negative.",
            )
        return parsed

    @staticmethod
    def _map_http_error(error: urllib.error.HTTPError) -> SourceAcquisitionError:
        if 300 <= error.code < 400:
            return SourceAcquisitionError(
                "source_redirect_forbidden",
                "Source redirects are forbidden by the controlled acquisition policy.",
            )
        return SourceAcquisitionError(
            "source_http_error",
            f"The public source returned HTTP {error.code}.",
            retryable=error.code >= 500,
        )
