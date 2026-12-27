"""Three ways to answer one search, computed from a single read, for the demo.

Both fused columns let the SQL channel rank only the index hits it still calls eligible. That is
the set-up measured in ADR 0013 (`rrf_narrow`, `fw_narrow`), which was not adopted as the platform
default; so it is composed here, from the unchanged `fuse()`, and not in platform/.
"""
TOP = 5


def _narrowed(data):
    """The SQL channel's order over the index hits it still accepts."""
    facts, values = data["facts"], data["values"]
    keys = [key for key, _ in data["ann"] if facts.get(key, (False,))[0]]
    return [(key, None) for key in sorted(keys, key=lambda k: (values[k] is None, -(values[k] or 0), k))]


def compare(cfg, data, fusion):
    """cfg: the `fusion` section of retrieval.yaml. data: fetch(..., "freshness_weighted").
    fusion: the platform's fusion module."""
    k, depth, weights = cfg["rrf_k"], cfg["depth"], cfg.get("weights") or {}
    channel = {name: fusion.Channel(rows, data["proofs"][name], data["slas"][name], float(weights.get(name, 1.0)))
               for name, rows in (("sql", _narrowed(data)), ("ann", data["ann"]))}
    evidence = {key: fusion.verdict(*data["facts"].get(key, (False, None, None)), stamp, channel["sql"], channel["ann"])
                for key, stamp in data["ann"]}
    ann_rank = {key: i for i, (key, _) in enumerate(data["ann"], 1)}

    def row(key, rank, score, channels):
        def part(name):
            c = channels.get(name)
            return c and dict(rank=c["rank"], weight=c["weight"], adds=c["weight"] / (k + c["rank"]))
        return dict(key=key, rank=rank, score=score, evidence=evidence[key], ann=part("ann"), sql=part("sql"))

    def fused(policy):
        hits = fusion.fuse(channel["sql"], channel["ann"], data["facts"], policy=policy, k=k, depth=depth,
                           limit=2 * depth, kind=cfg["decay"])
        return [row(h["key"], i, h["score"], h["channels"]) for i, h in enumerate(hits, 1)]

    semantic = [row(key, i, 1 / (k + i), {"ann": dict(rank=i, weight=1.0)}) for key, i in ann_rank.items()]
    rrf, mosaic = fused("rrf"), fused("freshness_weighted")
    placed = {r["key"]: r for r in mosaic}
    shown = {r["key"] for r in mosaic[:TOP]}
    # What the other two still show and the evidence moved out of MOSAIC's first places.
    gone = dict.fromkeys(r["key"] for r in semantic[:TOP] + rrf[:TOP]
                         if r["key"] not in shown and evidence[r["key"]] in ("refuted", "changed"))
    demoted = [placed.get(key) or row(key, None, 0.0, {"ann": dict(rank=ann_rank[key], weight=0.0)}) for key in gone]
    return dict(columns=dict(semantic=semantic[:TOP], rrf=rrf[:TOP], mosaic=mosaic[:TOP]), demoted=demoted)
