# M8 Pinned Embedding Candidate Selection

- Executed on: 2026-08-03
- Freeze commit:
  `391236f3a6de19a1f118e7258745bd0471723a85`
- Config fingerprint:
  `bf96c431ddfd15b9feb0f5ed78b63595db66c4f28cf5248ae205b688123986bc`
- Report fingerprint:
  `42a1b87ea10be603511215d5babfc18a61effcdb2239a37ffb011af70e724fe6`
- Run ID:
  `3b817b3ed195c135b1ed54ee6f48499518dcafe5e14abdc148b4bcb35a853f23`

## Scope

M8 compares the two PRD-approved embedding candidates against the unchanged M7
temporal corpus and stable-Evidence Dataset:

```text
10 filings / 2 companies / 2,610 canonical Children
Apple  → 8 development cases
NVIDIA → 8 held_out cases
```

The experiment configuration, model and tokenizer revisions, Qwen query
instruction, ONNX CPU profile, metrics, gate, and tie breakers were committed
before the formal run. The Worker verified that the supplied experiment commit
matched a clean Git `HEAD` before producing any formal metric.

## Runtime identities

| Candidate | Revision | Runtime fingerprint | QInt8 graph nodes |
|---|---|---|---|
| BGE-M3 | `5617a9f61b028005a4858fdac845db406aefb181` | `600c10878d4f7c4af7f01b7e93dea25d17f28658ed16f5e080c51f1fed88f336` | 96 DynamicQuantizeLinear / 144 MatMulInteger |
| Qwen3-Embedding-0.6B | `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` | `cc00e3edc93849cde26ca89cab39dea0166b1ef1a18eafdb28cb79d4ad501d67` | 112 DynamicQuantizeLinear / 196 MatMulInteger |

Both candidates used:

```text
ONNX Runtime 1.28.0
CPUExecutionProvider
dynamic QInt8
AVX2
1,024 dimensions
batch size 4
zero truncation
```

## Lexical reference

The deterministic lexical Adapter is a same-corpus reference, not a third
candidate and not part of the winner gate.

| Metric | Value |
|---|---:|
| Recall@5 | 0.625 |
| Recall@10 | 0.718750 |
| MRR | 0.396875 |
| NDCG@10 | 0.459543 |
| Hard Negative outrank rate | 0.000000 |
| Zero-hit cases | 4 / 16 |

Lexical run ID:
`5936cfcf2badb5e9561a75f38b014b9027dc90a31306dc9cd81602602e96129b`.

## Candidate results

### Development

| Candidate | Recall@5 | Recall@10 | MRR | NDCG@10 | HN outrank | Zero hit |
|---|---:|---:|---:|---:|---:|---:|
| BGE-M3 | 0.750000 | 0.937500 | 0.590774 | 0.671377 | 0.000000 | 0 |
| Qwen3-Embedding-0.6B | 0.687500 | 0.750000 | 0.427083 | 0.476574 | 0.125000 | 2 |

### Held out

| Candidate | Recall@5 | Recall@10 | MRR | NDCG@10 | HN outrank | Zero hit | Chinese Recall@10 |
|---|---:|---:|---:|---:|---:|---:|---:|
| BGE-M3 | 0.500000 | 0.625000 | 0.179167 | 0.281817 | 0.000000 | 3 | 1.000000 |
| Qwen3-Embedding-0.6B | 0.875000 | 0.875000 | 0.625000 | 0.677109 | 0.125000 | 1 | 0.500000 |

## Pre-registered gate

```text
held-out Recall@10 >= 0.75
held-out zero-hit cases <= 2
held-out Hard Negative outrank rate <= 0.50
held-out Chinese Recall@10 >= 0.50
runtime identity verified
input truncation count = 0
```

### BGE-M3

`FAILED`

- held-out Recall@10 was `0.625`, below `0.75`;
- held-out zero-hit count was `3`, above `2`;
- the Chinese and Hard Negative gates passed;
- runtime identity and zero-truncation checks passed.

### Qwen3-Embedding-0.6B

`PASSED`

- held-out Recall@10 was `0.875`;
- held-out zero-hit count was `1`;
- held-out Hard Negative outrank rate was `0.125`;
- Chinese Recall@10 was exactly the `0.50` minimum;
- runtime identity and zero-truncation checks passed.

## Decision

```text
FOUNDATION_SELECTED_FOR_INDEXING
selected_candidate_id = qwen3-embedding-0.6b
production_approved = false
retrieval_quality_claimable = false
```

Qwen is the only candidate that passed every pre-registered gate. This decision
selects the embedding foundation for the next indexing experiment; it does not
approve a product retriever or production model.

## Runtime observation

| Candidate | Child max tokens | Query max tokens | Embedding seconds | Contexts/s |
|---|---:|---:|---:|---:|
| BGE-M3 | 727 | 41 | 1,604.092655 | 1.627088 |
| Qwen3-Embedding-0.6B | 958 | 67 | 3,076.980904 | 0.848234 |

These are one local CPU run's cache-build observations. They are not online
latency, concurrency, GPU, or service-SLA measurements.

## Failure analysis

- BGE missed all required Top-10 Evidence for three held-out cases, including
  two multi-filing authorization-progression questions.
- Qwen had one held-out zero-hit case:
  `nvda_q3_to_annual_authorization_progression`.
- Qwen's held-out Hard Negative outrank occurred on
  `nvda_2025_q1_repurchase_state`; the positive still appeared at rank 2.
- Qwen underperformed BGE on the Apple development aggregate but generalized
  better to the one NVIDIA held-out company. With only two companies, this
  variance is a reason for stronger future evaluation, not a reason to retune
  against NVIDIA labels.

## Read-only audit projection

The committed result is exposed at:

```text
GET /api/v1/evaluations/embedding-selection/foundation
```

The service does not return the report blindly. On every request it:

1. loads canonical Config, M8 Report, Lexical Reference, Dataset, and Corpus;
2. verifies Config/Report fingerprints, exact revisions, Runtime identities,
   capability flags, and report decision;
3. recomputes the pre-registered gate for both candidates;
4. validates Dataset/Corpus company and event-chain split isolation;
5. recomputes every lexical, development, and held-out Case against stable
   Evidence labels;
6. rejects ranked results that cross their committed company filter;
7. returns dedicated 500 error codes for artifact, source, metric, runtime, or
   gate drift.

The frontend renders a compact Selection Docket with:

- side-by-side BGE and Qwen held-out Recall@10, MRR, NDCG@10, Recall@5,
  Zero-Hit, Hard Negative, and Chinese Recall;
- the 75% Recall@10 gate marker and each candidate's failure reasons;
- pinned Revision and one local CPU cache-build throughput observation;
- the lexical reference as a non-gating comparison;
- `Selected for indexing foundation` for Qwen;
- explicit `production approved: false`, `final test unavailable`,
  `product retrieval unavailable`, and `reranker not evaluated` disclosures.

The M5 Fixture Index and M7 Temporal Corpus cards remain immutable historical
snapshots. Their pre-M8 `PENDING_HARD_NEGATIVE_EVAL` and
`MODEL_SELECTION_NOT_RUN` values are labeled as such instead of being rewritten.

## Integration verification

Verified locally on 2026-08-03:

```text
Frontend:  lint / typecheck / 5 tests / production build passed
Python:    Ruff / Pyright / 144 tests passed
Contract:  OpenAPI and TypeScript regeneration byte-stable
M7 guard:  temporal foundation validator passed unchanged
Docker:    Web/API/Worker build and six-service healthy startup passed
API:       direct and Nginx-proxied M8 projection returned the frozen decision
Browser:   1280px and 390px no-overflow checks passed; console clean
CI:        run 30832830488 passed all four jobs
```

The browser showed candidates side by side at 1280px and stacked at 390px. It
also verified the selected-foundation label, all four non-production disclosures,
and the existing AAPL/NVDA timeline switch.

## Boundaries

- The held-out set contains one company and eight cases.
- No third isolated company or adversarial split exists.
- The held-out observation must not be reused for prompt, threshold, or model
  tuning.
- Dynamic-QInt8 CPU results are not interchangeable with FP32/GPU model-card
  results.
- No Elasticsearch product index, Hybrid Retrieval, RRF, reranker, answer
  generation, or Citation quality evaluation is included.
- A future production claim requires a new isolated test boundary and product
  retrieval evaluation.
