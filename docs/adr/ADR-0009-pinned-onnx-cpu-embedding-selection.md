# ADR-0009: Select an Embedding Foundation Candidate with Pinned ONNX CPU Runtimes

- Status: Accepted
- Date: 2026-08-03
- Owners: AlphaLens
- Related PRD sections: 17.2, 30.1, 40, 43, 45, 48.3

## Context

M7 provides a fixed 10-document, two-company corpus and a company-held-out stable
Evidence Dataset. The BGE-M3 and Qwen3-Embedding-0.6B candidates can now be measured,
but the development machine has:

- no NVIDIA GPU;
- approximately 16 GB RAM;
- an Intel CPU with AVX2;
- 2,610 canonical Child contexts.

The candidate comparison must be reproducible, must not tune against NVIDIA labels,
and must not hide runtime failures.

## Options considered

### Run both candidates with PyTorch FP32 on CPU

This follows the most common model path, but preflight showed that full-corpus
evaluation would take several hours per candidate and use materially more memory.
It also evaluates a runtime profile that AlphaLens would not choose for this local
deployment.

### Use a remote GPU or paid embedding API

This would reduce local runtime but introduces credentials, cost, provider
availability, and a different execution environment. The repository has no approved
remote model account or reproducible GPU snapshot.

### Use the generic Sentence Transformers ONNX backend

This keeps one high-level API, but preflight found two fail-closed incompatibilities:

- the pinned BGE ONNX exposes `sentence_embedding`, while the wrapper expected
  `last_hidden_state`;
- the exported Qwen ONNX requires `position_ids`, while the wrapper omitted it.

Ignoring these failures or silently switching one candidate to another backend would
make the comparison harder to explain.

### Use direct ONNX Runtime Adapters with one quantized CPU profile

Resolve exact candidate snapshots, use explicit input/output contracts, quantize
both candidates with the same dynamic QInt8 profile, and evaluate the deployable
configuration.

## Decision

Use:

```text
ONNX Runtime 1.28.0
CPUExecutionProvider
dynamic QInt8
AVX2 target profile
batch size 4
max sequence length 1,024
8 intra-op / 1 inter-op threads
```

Pin:

```text
BAAI/bge-m3
5617a9f61b028005a4858fdac845db406aefb181

Qwen/Qwen3-Embedding-0.6B
97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3
```

BGE uses the pinned repository ONNX `sentence_embedding` output.

Qwen is exported from the pinned snapshot with pinned Sentence Transformers,
Transformers, PyTorch, ONNX, and Optimum ONNX versions. The direct Adapter creates
`position_ids`, reads `last_hidden_state`, selects the last non-padding token, and
normalizes the result.

Both models are dynamically quantized with the same QInt8 settings. M8 therefore
compares **candidate plus deployment profile**, not an abstract FP32 leaderboard.

Runtime identity is considered verified only when:

- installed package versions exactly match the committed dependency set;
- the executing CPU reports AVX2 support;
- ONNX Runtime binds only `CPUExecutionProvider`;
- the quantized graph contains dynamic quantization and integer matrix
  multiplication operators;
- every runtime file matches its canonical Hash and byte size.

## Selection semantics

The M7 Dataset is large enough to create a company-held-out selection observation,
but not a final production claim.

M8 may produce:

```text
FOUNDATION_SELECTED_FOR_INDEXING
NO_CANDIDATE_PASSED
TIED_NO_SELECTION
```

It may not produce:

```text
PRODUCTION_APPROVED
FINAL_TEST_PASSED
RETRIEVAL_QUALITY_CLAIMABLE
```

The gate and tie breakers are committed before the formal run. NVIDIA labels do not
change runtime, prompt, threshold, or selection policy.

## Consequences

### Positive

- exact model and tokenizer revisions are auditable;
- runtime files and vector caches are content-verified;
- dependency, CPU ISA, provider, and quantized graph claims fail closed;
- both candidates use one execution provider and quantization profile;
- direct input/output handling makes wrapper incompatibilities explicit;
- no GPU, paid API, or secret is required;
- runtime observations are relevant to the actual local deployment target;
- technical review discussion can separate model quality, runtime choice, and evaluation
  leakage.

### Negative

- QInt8 metrics are not identical to FP32 model-card metrics;
- Qwen requires a local ONNX export step;
- full-corpus CPU embedding still takes substantial time;
- the two-company Dataset cannot provide an unbiased final test;
- candidate-specific pooling remains necessary because the model architectures
  expose different approved embedding outputs.

## Operational impact

- Transformers, NumPy, and ONNX Runtime become normal Worker dependencies.
- Sentence Transformers, PyTorch, ONNX, and Optimum ONNX remain an explicit
  model-export extra.
- Model snapshots, ONNX files, and vectors remain ignored runtime data.
- Default tests never download or execute live models.
- Docker and CI do not install model weights.

## Revisit when

- a GPU runtime is approved and benchmarked;
- a third isolated company/event chain supplies an adversarial or final test;
- production indexing is ready to consume the selected candidate;
- quantization quality needs an FP32/INT8 ablation;
- a newer model revision is proposed through a new versioned experiment.
