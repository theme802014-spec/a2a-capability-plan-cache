# Capability-aware Agent Plan Cache v0.4.0

This release adds a small reference for context-resolved exact plan keys.

- `QueryRewriteMemo` keeps validated rewrites in a bounded process-local LRU.
- Memo identity includes the exact request, full context, memory, planner signature,
  rewrite protocol and caller-supplied rewriter identity.
- Context changes, absent context, model failure, unresolved output, numeric changes
  or dropped listed hard-condition markers abstain from reusable keys.
- Rewrite and planner model calls remain separately measurable.
- A deterministic before/after invocation-count demo and regression tests are added.

The lexical preservation guard is not a semantic-equivalence proof. The memo does
not persist raw context, but its digest is not anonymization and canonical query
text may still be personal. The production source store still retains original
request fields; deployments need their own privacy scope and retention policy.
The demo uses a stub and does not claim real latency or token savings.
