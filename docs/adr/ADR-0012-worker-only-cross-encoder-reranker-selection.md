# ADR-0012: Evaluate pinned Cross-Encoders on the frozen M10 RRF pool

- Status: Accepted
- Date: 2026-08-03
- Deciders: AlphaLens project
- Related: M11 Cross-Encoder Reranker Foundation, PRD FR-023

## Context

M10 shows that application-layer RRF improves ranking quality, but important
temporal Hard Negatives remain above required Evidence. A Cross-Encoder can compare
the Query and candidate text jointly, but it is more expensive and operationally
different from the embedding model.

Running a Cross-Encoder across the complete corpus would be too slow and would
blur retrieval and reranking. Loading large model weights in the FastAPI process
would also make audit endpoints depend on inference availability.

## Decision

M11 will:

1. rerank only each committed M10 RRF Top-30 candidate pool;
2. compare pinned `bge-reranker-v2-m3` and `Qwen3-Reranker-0.6B`;
3. use exact ONNX Runtime CPU dynamic-QInt8 profiles;
4. keep BGE classification-logit and Qwen yes/no-logit scoring explicit;
5. score full contextualized Child text while preserving Source Spans;
6. retain all 30 results and source RRF ranks in the canonical report;
7. require Recall/NDCG/Hard-Negative/Chinese non-regression gates;
8. execute model inference only in the bounded Worker experiment;
9. expose only validated frozen replay from the API;
10. keep arbitrary online retrieval, Context Compiler, and answers disabled.

## Consequences

### Positive

- Retrieval and reranking remain separately measurable.
- Rank movement can be explained from RRF rank to Cross-Encoder score.
- Both multilingual classifier and instruction-aware generative scoring profiles
  are evaluated under the same candidate pool.
- The API image remains free from model-export and large inference dependencies.
- A failed gate remains an honest result instead of being hidden by prompt tuning.

### Negative

- Two model snapshots and ONNX exports require substantial local disk and runtime.
- Qwen yes/no scoring needs a stricter prompt and token-ID contract than BGE.
- CPU reranking is appropriate for bounded evaluation but does not establish an
  online latency SLA.
- The same one-company held-out set is still used for foundation selection, so a
  later untouched final test remains necessary.

## Explicit boundaries

- `reranker_evaluated=true` does not mean `product_retrieval_available=true`.
- Candidate inference results cannot modify the M10 report.
- Held-out labels cannot tune the committed M11 Config after the freeze commit.
- The selected model, if any, is a foundation choice rather than production
  approval.

## Measured outcome

The formal M11 run selected no candidate:

- BGE missed the frozen RRF NDCG@10 baseline by `0.000177`;
- Qwen missed it by `0.203111`;
- both candidates therefore failed the pre-registered non-regression gate;
- RRF remains the recommended fallback;
- neither Cross-Encoder is loaded or enabled in the API or answer path.

This outcome confirms the intended governance property of this ADR: a nearly
tied held-out result is not promoted by changing the gate after measurement.
