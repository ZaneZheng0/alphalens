# M15 Structured Answer Generation + Validation

- Status: Completed deterministic foundation acceptance
- Executed on: 2026-08-04
- Answer Config: `configs/answer/structured-answer-validation-v1.json`
- Agent Config: `configs/agent/single-agent-tools-v1.json`
- Market snapshot:
  `data/market/filing-event-market-snapshot-v1.json`
- Dataset:
  `data/eval/gold/structured-answer-validation-foundation-v1.json`
- Report:
  `data/eval/runs/structured-answer-validation-foundation-v1.json`

## Purpose

M15 converts validated document and calculation Evidence into one structured
`ResearchAnswer` that is published only after server-side validation:

```text
validated E/C Evidence
→ AnswerInputPack
→ provider-neutral AnswerProviderAdapter
→ deterministic offline candidate
→ schema / Citation / Numeric / Temporal validation
→ server-owned Citation resolution
→ one atomic answer.completed event
```

The default provider is `deterministic-offline-template-v1`. It executes no
cloud request, model process, model weights, or runtime network call. M15
therefore validates the answer contract and fail-closed boundary; it does not
measure generative-model quality.

## Frozen identities

| Artifact | Identity |
|---|---|
| M14 Agent Config | `9a8c373ae47e946612004ccfbd88247a7875a5adf856c2f7f79b8085c00941ce` |
| M14 Market Snapshot | `b832a073887247db7eba341c51e3371854e8901b5c7524d3d6ceb13966a92187` |
| M15 Answer Config | `dd7dfee670b659b296f4249d66831638ef037d78ee0bd63e132604ca4a6e7324` |
| M15 Dataset | `72067fd920003298482dcf56f64083184c5740cc46005a0e4698fb9869776187` |
| M15 Report | `896e45a96108ab6b5ba8efb3b367a3735c1cb50a2243122ce96fe37f0adff3e6` |
| M15 Run ID | `6dc235830b80ab9f13ff69ca09560fdb14d1279711c6fe5f4b82293b3160219f` |

The Validator fails when any frozen identity changes. The `--write` option is
reserved for deliberate regeneration before a new identity is reviewed and
committed.

## Answer contract

The provider can return only:

- six required section strings;
- stable Claim IDs;
- allowlisted Evidence IDs.

It cannot return:

- source URLs;
- PDF page numbers;
- Block IDs;
- Quotes;
- normalized BBoxes;
- calculation formulas.

Those fields are resolved from trusted server-owned Evidence after validation.
Every factual Claim must have one or more resolved Citations.

## Acceptance Dataset

The ten deterministic Cases contain:

- five Apple development Cases;
- five NVIDIA company-held-out Cases;
- two valid answers;
- unknown-Evidence rejection;
- missing-Citation schema rejection;
- wrong-percentage rejection;
- unsupported-number rejection;
- wrong-currency rejection;
- future-date rejection;
- provider locator-injection rejection.

The mutations are intentionally narrow and deterministic. They verify contract
behavior rather than semantic entailment or broad model quality.

## Deterministic result

| Metric | Result |
|---|---:|
| Passed Cases | `10 / 10` |
| Outcome accuracy | `1.000000` |
| Valid-case acceptance | `1.000000` |
| Invalid-case rejection | `1.000000` |
| Citation resolution | `1.000000` |
| Numeric failure detection | `1.000000` |
| Temporal failure detection | `1.000000` |
| Locator-injection rejection | `1.000000` |
| Unvalidated answer-delta rate | `0.000000` |

These results mean the deterministic implementation matches the committed
two-company acceptance contract. They do not establish semantic faithfulness
of an arbitrary LLM.

## Compose runtime acceptance

The rebuilt Compose stack completed one NVIDIA and one Apple task through the
real API, selected-Qwen retrieval Runtime, Elasticsearch, the four Typed Tools,
the Answer pipeline, Snapshot, and SSE replay:

| Company | Claims | Citations | Validation checks | Excess return | Final event |
|---|---:|---:|---:|---:|---|
| NVIDIA | 6 | 6 | 60/60 | `-5.93%` | `answer.completed` |
| Apple | 6 | 6 | 60/60 | `-1.93%` | `answer.completed` |

Both Snapshots contained 23 ordered events. Re-reading the Snapshot and replaying
SSE returned identical answers, Citations, and event sequences. No tool or
provider was re-executed, and no `answer.delta` event existed.

## Frontend acceptance

The M15 Flight Recorder renders:

- the eight-state Agent rail through `GENERATING` and `VALIDATING`;
- four Typed Tool cards;
- 23-event replay tape;
- six answer sections;
- six Claim cards;
- document and calculation Citation disclosures;
- the offline-provider Runtime ledger;
- the 60-row Validation ledger;
- explicit `answer delta: false` and restart-durability boundaries.

At an explicit 1280px viewport, the document width was 1265px with no page-level
horizontal overflow. At an explicit 390px viewport, the document width was
375px; the answer, Claim, Event Tape, and Validation surfaces remained within
the page. Browser console warnings and errors were empty.

## Safety and capability boundary

```text
structured answer contract: enabled
server-owned source resolution: enabled
Citation/Numeric/Temporal validation: enabled
atomic validated answer event: enabled
Snapshot and replayable SSE: enabled

cloud or local generative model: disabled
semantic entailment judge: disabled
unvalidated token streaming: disabled
provider-owned locator metadata: disabled
API-restart durability: disabled
PDF.js citation interaction: disabled
multimodal Evidence: disabled
production approval: false
```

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

The verified full suite contained 24 frontend tests and 237 Python tests. The
known Starlette TestClient deprecation warning remains non-blocking.

