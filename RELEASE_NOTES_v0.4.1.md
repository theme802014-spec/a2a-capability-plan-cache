# Capability-aware Agent Plan Cache v0.4.1

This patch release demonstrates the full path from a context-resolved query key
to an exact plan hit and safe current-turn rebinding.

- Plan entries may preserve `cache_query` separately from raw `original_query`.
- `rebind_plan` retains current raw-query provenance, binds current `$request.*`
  fields, and replaces old whole-query literals only in query-related step inputs.
- Added an end-to-end synthetic example and regression test through `PlanStore`.

The example uses synthetic contracts, an injected rewrite stub, and a temporary
SQLite file. It does not call a live model, Agent Card, or business service. The
lexical rewrite guard remains a conservative screen, not semantic proof.
