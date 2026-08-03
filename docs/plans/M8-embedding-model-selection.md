# M8 Plan: Pinned Embedding Candidate Selection

- Status: Formal run, API/UI integration, and local verification complete; Draft PR CI pending
- Date: 2026-08-03
- Branch: `feature/m8-embedding-model-selection`
- Base branch: `feature/m7-temporal-corpus-foundation`
- Related PRD sections: 17.2, 18, 30.1, 40, 43, 45, 48.3

## Objective

Run the first honest, reproducible comparison of the two PRD-approved embedding
candidates against the unchanged M7 company-held-out corpus:

```text
frozen M7 Corpus / Dataset / ChunkSets
→ pinned model and tokenizer revisions
→ one pre-registered ONNX CPU deployment profile
→ full-corpus dense embeddings for all 2,610 Children
→ company-filtered Dense Top-10
→ Apple development and NVIDIA held-out metrics
→ pre-registered gate and tie breakers
→ one foundation indexing candidate or an explicit no-selection result
```

M8 selects only a **foundation indexing candidate**. It does not claim final
production quality, enable product retrieval, publish a production index, add a
reranker, or create an unbiased final test set.

## Explicit dependency approval

The user explicitly approved continuing after being informed that this milestone
requires a large model runtime and model downloads.

M8 may therefore add:

- ONNX Runtime and Transformers to the Worker runtime;
- a separately installed model-export extra containing Sentence Transformers,
  PyTorch, ONNX, and Optimum ONNX;
- the pinned BGE-M3 and Qwen3-Embedding-0.6B snapshots outside Git.

Model weights, exported ONNX payloads, vector caches, and temporary conversion files
remain under ignored runtime storage.

## Frozen source boundary

M8 consumes without modification:

```text
Corpus:
data/corpora/temporal-repurchase-foundation-v1.json
2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4

Batch:
data/corpora/reports/temporal-repurchase-foundation-v1.batch.json
bc9f07c66edf15a3c350d02e25ee42b1c3cb5dae5e79b531455cfdea28d8007f

Dataset:
data/eval/gold/temporal-repurchase-heldout-foundation-v1.json
3a63732407b1dac30cd16cb4b6a71af2e00dbe6e3b4823570c25b2046487421d

ChunkConfig:
parent-child-filings-v2
6f6a565d1d9685f2f33b2b7bb5c8177ea0b20a542b20105ad0aed0e35bed871e
```

Split ownership remains:

```text
Apple  → 8 development cases
NVIDIA → 8 held_out cases
```

Held-out labels must not change prompts, max length, batch size, quantization,
thresholds, metric definitions, or tie breakers.

## Frozen candidates

### BGE-M3

```text
candidate_id:       bge-m3
model_id:           BAAI/bge-m3
model_revision:     5617a9f61b028005a4858fdac845db406aefb181
tokenizer_revision: 5617a9f61b028005a4858fdac845db406aefb181
dimensions:         1,024
query instruction:  none
pooling:            repository-provided sentence_embedding output
source ONNX:        official pinned model snapshot
```

### Qwen3-Embedding-0.6B

```text
candidate_id:       qwen3-embedding-0.6b
model_id:           Qwen/Qwen3-Embedding-0.6B
model_revision:     97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3
tokenizer_revision: 97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3
dimensions:         1,024
pooling:            last non-padding token
source ONNX:        exported from the pinned snapshot
```

Qwen queries use one frozen finance-retrieval instruction:

```text
Instruct: Given a financial filing research question, retrieve relevant passages that answer the question.
Query:{question}
```

Documents never receive the query instruction. BGE queries use the raw question
because its approved dense usage does not require an instruction.

## Runtime profile

The development machine has no NVIDIA GPU and approximately 16 GB RAM. M8 therefore
evaluates the deployment configuration that this repository can actually reproduce:

```text
backend:                ONNX Runtime
execution provider:     CPUExecutionProvider
quantization:           dynamic QInt8
target ISA profile:     AVX2
per-channel:            false
reduce-range:           false
MatMulConstBOnly:       true
dimensions:             1,024
normalized vectors:     true
max sequence length:    1,024
batch size:             4
length bucketing:       ascending exact tokenizer length
intra-op threads:       8
inter-op threads:       1
score precision:        8 decimals
Top-K:                  10
```

Preflight against all 2,610 canonical Children found:

```text
BGE-M3 maximum exact tokens: 727
Qwen maximum exact tokens:   958
```

The formal run must fail closed if any document or query input exceeds 1,024 tokens.
No silently truncated Eval input is allowed.

## Why a direct ONNX Adapter

The generic Sentence Transformers ONNX wrapper was tested before Gold evaluation:

- the pinned BGE repository ONNX exposes `sentence_embedding`, while the generic
  wrapper expected `last_hidden_state`;
- the Qwen ONNX export requires `position_ids`, while the generic wrapper omitted
  that input.

M8 therefore uses a small provider Adapter that:

- reads exact ONNX input/output names;
- creates Qwen `position_ids` from the attention mask;
- uses BGE `sentence_embedding`;
- applies Qwen last-token pooling;
- L2-normalizes all vectors;
- rejects unexpected dimensions, zero vectors, non-finite values, missing inputs,
  or unapproved providers.

The Adapter does not contain candidate-specific relevance rules.

## Runtime preparation

A bounded Worker command consumes only the committed M8 config filename:

```text
load and validate frozen config
→ resolve exact Hugging Face revisions
→ download only approved candidate artifacts
→ export Qwen to ONNX with pinned tools
→ dynamically quantize both candidates to QInt8
→ copy required tokenizer/config files
→ hash every runtime file
→ write an ignored canonical Runtime Manifest
```

The command must be idempotent. Existing runtime files are reused only after every
declared Hash and byte size is revalidated.

Before a Runtime Manifest may claim verification, the Worker also checks:

- every installed dependency version against the committed config;
- AVX2 availability on the executing CPU;
- the exact ONNX provider at load time;
- the quantized graph contains both `DynamicQuantizeLinear` and
  `MatMulInteger` operators;
- every runtime file Hash and byte size.

## Freeze-ready verification

Completed on 2026-08-03 without running retrieval metrics:

```text
Config fingerprint:
bf96c431ddfd15b9feb0f5ed78b63595db66c4f28cf5248ae205b688123986bc

BGE runtime fingerprint:
600c10878d4f7c4af7f01b7e93dea25d17f28658ed16f5e080c51f1fed88f336
DynamicQuantizeLinear / MatMulInteger: 96 / 144

Qwen runtime fingerprint:
cc00e3edc93849cde26ca89cab39dea0166b1ef1a18eafdb28cb79d4ad501d67
DynamicQuantizeLinear / MatMulInteger: 112 / 196
```

Exact tokenizer preflight over all 2,610 Children and all 16 query inputs:

```text
BGE:  maximum Child 727; maximum query 41; truncations 0
Qwen: maximum Child 958; maximum query 67; truncations 0
```

Both runtimes also encoded their longest observed Child and query input into finite,
1,024-dimensional unit vectors. This is a runtime smoke result only and contains no
Recall, MRR, NDCG, Hard Negative, or winner information.

Freeze-ready quality gates:

```text
Frontend lint / typecheck / 4 tests / production build: passed
Python Ruff / Pyright / 137 tests: passed
M7 corpus and Dataset validator: passed
Docker Compose config: passed
API/Worker image build: passed
Container core-runtime dependency and AVX2 verification: passed
```

## Dense retrieval protocol

For each candidate:

1. Load every canonical M7 Child in corpus order.
2. Build the exact input as `context_prefix + "\n" + content`.
3. Tokenize all inputs without truncation and fail if any exceed 1,024 tokens.
4. Sort batches by exact token length for runtime efficiency.
5. Restore vectors to canonical Child order.
6. Cache one immutable binary vector artifact per document.
7. Encode all 16 queries using the candidate's frozen query profile.
8. Apply only the case's committed company filter.
9. Rank all allowed-company Children by cosine/dot score.
10. Break rounded-score ties by stable `chunk_id`.
11. Evaluate stable Block/character Evidence and Hard Negatives at Top-10.

The retriever never reads Gold labels while embedding or ranking.

## Development and held-out protocol

Configuration, dependencies, revisions, instructions, runtime profile, metrics, gate,
and tie breakers must be committed before the formal run.

The formal command then produces both split results from that frozen configuration:

```text
Apple development → runtime and pipeline sanity
NVIDIA held_out   → one candidate-selection observation
```

Development metrics may diagnose an implementation failure. They must not trigger a
config change followed by another held-out run.

The committed report records exact candidate results and whether vector caches were
created or reused. A rerun may verify the same ranking from cache, but it is not a
second tuning attempt.

The formal `run` command additionally requires:

```text
experiment_commit == current Git HEAD
Git worktree is clean
```

This check occurs before the lexical reference, candidate ranking, or held-out
metrics are produced.

Commands:

```powershell
uv sync --all-packages --all-extras
uv run python -m alphalens_worker.model_eval prepare

$freezeCommit = git rev-parse HEAD
uv run python -m alphalens_worker.model_eval run `
  --experiment-commit $freezeCommit `
  --executed-on 2026-08-03
```

## Selection gate

A candidate passes the foundation gate only when all conditions hold:

```text
held-out Recall@10 >= 0.75
held-out zero-hit cases <= 2
held-out Hard Negative outrank rate <= 0.50
held-out Chinese Recall@10 >= 0.50
runtime identity verified
input truncation count = 0
```

If both candidates pass, compare:

```text
1. held-out Recall@10, higher is better
2. held-out NDCG@10, higher is better
3. held-out MRR, higher is better
4. held-out Recall@5, higher is better
5. held-out Hard Negative outrank rate, lower is better
```

An exact tie produces `TIED_NO_SELECTION`; candidate ID order is never used to invent
a winner. If no candidate passes, report `NO_CANDIDATE_PASSED`.

Any selected candidate receives:

```text
FOUNDATION_SELECTED_FOR_INDEXING
production_approved = false
retrieval_quality_claimable = false
```

## Lexical reference

Run the existing deterministic lexical Adapter against the same M7 Dataset after
the M8 configuration is frozen. It is a reference and failure-analysis baseline,
not a third embedding candidate and not part of the winner gate.

## Runtime and vector cache boundary

Ignored runtime paths contain:

- downloaded model snapshots;
- exported and quantized ONNX files;
- tokenizer files copied for local execution;
- Runtime Manifests;
- per-document vector arrays and metadata;
- temporary conversion files.

Git contains only:

- exact configuration and dependency versions;
- model/tokenizer revisions;
- canonical Eval reports and decision;
- tests and documentation.

## API and frontend

Add:

```text
GET /api/v1/evaluations/embedding-selection/foundation
```

The endpoint exposes:

- report, config, corpus, and Dataset identities;
- pinned candidate revisions and runtime fingerprints;
- development and held-out metrics;
- Chinese held-out and Hard Negative slices;
- pre-registered gate results;
- selected foundation candidate or explicit no-selection status;
- runtime observations;
- non-production boundaries.

The frontend adds a compact candidate-comparison card. It must not imply that:

- product Dense Retrieval is enabled;
- an Elasticsearch production index exists;
- a reranker was evaluated;
- the held-out set is an unbiased final test;
- production quality is established.

## Failure paths

Tests must cover:

- invalid or non-canonical config;
- duplicate candidates or model IDs;
- unpinned revisions;
- unsafe config filename;
- missing optional export dependencies;
- unexpected ONNX provider, input, output, dimension, or pooling contract;
- non-finite or zero vectors;
- input above max length;
- vector cache identity drift;
- candidate result crossing company filters;
- dense score tie breaking;
- split metric drift;
- gate pass/fail and exact tie behavior;
- report canonicalization and run identity;
- API missing/corrupt report;
- frontend API failure and capability disclosure.

Paid APIs and live model downloads must remain opt-in. Default tests use synthetic
runtime fixtures only.

## Non-goals

- product BM25/Dense/Hybrid query APIs;
- Elasticsearch production index publication;
- RRF or reranker evaluation;
- fine-tuning;
- GPU/CUDA support;
- remote paid embedding APIs;
- prompt or threshold tuning on NVIDIA labels;
- adversarial or final-test claims;
- answer generation or Citation Eval;
- Temporal RAG, As-Of retrieval, GraphRAG, or agents.

## Definition of done

- configuration and selection policy are committed before formal held-out access;
- both exact model and tokenizer revisions are verifiable;
- runtime preparation is bounded, idempotent, and Hash verified;
- all 2,610 Child inputs fit without truncation;
- both candidates rank the full allowed-company corpus;
- development and held-out metrics use stable Evidence labels;
- the decision is derived only from the committed gate and tie breakers;
- reports state the small-sample and no-final-test limitations;
- API and UI expose the measured result without product/production overclaim;
- local checks, Docker checks, browser checks, and Draft PR CI pass.
