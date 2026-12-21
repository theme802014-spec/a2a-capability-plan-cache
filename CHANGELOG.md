# Changelog

## 0.4.1 - 2026-12-21

- Added an integrated resolved-plan reuse example covering rewrite, canonical exact lookup, and current-turn DAG rebinding.
- Plan entries can retain a canonical `cache_query` alongside original request provenance.
- `rebind_plan` now binds `$request.*` inputs from the current turn and replaces old whole-query literals in query slots with the current canonical resolution.
- Added regression coverage proving raw current query provenance is retained while downstream receives the canonical self-contained query.

## 0.4.0 - 2026-12-11

- Added a context-scoped, bounded query-rewrite memo and canonical exact key result.
- Reject rewrites that remain contextual or visibly drop numeric and listed hard-condition markers.
- Kept rewrite-model and planner-model call counts separate in the reference API.
- Added a deterministic before/after invocation-count demo and tests.
- Documented that lexical checks are not semantic proofs and digests are not anonymization.

## 0.3.0 - 2026-11-25

- Added dependency-scoped reuse policy and separate opportunity uncertainties.
- Added SQLite plans, supply observations, archived replacements and review queue.
- Added generation-time evidence consistency and lease/revision guards.
- Added injected concurrent refresh and bounded aggregate metrics.
- Corrected the demo to assess the entire DAG with full supply evidence.
- Added lifecycle/race examples and regression tests.
- Added source-system evaluation notes, explicitly separate from public reproduction.
- Rebinding now fails on missing slots and only modifies step inputs.
- Missing dependency fingerprints block reuse; changed fingerprints require review.

## 0.2.0 - 2026-11-17

- Added serializable `PlanCacheEntry` and safe current-request rebinding.
- Added synthetic multi-step health/community planning example.
- Added Agent Card v1/v2 fixtures and runnable impact demo.
- Added JSON Schemas for demand, supply, and plan evidence.
- Expanded architecture, lifecycle, data model, invalidation, evaluation, and prior-art notes.

## 0.1.0

- Added source-grounded demand validation.
- Added field-level Agent Card supply diffs.
- Added conservative shadow impact assessment.
