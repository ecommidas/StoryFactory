"""Privacy-safe aggregation of provider-reported AI usage telemetry."""
from __future__ import annotations

import json
from collections import defaultdict


def _payload(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            result = json.loads(value)
            return result if isinstance(result, dict) else {}
        except (TypeError, ValueError):
            return {}
    return {}


def _count(value):
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return 0
    return max(0, number)


def summarize_usage(generation_records=(), benchmark_attempts=()):
    """Aggregate only provider-reported tokens; never estimate monetary cost."""
    groups = defaultdict(lambda: {
        "calls": 0, "success": 0, "errors": 0, "input_tokens": 0,
        "output_tokens": 0, "total_tokens": 0, "usage_unavailable": 0,
        "duration_ms": 0,
    })
    totals = {
        "calls": 0, "success": 0, "errors": 0, "input_tokens": 0,
        "output_tokens": 0, "total_tokens": 0, "usage_unavailable": 0,
        "duration_ms": 0,
    }

    entries = []
    for row in generation_records or ():
        entries.append((row, str(row.get("task_type") or "generation")))
    for row in benchmark_attempts or ():
        entries.append((row, "benchmark:" + str(row.get("stage") or "generation")))

    for row, task in entries:
        provider = str(row.get("provider_id") or "unknown")
        model = str(row.get("model_id") or "unknown")
        group = groups[(provider, model, task)]
        usage = _payload(row.get("usage_json", row.get("usage")))
        input_tokens = _count(usage.get("input_tokens"))
        output_tokens = _count(usage.get("output_tokens"))
        total_tokens = _count(usage.get("total_tokens")) or input_tokens + output_tokens
        has_usage = bool(usage) and any(
            key in usage for key in ("input_tokens", "output_tokens", "total_tokens")
        )
        status = str(row.get("status") or "").lower()
        values = {
            "calls": 1,
            "success": int(status in {"success", "completed", "complete", "ok"}),
            "errors": int(status in {"error", "failed", "failure"}),
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "usage_unavailable": int(not has_usage),
            "duration_ms": _count(row.get("duration_ms")),
        }
        for target in (group, totals):
            for key, value in values.items():
                target[key] += value

    rows = [
        {"provider": key[0], "model": key[1], "task": key[2], **value}
        for key, value in groups.items()
    ]
    rows.sort(key=lambda item: (-item["total_tokens"], item["provider"], item["model"], item["task"]))
    return {"totals": totals, "by_model_task": rows}
