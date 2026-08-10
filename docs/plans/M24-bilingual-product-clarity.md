# M24 Bilingual Product Clarity

- Status: Completed and verified
- Started: 2026-08-09
- Completed: 2026-08-09
- Parent product: AlphaLens local public-data prototype
- Acceptance record: `docs/eval/M24-bilingual-ui.md`
- Architecture decision: `docs/adr/ADR-0029-bilingual-workspace-and-progressive-research-controls.md`

## Objective

Make the product understandable before explaining the implementation:

```text
open AlphaLens
→ understand the event-research job
→ see one obvious question entry
→ optionally adjust research scope
→ run a durable research task
→ inspect retrieval, evidence, calculations, and citations
```

M24 changes presentation and interaction only. It does not alter the frozen
corpus, retrieval policy, Agent tools, answer validation, model decisions, or
accepted M21-M23 evidence.

## Product patterns retained

The redesign takes the useful information-architecture patterns, rather than
copying another product's visual skin:

- workspace navigation and clear active context from enterprise-search tools;
- one question-first entry from answer/research products;
- explicit separation between guided research, retrieval debugging, and
  evidence audit modes;
- progressive disclosure for scope, history, and engineering details;
- persistent language switching without duplicating page routes.

## Delivered workstreams

### A. Workspace shell

- fixed desktop sidebar grouped into Research and System workspaces;
- compact mobile header with horizontally scrollable workspace navigation;
- route-aware context bar, API state, prototype boundary, and footer;
- React Router nested layout so every route uses the same product frame.

### B. Question-first research page

- one concise product thesis and a visible `直接开始提问 / Start with a
  question` control;
- current corpus/evaluation counts retained as supporting proof, not the main
  action;
- three compact mode tabs: Guided Research, Retrieval Lab, Evidence Audit;
- Guided Research is the default and the hero action focuses its question
  composer;
- task history is collapsed until it is needed.

### C. Progressive research controls

- question, examples, current scope summary, and primary CTA are visible in the
  first desktop viewport;
- company, As-Of, and event window live under an explicit scope disclosure;
- event type, benchmark, date range, and document type remain under a second
  Advanced disclosure;
- all controls keep their existing typed request contract and deterministic
  behavior.

### D. Chinese and English UI

- lightweight `LocaleProvider` with `zh-CN` and `en-US`;
- selection persists in `localStorage` and updates `document.documentElement.lang`;
- navigation, route context, research modes, controls, empty states, and task
  history use bilingual copy;
- selected sample questions switch language automatically;
- manually edited questions are never overwritten by a language change.

### E. Responsive and accessibility behavior

- tabs use `tablist`, `tab`, `tabpanel`, `aria-controls`, and
  `aria-labelledby` relationships;
- inactive tabs leave the keyboard tab order;
- mobile preserves a visible quick-start action and avoids horizontal page
  overflow;
- focus styles, reduced visual density, and semantic `details/summary`
  disclosures remain keyboard accessible.

## Acceptance criteria

| Requirement | Expected result |
|---|---|
| First desktop viewport | question composer and `Start research` visible |
| First mobile viewport | product purpose and quick-start action visible |
| Quick start | focuses `#agent-query` |
| English mode | English sample question and no unintended visible Han text |
| Manual query | preserved across locale changes |
| Research modes | all three tabs selectable and correctly labelled |
| Scope | collapsed summary expands to the existing typed controls |
| Responsive layout | no document-level horizontal overflow at 1440 or 390 px |
| Browser console | zero errors during the acceptance path |
| Dependency boundary | no new production dependency |

## Preserved boundaries

```text
production_approved=false
production_sla_claimed=false
reranker_enabled=false
real_answer_model_executed=false
real_vlm_executed=false
runtime_agent_network_access=false
```

- bilingual presentation does not claim that every upstream source document is
  translated;
- corpus and evaluation counts are the frozen M21/M22 prototype counts;
- M24 does not rerun the sealed M22 Final Holdback;
- the existing Vite chunk-size advisory remains a maintenance item rather than
  a UI acceptance failure.
