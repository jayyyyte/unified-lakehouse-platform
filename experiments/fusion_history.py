"""Superseded fusion formulas, frozen so that E4 can measure what each revision changed.

Nothing in the platform imports this file. `v1` is platform/retrieval/fusion.py exactly as it
stood at commit 903eefd (ADR 0010, revised 2026-12-15). `gr1_eq52` is GR1 Eq. 5.1-5.2 as the
report writes them: each channel's age over its own SLA, no per-entity evidence. `v2` is the
first evidence-based formula (commit 6701180, ADR 0011 before section E): any newer row counts
as changed, whatever column moved, and the penalty grows with the time between the versions.
"""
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


def entity_penalty(kind, changed_at, stamp, ann_sla=None):
    """Soft attenuation for an entity that changed after refresh while remaining eligible."""
    if hasattr(changed_at, "tzinfo") and hasattr(stamp, "tzinfo") and ann_sla:
        lag_sla = max(0.0, (changed_at - stamp).total_seconds()) / ann_sla
        if kind == "exponential":
            return math.exp(-lag_sla)
        if kind == "linear":
            return max(0.1, 1.0 - lag_sla)
        if kind == "step":
            return 1.0 if lag_sla <= 1.0 else 0.5
        raise ValueError(kind)
    return 0.5


def v1(sql, ann, facts, ages, *, policy, kind, k, limit, live=None, ann_sla=None):
    if policy not in ("rrf", "post_filter", "freshness_weighted"):
        raise ValueError(policy)
    scores, reasons = {}, {}
    for channel, rows in (("sql", sql), ("ann", ann)):
        for rank, (key, stamp) in enumerate(rows, 1):
            eligible, changed_at = facts.get(key, (False, None))
            changed = bool(channel == "ann" and changed_at is not None
                           and stamp is not None and changed_at > stamp)
            weight = 1.0
            if policy == "freshness_weighted":
                weight = decay(kind, ages[channel])
                if channel == "ann" and ages["sql"] is not None and ages["sql"] <= 1:
                    if not eligible:
                        weight = 0.0
                    elif changed:
                        weight *= entity_penalty(kind, changed_at, stamp, ann_sla)
            reasons.setdefault(key, {})[channel] = dict(rank=rank, age_sla=ages[channel],
                                                       eligible=eligible, changed=changed,
                                                       weight=weight)
            if weight:
                scores[key] = scores.get(key, 0.0) + weight / (k + rank)
    keys = sorted(scores, key=lambda key: (-scores[key], key))
    if policy == "post_filter":
        keys = [key for key in keys if key in live]
    return [dict(key=key, score=scores[key], channels=reasons[key]) for key in keys[:limit]]


def gr1_eq52(sql, ann, ages, *, k, limit, kind="exponential", alpha=1.0, beta=1.0):
    """fusion(d) = alpha * sql(d) * g(s_sql) + beta * ann(d) * g(s_emb), sql(d) and ann(d) in RRF form."""
    g = {"exponential": lambda s: math.exp(-s), "linear": lambda s: max(0.0, 1.0 - s)}[kind]
    scores = {}
    for name, base, rows in (("sql", alpha, sql), ("ann", beta, ann)):
        weight = base * g(ages[name]) if ages[name] is not None else 0.0
        for rank, (key, _) in enumerate(rows, 1):
            if weight:
                scores[key] = scores.get(key, 0.0) + weight / (k + rank)
    return [dict(key=key) for key in sorted(scores, key=lambda key: (-scores[key], key))[:limit]]


def v2(sql, ann, facts, proofs, slas, *, k, depth, limit):
    """Exponential form with alpha = beta = 1, for pools in which Gold is proven at least as late as
    the index, which E4 guarantees: the relational channel then always has weight 1."""
    if None in proofs.values() or proofs["sql"] < proofs["ann"]:
        raise ValueError("v2 is frozen for pools whose relational channel is the fresher one")
    floor = (k + 1) / (k + depth)
    scores = {key: 1 / (k + rank) for rank, (key, _) in enumerate(sql, 1)}
    for rank, (key, stamp) in enumerate(ann, 1):
        eligible, changed_at = facts.get(key, (False, None))
        if not eligible:
            continue
        lag = (changed_at - stamp).total_seconds() / slas["ann"] if changed_at > stamp else 0.0
        scores[key] = scores.get(key, 0.0) + max(floor, math.exp(-lag)) / (k + rank)
    return [dict(key=key) for key in sorted(scores, key=lambda key: (-scores[key], key))[:limit]]
