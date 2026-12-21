"""Plan cache evidence and safe current-request rebinding."""
from __future__ import annotations

import copy
import hashlib
import json
from typing import Any, Dict


def fingerprint(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def make_plan_cache_entry(*, original_query: str, demand_signature: Dict[str, Any], steps: list[Dict[str, Any]], dependencies: list[Dict[str, Any]], supply_snapshots: Dict[str, Any], cache_query: str | None = None, planner_version: str = "planner-v1", revision: int = 1) -> Dict[str, Any]:
    """Create serializable plan evidence without answers or credentials."""
    workflow = {"steps": copy.deepcopy(steps)}
    return {
        "schema": "plan-cache-entry/v1",
        "entry_id": fingerprint({"query": original_query, "workflow": workflow})[:24],
        "original_query": original_query,
        "cache_query": cache_query or original_query,
        "demand_signature": copy.deepcopy(demand_signature),
        "workflow": workflow,
        "dependencies": copy.deepcopy(dependencies),
        "supply_snapshots": copy.deepcopy(supply_snapshots),
        "planner_version": planner_version,
        "revision": revision,
        "status": "active",
        "plan_fingerprint": fingerprint(workflow),
    }


def rebind_plan(entry: Dict[str, Any], current_request: Dict[str, Any]) -> Dict[str, Any]:
    """Rebind a hit to this turn's request and resolved canonical query.

    ``request`` preserves raw current-turn provenance. If ``canonical_query`` is
    supplied, it binds the query slot and replaces old whole-query literals only
    inside step inputs. Other request slots bind from current-turn values. Stored
    plan evidence remains unchanged.
    """
    request = copy.deepcopy(current_request.get("request") or {})
    canonical = current_request.get("canonical_query")
    if canonical is not None and (not isinstance(canonical, str) or not canonical.strip()):
        raise ValueError("canonical_query must be a nonempty string when provided")
    binding_request = copy.deepcopy(request)
    if canonical is not None:
        binding_request["query"] = canonical
    old_query_literals = {
        value for value in (entry.get("original_query"), entry.get("cache_query"))
        if isinstance(value, str) and value
    }

    def bind_value(value: Any) -> Any:
        if isinstance(value, str) and value.startswith("$request."):
            key = value[len("$request."):]
            if key not in binding_request:
                raise ValueError(f"missing current request slot: {key}")
            return copy.deepcopy(binding_request[key])
        if isinstance(value, dict):
            return {key: bind_value(item) for key, item in value.items()}
        if isinstance(value, list):
            return [bind_value(item) for item in value]
        return value

    workflow = copy.deepcopy(entry.get("workflow") or {"steps": []})
    for step in workflow.get("steps", []):
        inputs = step.get("inputs") or {}
        rebound = bind_value(inputs)
        if canonical is not None:
            for key, value in list(rebound.items()):
                if isinstance(value, str) and key in {"query", "resolved_query", "user_query"} and value in old_query_literals:
                    rebound[key] = canonical
        step["inputs"] = rebound

    return {
        "workflow": workflow,
        "request": request,
        "canonical_query": canonical,
        "source_entry_id": entry.get("entry_id"),
    }
