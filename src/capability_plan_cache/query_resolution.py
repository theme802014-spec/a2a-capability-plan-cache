"""Context-aware query rewrite memo for canonical plan-cache keys.

The module never calls a model itself; integrations inject an async rewriter.
Raw requests and contexts are not retained in the memo. Only a digest key and a
validated canonical query are held in a bounded process-local LRU.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Awaitable, Callable, Optional

from .reuse_policy import exact_request_key

_ANAPHORA = re.compile(
    r"这个|那个|这些|那些|它们?|他们|她们|刚才|刚刚|之前|先前|上次|前一个|"
    r"上面|上述|接着|继续|还是|再(?:推荐|来|看|打开|查|说|找|问|发|试)"
)
_NUMBER = re.compile(r"[-+]?\d+(?:[./:-]\d+)*")
_CRITICAL_MARKERS = (
    "不要", "不需要", "无需", "禁止", "不能", "不想", "避免", "不", "别",
    "最多", "至少", "不超过", "以内", "预算", "必须", "只", "仅",
    "先", "再", "然后", "之后", "同时", "分别", "优先", "除非",
    "今天", "明天", "后天", "本周", "下周", "周末", "上午", "下午", "今晚", "现在",
)


@dataclass(frozen=True)
class QueryResolution:
    """Transient result; it intentionally does not retain the raw query/context."""

    cache_query: Optional[str]
    cache_key: Optional[str]
    reusable: bool
    rewritten: bool
    model_calls: int
    memo_hit: bool
    reason: str


class QueryRewriteMemo:
    """Bounded, expiring alias memo keyed by exact request and context identity.

    This is an optimization for repeated identical context-dependent inputs. It
    does not semantically retrieve across differently worded queries. A changed
    request, context, rewriter identity, or protocol version forces a new rewrite.
    """

    def __init__(self, *, maxsize: int = 512, ttl_seconds: float = 300,
                 protocol_version: str = "query-rewrite-v1", planner_signature: str = "planner-v1",
                 clock=time.monotonic):
        if isinstance(maxsize, bool) or not isinstance(maxsize, int) or maxsize < 1:
            raise ValueError("maxsize must be a positive integer")
        if not isinstance(ttl_seconds, (int, float)) or not math.isfinite(ttl_seconds) or ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive and finite")
        self.maxsize = maxsize
        self.ttl_seconds = float(ttl_seconds)
        self.protocol_version = str(protocol_version)
        self.planner_signature = str(planner_signature)
        self.clock = clock
        self._items = OrderedDict()
        self._lock = threading.RLock()

    def _key(self, query: str, context, memory_context, rewriter_identity: str, max_chars: int) -> str:
        material = json.dumps(
            [self.protocol_version, self.planner_signature, rewriter_identity, max_chars, query,
             context or [], memory_context or ""],
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    def _get(self, key: str) -> Optional[str]:
        now = self.clock()
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            expires_at, canonical = item
            if expires_at <= now:
                self._items.pop(key, None)
                return None
            self._items.move_to_end(key)
            return canonical

    def _put(self, key: str, canonical: str) -> None:
        with self._lock:
            self._items[key] = (self.clock() + self.ttl_seconds, canonical)
            self._items.move_to_end(key)
            while len(self._items) > self.maxsize:
                self._items.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    async def resolve(
        self,
        query: str,
        context,
        rewrite: Callable[[str, object, object], Awaitable[str]],
        *,
        memory_context=None,
        rewriter_identity: str = "default",
        requires_context: bool = True,
        max_chars: int = 60,
    ) -> QueryResolution:
        """Return a canonical exact key, or explicitly disable reuse on uncertainty.

        A caller should pass ``requires_context=False`` for an already complete
        request; it gets the conservative exact key without spending a rewrite call.
        If context is required but absent, malformed, or fails rewrite validation,
        no cache key is returned.
        """
        query = str(query or "").strip()
        if not query:
            return QueryResolution(None, None, False, False, 0, False, "empty_query")
        if isinstance(max_chars, bool) or not isinstance(max_chars, int) or max_chars < 1:
            raise ValueError("max_chars must be a positive integer")
        if not requires_context:
            return QueryResolution(query, exact_request_key(query), True, False, 0, False, "already_self_contained")
        if not context and not memory_context:
            return QueryResolution(None, None, False, False, 0, False, "context_missing")
        try:
            key = self._key(query, context, memory_context, rewriter_identity, max_chars)
        except (TypeError, ValueError):
            return QueryResolution(None, None, False, False, 0, False, "context_not_fingerprintable")
        if key is not None:
            canonical = self._get(key)
            if canonical is not None:
                return QueryResolution(canonical, exact_request_key(canonical), True, True, 0, True, "memo_hit")
        try:
            rewritten = await rewrite(query, context, memory_context)
        except Exception:
            return QueryResolution(None, None, False, False, 1, False, "rewrite_failed")
        if not isinstance(rewritten, str):
            return QueryResolution(None, None, False, False, 1, False, "rewrite_invalid_type")
        canonical = rewritten.strip()
        if not canonical or len(canonical) > max_chars:
            return QueryResolution(None, None, False, False, 1, False, "rewrite_empty_or_oversize")
        if _ANAPHORA.search(canonical):
            return QueryResolution(None, None, False, False, 1, False, "rewrite_not_self_contained")
        if not _preserves_critical_markers(query, canonical):
            return QueryResolution(None, None, False, False, 1, False, "rewrite_dropped_critical_marker")
        if key is not None:
            self._put(key, canonical)
        return QueryResolution(canonical, exact_request_key(canonical), True, True, 1, False, "rewritten")


def _preserves_critical_markers(original: str, rewritten: str) -> bool:
    if _NUMBER.findall(original) != _NUMBER.findall(rewritten):
        return False
    return all(rewritten.count(marker) >= original.count(marker) for marker in _CRITICAL_MARKERS)
