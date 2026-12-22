"""Rank fusion in which a fresher channel may overrule a staler one (ADR 0011).

RRF's ranking does not change when every weight is multiplied by the same number, so the
staleness both channels share carries no ranking information. Two things do:

- per key: what the relational channel, when it is the fresher one, says about an entity
  the index returned (refuted, confirmed or changed since the index was built);
- per channel, only where no such evidence exists: how far it trails the freshest channel.

`now` is therefore not an input. Absolute age is reported beside an answer, never scored.
"""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass

POLICIES = ("rrf", "weighted", "post_filter", "freshness_weighted")


@dataclass(frozen=True)
class Channel:
    """One ranked list and what the Freshness Registry can prove about it."""
    rows: list                          # [(key, stamp)], best first
    proof: dt.datetime | None = None    # complete_through; None = nothing proven
    sla: float | None = None            # seconds
    weight: float = 1.0                 # alpha or beta of GR1 Eq. 5.2


def decay(kind: str, lag: float) -> float:
    """g(.) of GR1 Eq. 5.2. `lag` is in SLA units and never negative."""
    if kind == "exponential":
        return math.exp(-lag)
    if kind == "linear":
        return max(0.0, 1.0 - lag)
    if kind == "step":
        return float(lag <= 1.0)
    raise ValueError(kind)


def rank_floor(k: int, depth: int) -> float:
    """The weight that puts a list's first result level with its last (M6-A3).

    Anything lower cannot demote an entity further, it can only lose it. So this is the
    least weight staleness may leave on an entity that is still eligible.
    """
    return (k + 1) / (k + depth)


def _attenuate(kind, behind: dt.timedelta, sla, floor) -> float:
    seconds = behind.total_seconds()
    if seconds <= 0:
        return 1.0
    return max(floor, decay(kind, seconds / sla)) if sla else floor


def _channel_trust(channel, freshest, kind, floor) -> float:
    if freshest is None:                # nothing proven anywhere: no basis to prefer one
        return 1.0
    if channel.proof is None:
        return floor
    return _attenuate(kind, freshest - channel.proof, channel.sla, floor)


def verdict(eligible, changed_at, stamp, sql: Channel, ann: Channel) -> str:
    """What the relational channel's row says about one index hit (M6-A1)."""
    row_newer = changed_at is not None and stamp is not None and changed_at > stamp
    channel_newer = sql.proof is not None and (ann.proof is None or sql.proof >= ann.proof)
    if not (row_newer or channel_newer):
        return "unchecked"
    if not eligible:
        return "refuted"
    return "changed" if row_newer else "confirmed"


def fuse(sql: Channel, ann: Channel, facts=None, *, policy, k, depth, limit,
         kind="exponential", live=None):
    """Merge two ranked lists. `facts` maps key -> (eligible, changed_at) as the relational
    channel sees it now; `live` is the set of keys eligible at the source (post_filter)."""
    if policy not in POLICIES:
        raise ValueError(policy)
    by_evidence = policy == "freshness_weighted"
    if by_evidence and facts is None:
        raise ValueError("freshness_weighted needs per-key facts")
    floor = rank_floor(k, depth)
    freshest = max((c.proof for c in (sql, ann) if c.proof is not None), default=None)
    scores, reasons = {}, {}
    for name, channel in (("sql", sql), ("ann", ann)):
        trust = _channel_trust(channel, freshest, kind, floor) if by_evidence else 1.0
        base = channel.weight if policy in ("weighted", "freshness_weighted") else 1.0
        for rank, (key, stamp) in enumerate(channel.rows, 1):
            factor, evidence = trust, None
            if by_evidence and name == "ann":
                eligible, changed_at = facts.get(key, (False, None))
                evidence = verdict(eligible, changed_at, stamp, sql, ann)
                if evidence == "refuted":
                    factor = 0.0
                elif evidence == "confirmed":
                    factor = 1.0
                elif evidence == "changed":
                    factor = _attenuate(kind, changed_at - stamp, ann.sla, floor)
            weight = base * factor
            reasons.setdefault(key, {})[name] = dict(rank=rank, weight=weight, evidence=evidence)
            if weight > 0:
                scores[key] = scores.get(key, 0.0) + weight / (k + rank)
    keys = sorted(scores, key=lambda key: (-scores[key], key))
    if policy == "post_filter":
        keys = [key for key in keys if key in live]
    return [dict(key=key, score=scores[key], channels=reasons[key]) for key in keys[:limit]]
