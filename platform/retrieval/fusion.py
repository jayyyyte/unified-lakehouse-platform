"""Rank fusion with per-channel completeness and per-key change evidence."""
import math


def decay(kind, age):
    if age is None:
        return 0.0
    # Both channels are equally trusted within SLA. Age is measured in SLA units.
    if kind == "step":
        return float(age <= 1)
    age = max(0.0, age - 1.0)
    if kind == "linear":
        return max(0.0, 1.0 - age)
    if kind == "exponential":
        return math.exp(-age)
    raise ValueError(kind)


def fuse(sql, ann, facts, ages, *, policy, kind, k, limit, live=None):
    if policy not in ("rrf", "post_filter", "freshness_weighted"):
        raise ValueError(policy)
    scores, reasons = {}, {}
    for channel, rows in (("sql", sql), ("ann", ann)):
        for rank, (key, stamp) in enumerate(rows, 1):
            eligible, changed_at = facts.get(key, (False, None))
            changed = bool(channel == "ann" and changed_at and changed_at > stamp)
            weight = 1.0
            if policy == "freshness_weighted":
                weight = decay(kind, ages[channel])
                if channel == "ann" and ages["sql"] is not None and ages["sql"] <= 1:
                    if not eligible or changed:
                        weight = 0.0
            reasons.setdefault(key, {})[channel] = dict(rank=rank, age_sla=ages[channel],
                                                       changed=changed, weight=weight)
            if weight:
                scores[key] = scores.get(key, 0.0) + weight / (k + rank)
    keys = sorted(scores, key=lambda key: (-scores[key], key))
    if policy == "post_filter":
        keys = [key for key in keys if key in live]
    return [dict(key=key, score=scores[key], channels=reasons[key]) for key in keys[:limit]]
