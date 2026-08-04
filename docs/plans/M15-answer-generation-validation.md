# M15 Structured Answer Generation + Validation

- Status: Completed
- Started: 2026-08-04
- Completed: 2026-08-04

## Objective

Convert a validated M14 tool result, or an equivalent validated ContextPack,
into one structured `ResearchAnswer` that is returned only after server-side
validation.

```text
validated E/C Evidence
→ AnswerInputPack
→ provider-neutral AnswerProviderAdapter
→ deterministic offline candidate
→ schema validation
→ Citation allowlist and claim completeness
→ Numeric validation
→ Temporal validation
→ server-owned Citation resolution
→ atomic answer.completed
```

M15 must preserve every M7-M14 fingerprint. It must not modify the selected
embedding model, index, retrieval parameters, temporal labels, Agent Config,
market snapshot, or M14 Gold labels.

## Supported P0 path

The executable P0 path is the existing AAPL/NVDA `filing_event_return` task:

1. M14 completes four validated tools.
2. The API constructs document Evidence from `search_documents` and
   `inspect_document_artifact`.
3. The API constructs calculation Evidence `C1` from
   `calculate_event_return`.
4. The Answer Provider receives only the structured `AnswerInputPack`.
5. The provider may output section text, Claim IDs, and Evidence IDs.
6. The provider cannot output URLs, PDF pages, Block IDs, Quotes, BBoxes, or
   calculation formulas.
7. Validators fail closed before an answer enters the public Snapshot.
8. A passed answer is emitted once through `answer.completed`; no
   `answer.delta` event exists.

The core Answer pipeline also accepts text-only document Evidence so the same
contracts can later consume a direct M12/M13 ContextPack without changing the
public answer schema.

## Fixed Answer schema

Required sections:

```text
event_summary
core_conclusion
announcement_reason
event_window_performance
current_effective_version
risks_and_limitations
```

Every factual Claim contains:

- one stable Claim ID;
- one section;
- rendered text;
- one or more allowlisted `E*`, `C*`, or future `V*` Evidence IDs.

The validated answer contains server-assigned support status and separate
server-resolved Citations.

## Provider boundary

M15 defaults to `deterministic-offline-template-v1`:

- no model process;
- no model weights;
- no cloud request;
- no runtime network;
- deterministic output for CI and Compose;
- provider metadata explicitly states `model_called = false`.

Future cloud or local models must implement the same `AnswerProviderAdapter`
and require a new Config plus Eval. M15 does not claim that a cloud LLM was
called.

## Validator contract

### Schema Validator

- strict Pydantic candidate;
- exact required section set;
- unique Claim IDs;
- bounded Claim and limitation counts;
- no empty text;
- no provider-owned locator fields.

### Citation Validator

- every Claim has Evidence;
- every Evidence ID belongs to the current `AnswerInputPack`;
- duplicate Evidence IDs are rejected;
- calculation percentages require Calculation Evidence;
- unknown IDs fail closed.

### Numeric Validator

- extract percentages, currency values, and standalone numbers from Claim
  text;
- compare them only with server-owned values exposed by cited Evidence;
- event-return percentages must match deterministic `C1` values after the
  configured display rounding;
- unsupported numbers fail closed.

### Temporal Validator

- extract ISO dates from Claim text;
- require every date to be present in cited Evidence or the explicit As-Of
  contract;
- reject document Evidence published after As-Of;
- require Calculation Evidence to reference the current Filing publication;
- validate baseline, event-session, and end-date ordering.

### Citation Resolver

- assign deterministic Citation IDs;
- map `E*` Evidence to document, page, Block, Quote, and normalized BBox;
- map `C*` Evidence to the deterministic formula and calculation summary;
- never trust provider-generated source locators.

## Task and SSE states

M15 extends the process-lifetime task state machine:

```text
ASSEMBLING_CONTEXT
→ GENERATING
→ VALIDATING
→ COMPLETED
```

New events:

```text
generation.started
validation.completed
citation.resolved
answer.completed
```

`answer.completed` is the terminal successful event. Validation failure emits
`validation.completed` followed by a terminal partial result without exposing
the rejected candidate as a validated answer.

## Acceptance

- deterministic NVIDIA and Apple answers complete through Compose;
- every public Claim has one or more resolved Citations;
- document Citation metadata is server-owned and matches M14 Evidence;
- calculation Claim percentages and dates match `C1`;
- invalid Evidence ID, missing Citation, wrong percentage, and future date are
  rejected in tests;
- SSE contains no unvalidated answer delta;
- refresh/replay returns the same atomic answer and does not rerun tools or the
  Answer Provider;
- frontend renders structured sections, Claim cards, Citation chips, Validation
  ledger, calculation Evidence, and explicit offline-provider boundary;
- OpenAPI and TypeScript contracts are regenerated and byte-stable;
- M14 validator remains unchanged and passes.

## Verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build

uv run ruff check .
uv run pyright
uv run pytest
uv run python scripts/validate_m14_single_agent.py
uv run python scripts/validate_m15_answer_validation.py

docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 420
```

## Explicit non-claims

- no cloud or local LLM quality claim;
- no semantic entailment judge;
- no hidden Chain of Thought;
- no unvalidated token streaming;
- no third-company final test;
- no API-restart durability;
- no PDF.js interaction yet;
- no multimodal Evidence yet;
- no production approval.
