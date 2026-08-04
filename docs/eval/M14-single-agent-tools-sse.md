# M14 Single Agent + Typed Tools + Replayable SSE

- Status: Completed deterministic foundation acceptance
- Executed on: 2026-08-04
- Agent Config: `configs/agent/single-agent-tools-v1.json`
- Market snapshot:
  `data/market/filing-event-market-snapshot-v1.json`
- Dataset: `data/eval/gold/single-agent-tools-foundation-v1.json`
- Report: `data/eval/runs/single-agent-tools-foundation-v1.json`

## Purpose

M14 adds one bounded Agent runtime above the frozen M12/M13 retrieval path:

```text
agentic_mixed query
→ deterministic plan
→ search_documents
→ inspect_document_artifact
→ query_market_data
→ calculate_event_return
→ structured tool result
→ immutable Task Snapshot and replayable SSE
```

It intentionally stops before answer generation. The returned object is a
server-validated evidence and calculation result, not a generated
`ResearchAnswer`.

## Frozen identities

| Artifact | Identity |
|---|---|
| M12 Controlled Retrieval Config | `3eae80327f9674bb15232eb8d4966c886924aeaef7e9ce3b7b5d99ca187ed7c4` |
| M13 Temporal Config | `270a792b8865c6206e7aec820c69415a0736f5d24c71eb111d5646f437098b9a` |
| M7 Corpus | `2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4` |
| M14 Agent Config | `9a8c373ae47e946612004ccfbd88247a7875a5adf856c2f7f79b8085c00941ce` |
| M14 Market Snapshot | `b832a073887247db7eba341c51e3371854e8901b5c7524d3d6ceb13966a92187` |
| M14 Dataset | `f6f582defca6013dbad5d9098cbb897c9a75b0c5ed5a5433efb11baafe4d0a9e` |
| M14 Report | `ef06cb83d3ab7c3db05ee204c0773bb04a8338c590702a63f84d67052e6b8f0e` |
| M14 Run ID | `c39f363547f15abaed873db97684f0aa12bd2a4f3e856a4644405f0276b3ef82` |

## Acceptance Dataset

The 12 deterministic Cases contain:

- 6 Apple development Cases;
- 6 NVIDIA company-held-out Cases;
- 5 complete four-tool execution Cases;
- Chinese and English queries;
- one-, two-, and three-session windows;
- explicit query dates and explicit filter-bound dates;
- direct retrieval for a simple filing question;
- missing-date and missing-company clarification;
- unsupported benchmark and over-limit window clarification;
- investment-advice refusal;
- multimodal route deferral.

Expected tool argument previews are manually frozen in the Dataset. The
validator recomputes plans and compares exact tool selection, dependency order,
arguments, company, date, route, and window.

## Deterministic result

| Metric | Result |
|---|---:|
| Passed Cases | `12 / 12` |
| Route accuracy | `1.000000` |
| Tool selection exact match | `1.000000` |
| Tool argument exact match | `1.000000` |
| Task success rate | `1.000000` |
| Average planned tool calls | `1.666667` |
| Over-limit rate | `0.000000` |
| Invalid-call rate | `0.000000` |
| Cancellation recovery rate | `1.000000` |

These values mean the deterministic implementation matches the committed
two-company acceptance contract. They do not establish generalized LLM Agent
quality.

## Cancellation and replay probe

The validator uses a deterministic blocking search Adapter:

1. create one asynchronous NVIDIA task;
2. wait until `search_documents` starts;
3. request cancellation;
4. release the search Adapter;
5. preserve the completed search call;
6. stop before artifact, market, and calculation tools;
7. read the terminal Snapshot;
8. replay all events twice;
9. verify one search invocation, ordered sequences, identical replay, and no
   duplicate tool execution.

The probe validates process-lifetime recovery only. It does not claim API
restart durability.

## Runtime demonstrations

The rebuilt Compose stack completed both frozen event windows:

| Company | Filing publication | Company return | SPY return | Excess return | Window end |
|---|---|---:|---:|---:|---|
| NVIDIA | 2024-08-28 | `-4.97%` | `0.96%` | `-5.93%` | 2024-08-30 |
| Apple | 2025-05-02 | `-3.33%` | `-1.40%` | `-1.93%` | 2025-05-06 |

The calculation uses the latest aligned close on or before publication as the
baseline and begins the event window on the first aligned session strictly
after publication because intraday publication time is unavailable.

## Safety and capability boundary

```text
single explicit Agent state machine: enabled
four server-owned typed tools: enabled
deterministic market calculation: enabled
Task Snapshot and replayable SSE: enabled
cooperative cancellation: enabled

arbitrary SQL / Python / shell / browser: disabled
runtime market-data network request: disabled
answer model: disabled
multimodal model: disabled
API-restart durability: disabled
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
uv run python scripts/validate_m13_temporal_asof.py
uv run python scripts/validate_m14_single_agent.py

docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 420
```

The `--write` mode is only for deliberate artifact regeneration before
freezing a new Dataset, Report, and Run identity.
