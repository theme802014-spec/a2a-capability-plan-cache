# Context-resolved query keys

A short follow-up such as “open that page” cannot safely be globally keyed by its
raw text. A planner integration may first resolve it against the current context,
then use the self-contained resolution as an exact plan key.

```python
resolution = await memo.resolve(
    raw_query,
    current_context,
    rewrite_with_model,
    memory_context=memory_context,
    rewriter_identity="model-and-prompt-revision",
    requires_context=True,
)
if resolution.reusable:
    cached = store.lookup(resolution.cache_key, capability_getter)
    if cached["entry"] is not None:
        bound = rebind_plan(cached["entry"], {
            "request": {"query": raw_query, "location": current_location},
            "canonical_query": resolution.cache_query,
        })
```

`QueryRewriteMemo` is a small reference component. The injected rewrite function
owns model/API configuration. The memo only reuses an earlier validated rewrite
when raw query, full supplied context, memory, planner signature, rewriter identity,
protocol version and output-length bound all match. It stores a SHA-256 digest
plus the canonical text in a bounded process-local LRU (default: 512 entries, five-minute TTL); it does not
persist the raw context or query in the memo. The digest is not anonymization: a
small or guessable input may be dictionary-attacked, and the canonical text itself
can still contain personal information.

For context-dependent requests, missing context, model errors, malformed/empty
output, unresolved pronouns, excessive length, changed Arabic-number sequences, or
dropped listed negation/order/time/constraint markers return `reusable=False` and
no key. The caller must then run its safe planning path without retrieving or
storing the ambiguous request as a reusable global plan. Complete requests can use
the exact-key path directly and spend no rewrite call.

## What the guard establishes

The lexical guard catches common high-risk rewrite failures such as `100` to `180`,
`-5` to `5`, dropping an explicit “do not”, or changing an ordered request into an
unordered one. It is deliberately conservative and is **not** a semantic-equivalence proof. It
does not reliably detect changed named entities, locations, implicit constraints,
Chinese-number paraphrases, or every multi-goal change.
Unknown or rejected rewrites must abstain from reuse.

A plan entry may store `cache_query` next to `original_query`. On a cache hit,
`rebind_plan` preserves this turn's raw query in request provenance, binds
`$request.*` placeholders from current-turn request values, and replaces whole
query literals in step input fields (`query`, `resolved_query`, `user_query`) when
they equal the old entry query or old canonical query. It substitutes only input
slots; explanatory text and arbitrary fields are untouched. The caller must still
run structural and capability/version checks. Before persisting raw user wording
in a cross-user knowledge base, define privacy scope, retention and sensitive-data
handling. The production source integration still stores original request fields
in its plan entries, so this helper alone does not make that store privacy-safe.

## Cost boundary

The memo avoids repeat rewrite calls only for the same raw query and same supplied
context. Different wording or context still invokes the rewriter. It is
process-local, so a restart loses aliases. Concurrent identical cache misses are
not single-flighted in this reference and may issue duplicate rewrite calls.
It is not a semantic nearest-neighbor index and it does not establish that a
rewrite result is correct.

Run `python examples/query_rewrite_demo.py` to compare a deterministic two-turn
scenario, and `python examples/resolved_plan_reuse.py` to see a full canonical-key
lookup and input rebinding. Both use injected deterministic functions, not a live
model or service; they do not measure real latency, tokens, or online hit rates.
