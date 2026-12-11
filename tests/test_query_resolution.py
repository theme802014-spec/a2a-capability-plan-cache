import asyncio

import pytest

from capability_plan_cache import QueryRewriteMemo


def test_before_after_same_turn_and_context_model_call_comparison():
    async def run():
        query = "打开这个页面"
        context = [{"role": "user", "content": "打开个人中心"}]
        calls = {"before": 0, "after": 0}
        plans = {}

        async def before_rewrite(text, history, memory):
            calls["before"] += 1
            return "打开个人中心页面"

        before_planner_calls = 0
        for _ in range(2):
            result = await QueryRewriteMemo().resolve(query, context, before_rewrite)
            if result.cache_key not in plans:
                before_planner_calls += 1  # deterministic planner stub call
                plans[result.cache_key] = {"steps": ["open profile"]}
        before_total = calls["before"] + before_planner_calls

        memo = QueryRewriteMemo()
        plans.clear()
        after_planner_calls = 0

        async def after_rewrite(text, history, memory):
            calls["after"] += 1
            return "打开个人中心页面"

        for _ in range(2):
            result = await memo.resolve(query, context, after_rewrite)
            if result.cache_key not in plans:
                after_planner_calls += 1
                plans[result.cache_key] = {"steps": ["open profile"]}
        after_total = calls["after"] + after_planner_calls

        assert before_total == 3  # 2 rewrites + 1 planner
        assert after_total == 2   # 1 rewrite + 1 planner
        assert calls == {"before": 2, "after": 1}

    asyncio.run(run())


def test_context_mismatch_rewrites_again_and_does_not_reuse_wrong_resolution():
    async def run():
        calls = []
        memo = QueryRewriteMemo()

        async def rewrite(query, context, memory):
            calls.append(context[0]["content"])
            return context[0]["content"] + "页面"

        first = await memo.resolve("打开这个页面", [{"content": "个人中心"}], rewrite)
        second = await memo.resolve("打开这个页面", [{"content": "订单中心"}], rewrite)
        assert first.cache_key != second.cache_key
        assert first.cache_query == "个人中心页面"
        assert second.cache_query == "订单中心页面"
        assert calls == ["个人中心", "订单中心"]

    asyncio.run(run())


@pytest.mark.parametrize(("query", "rewritten"), [
    ("预算100元，打开这个页面", "预算180元，打开餐厅页面"),
    ("温度-5度，打开这个页面", "温度5度，打开天气页面"),
    ("比例1/2，打开这个页面", "比例12，打开计算页面"),
    ("明天不要读取档案，再打开这个页面", "明天读取档案，打开健康页面"),
    ("先查活动再打开这个页面", "查活动，打开社区页面"),
])
def test_dropped_numeric_or_critical_markers_disable_reuse(query, rewritten):
    async def run():
        memo = QueryRewriteMemo()
        calls = 0

        async def rewrite(*args):
            nonlocal calls
            calls += 1
            return rewritten

        for _ in range(2):
            result = await memo.resolve(query, [{"content": "上下文"}], rewrite)
            assert not result.reusable
            assert result.cache_key is None
            assert result.model_calls == 1
        assert calls == 2  # rejected resolutions are never memoized

    asyncio.run(run())


def test_no_context_and_uncertain_or_failed_rewrites_return_no_key():
    async def run():
        memo = QueryRewriteMemo()
        calls = 0

        async def rewrite(*args):
            nonlocal calls
            calls += 1
            return "打开那个页面"

        no_context = await memo.resolve("打开这个页面", [], rewrite)
        assert not no_context.reusable and no_context.model_calls == 0
        uncertain = await memo.resolve("打开这个页面", [{"content": "背景"}], rewrite)
        assert not uncertain.reusable and uncertain.reason == "rewrite_not_self_contained"
        assert calls == 1

        async def failed(*args):
            raise RuntimeError("private endpoint must not escape")

        failed_result = await memo.resolve("打开这个页面", [{"content": "背景"}], failed)
        assert failed_result.reason == "rewrite_failed"
        assert failed_result.cache_key is None

    asyncio.run(run())


def test_complete_query_uses_exact_key_without_rewrite():
    async def run():
        async def forbidden(*args):
            raise AssertionError("complete query should not trigger rewrite")
        result = await QueryRewriteMemo().resolve(
            "推荐附近餐厅", [], forbidden, requires_context=False,
        )
        assert result.cache_key == "exact-v2:推荐附近餐厅"
        assert result.model_calls == 0
        assert not result.rewritten

    asyncio.run(run())


def test_memo_expiry_and_capacity_are_bounded_and_non_sliding():
    async def run():
        clock = [10.0]
        calls = 0
        async def rewrite(query, context, memory):
            nonlocal calls
            calls += 1
            return context[0]["canonical"]

        expiring = QueryRewriteMemo(maxsize=4, ttl_seconds=5, clock=lambda: clock[0])
        a = [{"canonical": "A page"}]
        await expiring.resolve("open this", a, rewrite)
        clock[0] = 12
        assert (await expiring.resolve("open this", a, rewrite)).memo_hit
        clock[0] = 15  # a memo hit did not extend the original TTL
        assert not (await expiring.resolve("open this", a, rewrite)).memo_hit
        assert calls == 2

        bounded = QueryRewriteMemo(maxsize=2, ttl_seconds=50, clock=lambda: clock[0])
        b, c = [{"canonical": "B page"}], [{"canonical": "C page"}]
        await bounded.resolve("open this", a, rewrite)
        await bounded.resolve("open this", b, rewrite)
        assert (await bounded.resolve("open this", a, rewrite)).memo_hit  # refresh LRU order
        await bounded.resolve("open this", c, rewrite)
        assert not (await bounded.resolve("open this", b, rewrite)).memo_hit
        assert len(bounded._items) == 2

    asyncio.run(run())

def test_context_digest_key_does_not_contain_raw_request_or_context():
    async def run():
        memo = QueryRewriteMemo()
        async def rewrite(*args):
            return "打开个人中心页面"
        await memo.resolve("打开这个页面", [{"content": "我的个人中心"}], rewrite)
        keys = list(memo._items)
        assert len(keys) == 1 and len(keys[0]) == 64
        assert "打开这个页面" not in keys[0]
        assert "我的个人中心" not in keys[0]

    asyncio.run(run())


def test_memo_key_namespaces_protocol_planner_rewriter_and_output_limit():
    query = "打开这个页面"
    context = [{"content": "个人中心"}]
    memory = "记忆"
    base = QueryRewriteMemo()
    key = base._key(query, context, memory, "model-a", 60)
    assert key != base._key(query, context, memory, "model-b", 60)
    assert key != base._key(query, context, memory, "model-a", 30)
    assert key != QueryRewriteMemo(planner_signature="planner-v2")._key(
        query, context, memory, "model-a", 60,
    )
    assert key != QueryRewriteMemo(protocol_version="query-rewrite-v2")._key(
        query, context, memory, "model-a", 60,
    )


def test_non_json_context_abstains_instead_of_creating_an_unscoped_key():
    async def run():
        memo = QueryRewriteMemo()
        calls = 0
        async def rewrite(*args):
            nonlocal calls
            calls += 1
            return "打开个人中心页面"
        result = await memo.resolve("打开这个页面", [{"object": object()}], rewrite)
        assert result.reason == "context_not_fingerprintable"
        assert result.cache_key is None and not result.reusable
        assert calls == 0
    asyncio.run(run())
