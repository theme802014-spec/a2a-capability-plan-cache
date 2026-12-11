"""Synthetic before/after call-count demo; injected rewrite stub, no LLM/network."""
from __future__ import annotations

import asyncio

from capability_plan_cache import QueryRewriteMemo


async def replay(memo_enabled: bool):
    memo = QueryRewriteMemo() if memo_enabled else None
    plans = set()
    counts = {"rewrite_calls": 0, "planner_calls": 0, "rewrite_memo_hits": 0}
    query = "打开这个页面"
    context = [{"role": "user", "content": "打开个人中心"}]

    async def rewrite(_query, _context, _memory):
        counts["rewrite_calls"] += 1
        return "打开个人中心页面"

    for _ in range(2):
        resolver = memo or QueryRewriteMemo()
        resolved = await resolver.resolve(query, context, rewrite)
        counts["rewrite_memo_hits"] += int(resolved.memo_hit)
        if resolved.cache_key not in plans:
            plans.add(resolved.cache_key)
            counts["planner_calls"] += 1
    counts["total_model_calls"] = counts["rewrite_calls"] + counts["planner_calls"]
    return counts


async def main():
    baseline = await replay(memo_enabled=False)
    optimized = await replay(memo_enabled=True)
    assert baseline["total_model_calls"] == 3
    assert optimized["total_model_calls"] == 2
    assert baseline["planner_calls"] == optimized["planner_calls"] == 1
    print({"before": baseline, "after": optimized,
           "model_calls_saved": baseline["total_model_calls"] - optimized["total_model_calls"],
           "scope": "synthetic stub; invocation counts only"})


if __name__ == "__main__":
    asyncio.run(main())
