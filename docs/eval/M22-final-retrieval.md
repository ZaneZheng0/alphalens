# M22 Final Retrieval Acceptance

- Status: Accepted local quality gate
- Executed on: 2026-08-08
- Frozen artifact date recorded by runner: 2026-08-05
- Execution Git commit:
  `d5f423e5d3a75a1eaeefc4cf30983a01329dab6a`
- Retrieval Config fingerprint:
  `bb5989d00f7fef24ce3ee976b4825b90f6efe550eba748eaf9a40f05bbd52e92`
- Dataset fingerprint:
  `61c392d7b16d585ae9c162967cc20abcccc127bde312f1747c682933d5133a16`
- Acceptance Report / Run:
  `data/eval/runs/m22/final-retrieval-acceptance-d5f423e5d3a7-bb5989d00f7f.json`
  / `97b7d4798d027cb4f22404205ae243f843343cbd3541ff71698974198683f61c`
- Final Report / Run:
  `data/eval/runs/final-retrieval-v1.json`
  / `80c3e59fd2c727c2643d193bf6590196aa1ecf7fb8da83a42d661746a1a234ea`

## Accepted protocol

The accepted runner executes real Elasticsearch BM25 and selected-Qwen Dense
retrieval over the immutable 58,269-Child final index. Query planning uses only
the Case question plus corpus metadata:

- exact filing-document hard filters for non-temporal Cases;
- two independently filtered endpoint queries for temporal Cases;
- fixed `zh-en-finance-v1` repurchase, correction, or visual expansion;
- balanced RRF between temporal endpoints inside each lane;
- metadata-profiled final BM25/Dense fusion:
  - single-document lexical-primary `4:1`;
  - temporal lexical-primary `1.5:1`;
  - correction balanced `1:1`;
- no Gold quote, answer value, Block ID, or Child ID enters query construction;
- no reranker, Answer LLM, or real VLM is executed.

The first heading-label and global-weight Acceptance runs were rejected as
diagnostics before final execution. Their artifacts remain under `.tmp` and are
not quality evidence. ADR-0025 and ADR-0026 record the repairs and policy
selection.

## Frozen quality thresholds

| Gate | Minimum / maximum |
|---|---:|
| Smoke RRF Recall@10 | `>= 1.00` |
| Acceptance overall RRF Recall@10 | `>= 0.90` |
| Held-out RRF Recall@10 | `>= 0.95` |
| Adversarial RRF Recall@10 | `>= 0.50` |
| Chinese RRF Recall@10 | `>= 0.90` |
| Temporal RRF Recall@10 | `>= 0.80` |
| Correction RRF Recall@10 | `>= 0.50` |
| Final-test RRF Recall@10 | `>= 0.90` |
| RRF Zero-Hit Cases | `0` |
| Hard-Negative outrank rate | `0` |
| RRF versus best lane | not lower overall or on held-out |

Every stored report contains the recomputed observations, pass state, and
failure codes. The final holdback command required the committed thresholds and
a clean worktree.

## Acceptance result

The accepted non-final run covered 144 Evidence-bearing development, held-out,
and adversarial Cases. It had no overlap with the sealed final IDs.

| Slice | RRF Recall@10 | Gate |
|---|---:|---:|
| Overall | `0.951389` | `>= 0.90` |
| Held-out | `0.982759` | `>= 0.95` |
| Adversarial | `0.538462` | `>= 0.50` |
| Chinese | `0.970588` | `>= 0.90` |
| Temporal | `0.833333` | `>= 0.80` |
| Correction | `0.538462` | `>= 0.50` |

The gate recorded zero RRF Zero-Hit Cases, zero Hard-Negative outranks, RRF not
below the best lane overall or on held-out, no query leakage, and no hard-filter
scope mismatch.

## One-time final result

The final command executed exactly once after the threshold Config was
committed. It evaluated all 159 Evidence-bearing Cases, including all 15
eligible final-test Cases from the sealed 20-Case holdback.

| Strategy / split | Recall@5 | Recall@10 | MRR | NDCG@10 | Zero Hit |
|---|---:|---:|---:|---:|---:|
| BM25 / all | `0.864780` | `0.937107` | `0.612015` | `0.691089` | `5` |
| Dense / all | `0.477987` | `0.635220` | `0.364686` | `0.413506` | `24` |
| RRF / all | `0.839623` | `0.952830` | `0.611074` | `0.690432` | `0` |
| RRF / held-out | `0.965517` | `0.982759` | `0.682184` | `0.753888` | `0` |
| RRF / final-test | `0.933333` | `0.966667` | `0.755556` | `0.779436` | `0` |
| RRF / adversarial | `0.461538` | `0.538462` | `0.389231` | `0.409041` | `0` |

Final quality observations:

- overall RRF Recall@10 `0.952830`;
- final-test RRF Recall@10 `0.966667`;
- Chinese RRF Recall@10 `0.960526`;
- temporal RRF Recall@10 `0.837500`;
- correction/adversarial RRF Recall@10 `0.538462`;
- zero RRF Zero-Hit Cases;
- 18 Hard-Negative Cases with outrank rate `0.0`;
- no query leakage or document-filter mismatch;
- `thresholds_frozen_before_final=true` and
  `final_holdback_executed=true`.

One final-test temporal Case,
`final_temporal_version_final_test_001`, retrieved one of its two required
endpoints within Top 10 and therefore scored Recall@10 `0.5`. It is retained as
a real Bad Case; the accepted aggregate is not presented as perfect per-Case
quality.

## Reproducible validation

The Final command itself must not be rerun. The stored reports are validated
read-only with:

~~~powershell
uv run ruff check scripts/validate_m22_final_retrieval.py
uv run pyright scripts/validate_m22_final_retrieval.py
uv run python scripts/validate_m22_final_retrieval.py
~~~

The validator recomputes every lane metric, every metadata-profiled RRF ranking,
both quality gates, report identities, final-holdback coverage, query leakage,
and exact Evidence-document filters. It returned
`M22_FINAL_RETRIEVAL_VALID`.

## Explicit non-claims

- Local CPU and Elasticsearch timings are engineering observations, not a
  production SLA.
- The deterministic bilingual expansion is not general machine translation.
- Correction quality remains the weakest accepted slice and is not hidden.
- No rejected reranker is enabled.
- No Answer LLM or real VLM quality is claimed.
- `production_approved=false`; the output is not investment advice.
