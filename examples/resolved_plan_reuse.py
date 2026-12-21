"""Integrate context rewrite, exact plan lookup, and current query rebinding."""
from __future__ import annotations
import asyncio
import tempfile
from pathlib import Path
from capability_plan_cache import PlanStore, QueryRewriteMemo, exact_request_key, make_plan_cache_entry, rebind_plan


def supply():
    return {"domain":"community", "card_version":"1", "source_id":"synthetic-community",
            "skills":{"task.handle":{"description":"Synthetic community task"}}}

def getter(_):
    return {"fingerprint":"community-contract"}

async def main():
    calls={"rewrite":0,"planner":0}
    memo=QueryRewriteMemo()
    async def rewrite(_query, _context, _memory):
        calls["rewrite"]+=1
        return "打开个人中心页面"
    with tempfile.TemporaryDirectory() as folder:
        store=PlanStore(Path(folder)/"plans.db", clock=lambda: 1000.0)
        store.observe("community", supply())
        first_raw="打开这个页面"
        first_context=[{"role":"user","content":"打开个人中心"}]
        first=memo.resolve(first_raw, first_context, rewrite)
        first=await first
        if store.lookup(first.cache_key, getter)["entry"] is None:
            calls["planner"]+=1
            entry=make_plan_cache_entry(
                original_query=first_raw, cache_query=first.cache_query, demand_signature={},
                # Deliberately emulate a plan created with the raw elliptical input.
                steps=[{"id":"s1","agent":"community","capability":"community","action":"navigate",
                        "inputs":{"query":first_raw},"depends_on":[]}],
                dependencies=[{"step_id":"s1","domain":"community","capability":"community",
                               "skill_id":"task.handle","contract_fingerprint":"community-contract"}],
                supply_snapshots=store.snapshot(),
            )
            store.put(first.cache_key, entry)

        current_raw="进入那个页面"
        current_context=[{"role":"user","content":"进入个人中心"}]
        current=await memo.resolve(current_raw, current_context, rewrite)
        plan_hit=store.lookup(current.cache_key, getter)
        assert plan_hit["entry"] is not None
        rebound=rebind_plan(plan_hit["entry"], {
            "request":{"query":current_raw}, "canonical_query":current.cache_query,
        })
        assert rebound["request"]["query"]==current_raw
        assert rebound["workflow"]["steps"][0]["inputs"]["query"]==current.cache_query
        print({"first_canonical_key":first.cache_key,
               "second_canonical_key":current.cache_key,
               "second_rewrite_calls":current.model_calls,
               "planner_calls":calls["planner"],
               "plan_cache_hit":True,
               "current_raw_query_preserved":rebound["request"]["query"],
               "downstream_query_bound":rebound["workflow"]["steps"][0]["inputs"]["query"]})

if __name__=="__main__":
    asyncio.run(main())
