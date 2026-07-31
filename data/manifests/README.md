# Public-data manifests

This directory will contain versioned metadata manifests for public filings and offline market-data snapshots. Raw and processed data are intentionally excluded from Git.

Current fixtures:

- `apple-2024-10k.fixture.json`: provenance and page locator for the deterministic
  research slice. Its byte size and SHA-256 were verified on 2026-07-31. The source
  PDF is never committed; runtime availability is derived from object storage.
