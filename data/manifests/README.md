# Public-data manifests

This directory will contain versioned metadata manifests for public filings and offline market-data snapshots. Raw and processed data are intentionally excluded from Git.

Current fixtures and temporal sources:

- `apple-2024-10k.fixture.json`: provenance and page locator for the deterministic
  research slice. Its byte size and SHA-256 were verified on 2026-07-31. The source
  PDF is never committed; runtime availability is derived from object storage.
- nine `*.temporal-v1.json` Manifests extend the corpus to Apple 2023–2025 and
  NVIDIA FY2025 10-Q/10-K filings;
- all ten corpus sources use direct HTTPS PDF URLs, exact allowed Hosts, byte
  sizes, MIME type, and SHA-256;
- the NVIDIA delivery Host is
  `d18rn0p25nwr6d.cloudfront.net`; the Apple Host remains `s2.q4cdn.com`.

The canonical document list, order, relations, and split live in
`data/corpora/temporal-repurchase-foundation-v1.json`. Raw PDFs remain outside Git.
