"""Query one domain. Only the post_filter baseline and the oracle contact the source."""
import argparse
import datetime as dt
import json
import threading
import time
from contextlib import contextmanager

from embeddings.ann import _search_sql, _set_path
from embeddings.model import Encoder, to_pgvector
from mosaic_platform.freshness.register import DOMAINS_DIR
from mosaic_platform.runtime import db
from mosaic_platform.spec.retrieval_spec import load
from .fusion import POLICIES, Channel, fuse

_ENCODER_LOCK = threading.Lock()
_ENCODERS = {}


def encoder(model, dimensions):
    key = (model, dimensions)
    with _ENCODER_LOCK:
        inst = _ENCODERS.get(key)
        if inst is None:
            if len(_ENCODERS) >= 2:
                _ENCODERS.pop(next(iter(_ENCODERS)))
            inst = Encoder(model, dimensions)
            _ENCODERS[key] = inst
        return inst


def _rank_key(row):
    return (row[1] is None, -(float(row[1]) if row[1] is not None else 0.0), row[0])


@contextmanager
def _timed(timings, step):
    start = time.perf_counter()
    yield
    timings[step] = (time.perf_counter() - start) * 1000


def _key_list(rows):
    """Keys as a SQL list. They come from an index or a query result and are integers."""
    return ",".join(str(int(row[0])) for row in rows) or "NULL"


def fetch(spec, text, policy="freshness_weighted", *, oracle=False):
    """Read what `policy` needs and nothing else, so that E4 can compare real costs."""
    if policy not in POLICIES:
        raise ValueError(f"invalid policy: {policy}")
    ch, depth = spec.channels, spec.fusion["depth"]
    ix = spec.index(ch["ann"]["index"])
    timings, exact, live, facts, values = {}, [], None, None, None
    with _timed(timings, "encode"):
        vec = to_pgvector(encoder(ix.model, ix.dimensions).encode([text])[0])
    with _timed(timings, "ann"), db.pg(ix.target.database) as conn, conn.cursor() as cur:
        _set_path(cur, False, max(80, depth))
        try:
            cur.execute(_search_sql(ix, select_snapshot=False, content_hash=True), {"q": vec, "k": depth})
        except Exception as exc:
            if getattr(exc, "sqlstate", None) != "42703":       # undefined_column
                raise
            raise RuntimeError(f"index {ix.target.id} was built before content hashes existed; "
                               f"run `embed refresh` for domain {spec.domain}") from exc
        found = cur.fetchall()
        ann, embedded = [(r[0], r[-1]) for r in found], {r[0]: r[-2] for r in found}
        if oracle:
            _set_path(cur, True, max(80, depth))
            cur.execute(_search_sql(ix, select_snapshot=False), {"q": vec, "k": depth * 2})
            exact = [(r[0], r[-1]) for r in cur.fetchall()]
    need_facts = oracle or policy == "freshness_weighted"
    with _timed(timings, "sql"):
        # One statement returns the ranked list and, for freshness_weighted, what this
        # channel knows about every index hit, including those it would not rank itself, with
        # the hash of the text the index would embed today.
        query = (f"WITH facts(id, value_, ok, stamp) AS ({ch['sql']['query']}), "
                 f"ranked AS (SELECT * FROM facts WHERE ok ORDER BY value_ DESC, id LIMIT {depth})")
        if need_facts:
            hits = _key_list(ann)
            query += (f", content(id, hash) AS (SELECT {ix.key}, {ix.content_hash_sql} "
                      f"FROM {ix.source.relation} WHERE {ix.key} IN ({hits})) "
                      "SELECT f.*, c.hash FROM (SELECT * FROM ranked UNION "
                      f"SELECT * FROM facts WHERE id IN ({hits})) f LEFT JOIN content c ON c.id = f.id")
        else:
            query += " SELECT * FROM ranked"
        _, rows = db.trino(query)
    if need_facts:
        facts = {r[0]: (bool(r[2]), db.parse_ts(r[3]),
                        r[4] != embedded[r[0]] if r[4] is not None and r[0] in embedded else None)
                 for r in rows}
        values = {r[0]: float(r[1]) if r[1] is not None else None for r in rows}
    ranked = [(r[0], None) for r in sorted((r for r in rows if r[2]), key=_rank_key)[:depth]]
    ids = {"sql": ch["sql"]["dataset"], "ann": ix.target.id}
    with _timed(timings, "registry"), db.pg(db.PLATFORM_DB) as conn:
        wm = {key: (proof, sla) for key, proof, sla in conn.execute(
            "SELECT dataset_id, complete_through, freshness_sla_seconds "
            "FROM platform.watermarks JOIN platform.datasets USING(dataset_id) "
            "WHERE dataset_id=ANY(%s)", (list(ids.values()),))}
    now = dt.datetime.now(dt.timezone.utc)
    proofs = {c: wm.get(name, (None, None))[0] for c, name in ids.items()}
    slas = {c: wm.get(name, (None, None))[1] for c, name in ids.items()}
    ages = {c: max(0, (now - proofs[c]).total_seconds()) / slas[c]
            if proofs[c] and slas[c] else None for c in ids}
    if oracle or policy == "post_filter":
        with _timed(timings, "live"):
            pool = "" if oracle else f" WHERE id IN ({_key_list(ranked + ann)})"
            _, live_rows = db.trino(f"SELECT id, value_, ok FROM ({ch['live']['query']}) "
                                    f"AS live(id, value_, ok){pool}")
        live = [r[0] for r in sorted((r for r in live_rows if r[2]), key=_rank_key)]
    return dict(sql=ranked, ann=ann, facts=facts, values=values, ages=ages, slas=slas, proofs=proofs,
                now=now, live=live, exact=exact, timings=timings)


def rank(spec, data, policy, limit=10, decay=None):
    cfg = spec.fusion
    weights = cfg.get("weights") or {}
    sql, ann = data["sql"], data["ann"]
    live = set(data["live"] or [])
    if policy == "oracle":
        sql = [(key, None) for key in data["live"][:cfg["depth"]]]
        ann = [r for r in data["exact"] if r[0] in live][:cfg["depth"]]
        policy = "rrf"
    channels = {name: Channel(rows, data["proofs"][name], data["slas"][name],
                              float(weights.get(name, 1.0)))
                for name, rows in (("sql", sql), ("ann", ann))}
    hits = fuse(channels["sql"], channels["ann"], data["facts"], policy=policy, limit=limit,
                k=cfg["rrf_k"], depth=cfg["depth"], kind=decay or cfg["decay"], live=live)
    for hit in hits:
        for name, reason in hit["channels"].items():
            reason["age_sla"] = data["ages"][name]
    return hits


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--domain", required=True)
    p.add_argument("--text", required=True)
    p.add_argument("--policy", choices=POLICIES, default="freshness_weighted")
    p.add_argument("--decay", choices=["exponential", "linear", "step"])
    p.add_argument("--k", type=int, default=10)
    args = p.parse_args()
    spec = load(DOMAINS_DIR, args.domain)
    data = fetch(spec, args.text, args.policy)
    print(json.dumps(rank(spec, data, args.policy, args.k, args.decay), default=str))


if __name__ == "__main__":
    main()
