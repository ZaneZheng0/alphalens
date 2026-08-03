# M11 Cross-Encoder Reranker Selection

- Status: Completed
- Executed on: 2026-08-03
- Experiment commit: `e883cd5da88e39fac9747bd5d3cee4dbed9411bb`
- Config: `configs/eval/reranker-selection-onnx-int8-v1.json`
- Canonical report: `data/eval/runs/reranker-selection-foundation-v1.json`

## Purpose

M11 evaluates two pinned Cross-Encoders on exactly the immutable M10 RRF
Top-30 candidate pool. It does not re-run BM25, Dense retrieval, RRF, or Gold
labels.

```text
frozen M10 RRF Top 30
→ full contextualized Child text
→ pinned BGE and Qwen Cross-Encoders
→ dynamic-QInt8 ONNX CPU scoring
→ deterministic reranker ordering
→ stable Evidence / Hard Negative evaluation
→ pre-registered non-regression gate
```

The formal result is a valid negative selection result: neither candidate
passed every held-out gate, so RRF remains the recommended foundation strategy.

## Frozen identities

```text
Config fingerprint:
02aee291d90c6d3a40f8e46fed33219d4af70d4fc3f4970acb28b00e32b4bbd7

Report fingerprint:
b406f4a4357bb119a99be37cacfbf80b491372fddebf62704323dd8fc6b9a2de

Run ID:
8584b318b4412d320597a28092106d4c10d47f701c259b98c2c67460fbabf0cd

M10 report fingerprint:
19dfa4863fbd27e44429f3fe7c0c39df800cb684c0ea338befb1486339df759f

M10 run ID:
17865974c0a3f0176eef3ccdc9d190630a671efde4f06a10f776dc4e743382e2
```

The M11 Config was corrected and recommitted before any formal held-out score
was produced because the local XLM-R tokenizer did not support the Mistral
Regex Patch. The final BGE contract therefore fixes
`tokenizer_fix_mistral_regex=false`; no gate or candidate choice was changed
after the measured result.

## Candidate and runtime contracts

| Candidate | Revision | Scoring contract | Runtime fingerprint |
|---|---|---|---|
| BGE Reranker v2 M3 | `953dc6f…d41e` | Pair tokenizer → one classification Logit → sigmoid | `c70d7085…81f5` |
| Qwen3 Reranker 0.6B | `e61197e…5473` | Frozen finance instruction → final-position no/yes Logits → softmax | `e6e48dcf…6eed` |

Shared runtime:

```text
ONNX Runtime:         1.28.0
Execution provider:   CPUExecutionProvider
Quantization:         dynamic QInt8
Target ISA:           AVX2
Maximum input:        1,024 tokens
Batch size:           2
Candidate pool:       RRF Top 30
Final Eval cutoff:    Top 5 / Top 10
```

Qwen's original full-vocabulary output was reduced to the final-position
`no`/`yes` Logits with output shape `[batch, 2]` before QInt8 quantization.
All 960 Query/Child/model pair encodings passed exact token preflight:

| Candidate | Pairs | Maximum tokens | Truncated |
|---|---:|---:|---:|
| BGE | 480 | 659 | 0 |
| Qwen | 480 | 988 | 0 |

## Aggregate result

### Development

| Candidate | Recall@5 | Recall@10 | MRR | NDCG@10 | HN outrank | Zero hit |
|---|---:|---:|---:|---:|---:|---:|
| BGE Reranker v2 M3 | 1.000000 | 1.000000 | 0.729167 | 0.800334 | 0.000000 | 0 |
| Qwen3 Reranker 0.6B | 1.000000 | 1.000000 | 0.770833 | 0.789786 | 0.250000 | 0 |

### Held-out

| Strategy | Recall@5 | Recall@10 | MRR | NDCG@10 | HN outrank | Zero hit |
|---|---:|---:|---:|---:|---:|---:|
| Frozen RRF baseline | 0.750000 | 0.875000 | 0.703125 | 0.695469 | 0.250000 | 1 |
| BGE Reranker v2 M3 | 0.812500 | 0.875000 | 0.645833 | 0.695292 | 0.125000 | 1 |
| Qwen3 Reranker 0.6B | 0.750000 | 0.875000 | 0.382440 | 0.492358 | 0.250000 | 1 |

Both candidates retain held-out Recall@10 `0.875` and Chinese Recall@10
`0.50`. BGE improves Recall@5 and Hard Negative outrank rate, but its held-out
NDCG@10 is below RRF by `0.000177`. Qwen's NDCG@10 is below RRF by
`0.203111`.

## Gate and decision

The pre-registered candidate gate requires:

- held-out Recall@10 not below RRF `0.875`;
- held-out NDCG@10 not below RRF `0.695469`;
- at most one held-out Zero-Hit Case;
- Hard Negative outrank rate at most `0.25`;
- Chinese Recall@10 at least `0.50`;
- verified Runtime identity;
- zero input truncations.

Measured decision:

```text
BGE gate:             FAILED
BGE failure:          HELD_OUT_NDCG_AT_10_BELOW_RRF_BASELINE
BGE NDCG delta:       -0.000177

Qwen gate:            FAILED
Qwen failure:         HELD_OUT_NDCG_AT_10_BELOW_RRF_BASELINE
Qwen NDCG delta:      -0.203111

Decision:              NO_RERANKER_PASSED
Selected candidate:    null
Fallback strategy:     rrf
Production approved:   false
Quality claimable:     false
```

The BGE result is intentionally not accepted as "effectively tied." The strict
non-regression rule was committed before the held-out observation and was not
relaxed after seeing the `-0.000177` delta.

## Runtime observation

| Candidate | Scoring time | Throughput |
|---|---:|---:|
| BGE Reranker v2 M3 | 328.0795 seconds | 1.4631 pairs/s |
| Qwen3 Reranker 0.6B | 1092.9062 seconds | 0.4392 pairs/s |

These are bounded local CPU experiment observations for 480 pairs per model.
They are not online latency, concurrency, GPU, p95/p99, or SLA measurements.

## API and UI

- `GET /api/v1/evaluations/reranker-selection/foundation`
  - validates the M11 Config and Report;
  - validates M10 Config, Report, RRF source ranks and scores;
  - recomputes every Case metric from stable labels;
  - reuses the M10 verifier to inspect the live Elasticsearch Alias;
  - returns the strict no-selection decision and capability boundaries.
- `GET /api/v1/reranker/debug/cases/{case_id}`
  - replays frozen RRF, BGE, and Qwen rankings;
  - exposes original RRF rank/score and reranker rank movement;
  - never loads either model in FastAPI.

The Research Workbench renders the RRF baseline, candidate gate rails, exact
NDCG deltas, runtime observations, failure reasons, selectable Cases, and
three-lane rank movement.

## Explicit boundary

```text
reranker_evaluated = true
reranker_selected = false
frozen_debug_replay_available = true
rrf_remains_recommended = true

live_query_api_available = false
model_loaded_in_api = false
product_retrieval_available = false
context_compiler_available = false
answer_path_enabled = false
production_approved = false
retrieval_quality_claimable = false
```

The held-out split still contains one NVIDIA company/event chain. A third
isolated company and untouched final-test split remain required before an
unbiased or production retrieval-quality claim.
