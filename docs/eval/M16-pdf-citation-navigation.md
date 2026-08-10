# M16 PDF Citation Navigation

- Status: Completed local acceptance
- Executed on: 2026-08-04
- Upstream Answer Config:
  `dd7dfee670b659b296f4249d66831638ef037d78ee0bd63e132604ca4a6e7324`
- Upstream M15 Dataset:
  `72067fd920003298482dcf56f64083184c5740cc46005a0e4698fb9869776187`
- Upstream M15 Report:
  `896e45a96108ab6b5ba8efb3b367a3735c1cb50a2243122ce96fe37f0adff3e6`

## Purpose

M16 turns a validated M15 document Citation into a directly inspectable
evidence surface while preserving the M2 immutable source, M3 normalized
coordinate system, and M15 server-owned locator boundary:

```text
validated Citation ID in current Task Snapshot
→ URL-owned allowlisted selection
→ document identity and contentUrl equality check
→ lazy PDF.js runtime and same-origin immutable PDF
→ one cited-page canvas
→ normalized top-left BBox overlays
→ quote / Block / page / date / source dossier
```

Calculation Citations remain a separate deterministic ledger and never receive
a fabricated PDF page, Block, URL, or BBox.

## Implemented boundary

- `?citation=<citation_id>` owns the selected Citation on the Task route;
- missing or unknown IDs fall back to the first valid PDF Citation and are
  replaced in the URL;
- only IDs present in the current validated Snapshot can be selected;
- PDF locators require the exact
  `/api/v1/documents/{document_id}/content` path, `pageNumber = pageIndex + 1`,
  at least one valid normalized rectangle, and no calculation method;
- document metadata must report available content and the same `contentUrl`;
- PDF.js is loaded with a dynamic import only after a PDF Citation passes those
  checks;
- the PDF.js ES-module Worker is served by Nginx as
  `application/javascript` rather than `application/octet-stream`;
- one page is rendered at a time; replacement render work is aborted and the
  loaded document has one destruction owner;
- page navigation is clamped, and highlights appear only on the cited page;
- zoom levels are 75%, 100%, 125%, and 150%;
- malformed locator, metadata mismatch, unavailable content, loading failure,
  and render failure states fail closed.

## Frontend tests

The committed tests cover:

- route allowlisting, fallback, and URL restoration;
- strict same-origin PDF locator validation;
- normalized BBox projection and page clamping;
- Claim Citation selection shared with the Evidence Navigator;
- PDF page 20 render, six-overlay-compatible projection, navigation, return,
  and 150% zoom;
- Calculation Citation mode without PDF.js execution;
- unavailable document content;
- document metadata/content URL mismatch;
- PDF.js open rejection;
- Viewer unmount cleanup;
- in-flight loading-task cancellation and `AbortError` normalization;
- single-owner loaded-document destruction.

The complete frontend suite passed `42 / 42` tests across eight files.

## Bundle boundary

Vite produced separate application and PDF runtime chunks:

| Asset | Minified | Gzip |
|---|---:|---:|
| Initial application JS | 440.38 KB | 130.37 KB |
| Lazy PDF.js runtime JS | 468.42 KB | 141.49 KB |
| PDF.js Worker module | 1,286.28 KB | not reported by Vite |

These values demonstrate code splitting only. They are not network, parse,
render, p95/p99, or SLA measurements.

## Compose runtime acceptance

A real NVIDIA M15 Task was opened through the rebuilt Nginx/API stack. Its
first validated document Citation resolved to the immutable FY2025 Q2 Form
10-Q and rendered PDF page `20 / 80` with six BBox overlays.

Verified interactions:

- missing Citation route was normalized to an allowlisted Citation ID;
- refresh restored the same Citation and cited page;
- 100% and 150% zoom both retained all six overlays;
- moving to PDF page 21 hid the overlays;
- `返回 Citation 页 PDF 20` restored the cited page and overlays;
- selecting `C1` changed the route and displayed only the calculation ledger;
- no external URL was used as the PDF byte source;
- browser console warnings and errors were empty on the accepted run.

The Alpine Nginx default originally served `.mjs` as
`application/octet-stream`; the browser acceptance caught the resulting
PDF.js Worker failure. The committed Nginx location now serves `.mjs` as
`application/javascript`, and the rebuilt runtime loaded the real Worker and
PDF successfully.

## Responsive acceptance

| Viewport | Root client / scroll | Internal evidence surfaces | Result |
|---|---|---|---|
| 1280px | `1265 / 1265` | 150% page `1167px` inside Viewer scroll width `1223px` | no page-level overflow |
| 390px | `375 / 375` | rail `340 / 900`; Viewer `325 / 494`; page `462px` | internal scroll only |

The Citation rail and zoomed PDF may scroll inside their own surfaces. The
document root does not scroll horizontally.

## Repository verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build

uv run ruff check .
uv run pyright
uv run pytest
uv run python scripts/validate_m7_temporal_foundation.py
uv run python scripts/validate_m10_hybrid_retrieval.py
uv run python scripts/validate_m11_reranker_selection.py
uv run python scripts/validate_m12_controlled_retrieval.py
uv run python scripts/validate_m13_temporal_asof.py
uv run python scripts/validate_m14_single_agent.py
uv run python scripts/validate_m15_answer_validation.py

docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 420
```

The complete repository check passed with 42 frontend tests and 237 Python
tests. OpenAPI JSON and generated TypeScript declarations remained byte-stable
after regeneration. All six Compose services reached their configured
healthy/running acceptance state.

## Explicit non-claims

- no OCR, table reconstruction, page-image Artifact, or VLM fallback;
- no correction/supersession side-by-side comparison;
- no accessible PDF text layer or offline cache;
- no API-restart Task durability or Worker lease/retry recovery;
- no third-company final split, concurrency benchmark, SLA, or production
  approval;
- no claim that the deterministic offline Answer Provider measures arbitrary
  generative-model quality.
