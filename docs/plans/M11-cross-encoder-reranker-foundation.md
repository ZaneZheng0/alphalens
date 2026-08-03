# M11 Plan: Cross-Encoder Reranker Foundation

- Status: Completed
- Date: 2026-08-03
- Branch: `feature/m11-reranker-foundation`
- Base branch: `feature/m10-hybrid-retrieval-foundation`
- Draft PR: `https://github.com/ZaneZheng0/alphalens/pull/11`
- GitHub Actions: run `30850376422` passed all four jobs
- Related PRD sections: FR-023, 30.2, 30.5, 39.6, 46.2, 47

## Objective

Evaluate an external Cross-Encoder on the exact immutable M10 RRF candidate pool:

```text
frozen M10 QueryBundle and RRF Top 30
→ resolve full contextualized Child text
→ pinned BGE / Qwen reranker runtimes
→ score every Query × Candidate pair
→ deterministic reranker ordering
→ stable Evidence / Hard Negative metrics
→ pre-registered non-regression gate
→ validated read-only reranker Debug replay
```

M11 must not re-run or mutate BM25, Dense, RRF, Dataset labels, candidate counts,
or M10 metrics. It evaluates only the added ordering stage.

## Frozen upstream inputs

M11 fails closed unless all of these remain unchanged:

- M7 temporal Corpus and 16-Case company-held-out Dataset;
- M8 selected Qwen embedding identity;
- M9 physical index and Alias identity;
- M10 Config fingerprint, Report fingerprint, Run ID, all QueryBundles, and all
  RRF Top-30 candidate lists;
- exact Child text and Source Span identities from the current M7 ChunkSets.

The NVIDIA held-out labels cannot change candidate selection, prompts, maximum
length, batch size, quantization, score functions, tie breakers, or gate
thresholds after this plan and Config are committed.

## Candidate profiles

### BGE

```text
candidate: bge-reranker-v2-m3
model: BAAI/bge-reranker-v2-m3
revision: 953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e
architecture: XLM-R sequence classification
score: sigmoid(single classification logit)
```

### Qwen

```text
candidate: qwen3-reranker-0.6b
model: Qwen/Qwen3-Reranker-0.6B
revision: e61197ed45024b0ed8a2d74b80b4d909f1255473
architecture: causal LM yes/no scoring
score: softmax(yes logit, no logit)
instruction: frozen finance-evidence relevance instruction
```

No candidate is fine-tuned.

## Runtime profile

```text
backend: ONNX Runtime 1.28.0
provider: CPUExecutionProvider
quantization: dynamic QInt8
target ISA: AVX2
maximum input: 1,024 tokens
batch: 2
intra-op threads: 8
inter-op threads: 1
length bucketing: ascending exact token count
```

The Runtime Manifest must bind:

- Config and candidate fingerprints;
- model and tokenizer revisions;
- tokenizer/config file Hashes;
- ONNX graph and external-data file Hashes;
- dependency versions;
- graph quantization node evidence;
- scoring architecture and yes/no token IDs where applicable.

Any missing file, revision mismatch, dependency drift, wrong provider, unquantized
graph, or unsupported input/output contract fails closed.

## Candidate pool and ranking

- Input pool: exactly the M10 RRF Top 30 for each Case;
- text: full `context_prefix + content`, not the 320-character Debug excerpt;
- every one of 480 Query/Child pairs is scored by each candidate;
- no Gold-label filtering or per-Case prompt variation;
- output: all 30 candidates retained in the canonical report;
- Eval cutoff: Top 5 and Top 10;
- tie break:

```text
reranker score descending
→ original RRF rank ascending
→ Child ID ascending
```

Each output records:

- reranker rank and score;
- source RRF rank and score;
- Child, Parent, document, page, Section Path, and Source Spans.

## Pre-registered gate

A candidate passes only when the held-out result:

- does not regress from M10 RRF Recall@10 `0.875`;
- does not regress from M10 RRF NDCG@10 `0.695469`;
- has at most one Zero-Hit Case;
- has Hard Negative outrank rate at most `0.25`;
- has Chinese Recall@10 at least `0.50`;
- has a verified exact Runtime identity;
- has zero input truncations.

Passing candidates are ordered by:

1. held-out NDCG@10;
2. held-out MRR;
3. held-out Recall@5;
4. held-out Hard Negative outrank rate ascending;
5. total scoring seconds ascending.

An exact tie produces no selection. Failure is a valid measured result and does
not authorize post-hoc held-out tuning.

## Worker workflow

Add a bounded `alphalens_worker.reranker_eval` CLI:

```text
prepare
→ download exact snapshots
→ export exact ONNX graphs
→ dynamic-QInt8 quantize
→ verify graph and tokenizer identities
→ write ignored immutable Runtime Manifests

run
→ require clean frozen experiment commit
→ validate M7/M10 artifacts
→ preflight all 960 candidate-model pair encodings
→ score development and held-out Cases
→ evaluate stable labels
→ apply gate and selection policy
→ write one canonical immutable report
```

Default tests use synthetic logits and fake runtimes. Paid APIs and network model
calls never run in tests.

## API and frontend

After a valid formal report exists, add:

- `GET /api/v1/evaluations/reranker-selection/foundation`;
- `GET /api/v1/reranker/debug/cases/{case_id}`.

The API validates the M10 report, M11 report, per-Case metrics, source RRF ranks,
runtime identities, and selection decision. It does not load either model.

The frontend adds a Reranker Docket showing:

- RRF baseline versus BGE/Qwen held-out metrics;
- gate rails and failure reasons;
- runtime identity and throughput observation;
- selectable Case with RRF and reranked ordering;
- rank movement and Hard Negative markers;
- explicit no-live-query, no-answer, and no-production boundaries.

## Failure paths

Tests must cover:

- Config or M10 identity drift;
- incomplete, duplicate, or reordered RRF candidate pools;
- wrong model/tokenizer revision;
- wrong ONNX provider, graph, or quantization identity;
- wrong BGE output shape;
- wrong Qwen yes/no token IDs or logits;
- non-finite scores;
- truncation;
- tie-breaking drift;
- Case metrics, source RRF ranks, gate, decision, or Run ID drift;
- missing report and unknown Debug Case;
- frontend loading, error, empty, failed-gate, and selected states.

## Definition of done

- the Config and gate are committed before formal held-out scoring;
- both exact candidate runtimes are reproducible and verified;
- all 960 frozen Query/Child/candidate pair encodings pass preflight;
- one canonical report contains complete rankings and provenance;
- every metric, gate, decision, and Run ID can be recomputed;
- API and frontend expose the result without loading models or claiming live use;
- frontend, Python, contract, Compose, live API, and browser checks pass;
- README, STATUS, ADR, Config docs, and Eval docs are updated.

## Outcome

The formal report records `NO_RERANKER_PASSED`.

- BGE held-out NDCG@10: `0.695292`, delta from RRF `-0.000177`;
- Qwen held-out NDCG@10: `0.492358`, delta from RRF `-0.203111`;
- both candidates retain Recall@10 `0.875` and Chinese Recall@10 `0.50`;
- both fail the committed NDCG non-regression gate;
- `selected_candidate_id = null`;
- `fallback_strategy = rrf`.

The gate was not changed after formal scores were observed. The API and frontend
therefore expose both failed candidates as an audit result rather than enabling
either model in the product path.
