# ADR-0029: Bilingual workspace and progressive research controls

- Status: Accepted
- Date: 2026-08-09
- Decision owners: AlphaLens project
- Related plan: `docs/plans/M24-bilingual-product-clarity.md`

## Context

The completed prototype exposed its implementation surfaces as long stacked
sections. A first-time user could see Agent, Retrieval, Eval, and audit details
without knowing the primary job or where to begin. The frontend also had no
shared language state, so adding English independently to each page would
create inconsistent copy and navigation.

M24 needs a product-level shell and bilingual presentation without introducing
a Node BFF, Next.js, a translation service, or a large new production
dependency. It must preserve the existing React/Vite and typed FastAPI
contracts.

## Options considered

### A. Keep page-local headers and duplicate strings

Lowest initial code change, but navigation, language state, and terminology
would drift between routes. It would not solve the question-first hierarchy.

### B. Add a full localization framework immediately

Provides catalog tooling and pluralization, but adds a dependency and migration
surface disproportionate to the current two-language local prototype.

### C. Add one workspace layout and a lightweight locale context

Use React Router nesting for the shared shell, bilingual string pairs for the
bounded UI, `localStorage` persistence, and semantic disclosures for secondary
controls.

## Decision

Select Option C.

1. All product routes render inside `WorkspaceLayout`.
2. `LocaleProvider` owns `zh-CN` / `en-US`, persists the choice, and updates the
   document language.
3. Bounded UI copy uses explicit Chinese/English pairs close to each component.
4. The Research page defaults to one Guided Research entry; Retrieval Lab and
   Evidence Audit are sibling tabs rather than vertically competing products.
5. Research scope and task history use progressive disclosure.
6. A selected sample question follows the locale; manually authored text is
   preserved verbatim.
7. No new production dependency or backend schema is introduced.

## Rationale

- one shared shell makes the product's information architecture visible;
- a question-first entry matches the real user job rather than the internal RAG
  implementation;
- explicit bilingual pairs are reviewable and sufficient for the current
  bounded route set;
- progressive disclosure keeps typed controls available without forcing every
  implementation detail into the first viewport;
- preserving manual text avoids destructive behavior during language changes.

## Consequences

### Positive

- the first desktop viewport contains the question composer and primary CTA;
- mobile users receive an explicit quick-start control and compact modes;
- route copy and language state remain consistent;
- no API, database, corpus, or model behavior changes;
- the design creates technical review-ready frontend talking points around information
  architecture, responsive behavior, accessibility, and state design.

### Negative

- bilingual string pairs are not a scalable translation catalog;
- domain payloads returned by the API can still contain the language stored in
  frozen fixtures;
- a future third language would justify a catalog-based localization system;
- the current bundle remains large and would benefit from later route-level
  code splitting.

### Operational impact

- browser acceptance must check both locales and desktop/mobile layouts;
- tests must clear persisted locale state;
- UI documentation must distinguish presentation language from source-document
  language and model capability.

## Revisit when

- more than two languages are required;
- translators need external catalog workflows;
- server-provided copy or locale-aware formatting becomes substantial;
- route-level code splitting is scheduled as a dedicated frontend performance
  milestone.
