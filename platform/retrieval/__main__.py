"""Query one domain. Only the explicit live baseline contacts OLTP."""
import argparse
import datetime as dt
import json
import threading

from embeddings.ann import _search_sql, _set_path
from embeddings.model import Encoder, to_pgvector
from mosaic_platform.freshness.register import DOMAINS_DIR
from mosaic_platform.runtime import db
from mosaic_platform.spec.retrieval_spec import load
from .fusion import fuse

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


def fetch(spec, text, *, oracle=False, post_filter=False):
    ch, depth = spec.channels, spec.fusion["depth"]
    ix = spec.index(ch["ann"]["index"])
    vec = to_pgvector(encoder(ix.model, ix.dimensions).encode([text])[0])
    with db.pg(ix.target.database) as conn, conn.cursor() as cur:
        _set_path(cur, False, max(80, depth))
        cur.execute(_search_sql(ix, select_snapshot=False), {"q": vec, "k": depth})
        ann = [(r[0], r[-1]) for r in cur.fetchall()]
        exact = []
        if oracle:
            _set_path(cur, True, max(80, depth))
            cur.execute(_search_sql(ix, select_snapshot=False), {"q": vec, "k": depth * 2})
            exact = [(r[0], r[-1]) for r in cur.fetchall()]
    # Numeric keys come from the index. A single read returns the SQL top list
    # and the row evidence for every ANN hit, including ineligible rows.
    keys = ",".join(str(int(key)) for key, _ in ann) or "NULL"
    sql = ch["sql"]["query"]
    _, rows = db.trino(f"WITH facts(id, value_, ok, stamp) AS ({sql}), "
                       "ranked AS (SELECT * FROM facts WHERE ok "
                       f"ORDER BY value_ DESC, id LIMIT {depth}) "
                       f"SELECT * FROM ranked UNION SELECT * FROM facts WHERE id IN ({keys})")
    facts = {key: (ok, db.parse_ts(ts)) for key, _, ok, ts in rows}
    ranked = [(r[0], None) for r in sorted((r for r in rows if r[2]), key=_rank_key)[:depth]]
    ids = {"sql": ch["sql"]["dataset"], "ann": ix.target.id}
    with db.pg(db.PLATFORM_DB) as conn:
        wm = {key: (proof, sla) for key, proof, sla in conn.execute(
            "SELECT dataset_id, complete_through, freshness_sla_seconds "
            "FROM platform.watermarks JOIN platform.datasets USING(dataset_id) "
            "WHERE dataset_id=ANY(%s)", (list(ids.values()),))}
    now = dt.datetime.now(dt.timezone.utc)
    ages, slas = {}, {}
    for channel, name in ids.items():
        proof, sla = wm.get(name, (None, None))
        slas[channel] = sla
        ages[channel] = max(0, (now - proof).total_seconds()) / sla if proof and sla else None
    live = None
    if oracle or post_filter:
        _, live_rows = db.trino(ch["live"]["query"])
        live = [r[0] for r in sorted((r for r in live_rows if r[2]), key=_rank_key)]
    return dict(sql=ranked, ann=ann, facts=facts, ages=ages, slas=slas, live=live, exact=exact)


def rank(spec, data, policy, limit=10, decay=None):
    cfg = spec.fusion
    sql, ann = data["sql"], data["ann"]
    live = set(data["live"] or [])
    if policy == "oracle":
        sql = [(key, None) for key in data["live"][:cfg["depth"]]]
        ann = [r for r in data["exact"] if r[0] in live][:cfg["depth"]]
        policy = "rrf"
    return fuse(sql, ann, data["facts"], data["ages"], policy=policy, limit=limit,
                k=cfg["rrf_k"], kind=decay or cfg["decay"], live=live,
                ann_sla=(data.get("slas") or {}).get("ann"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--domain", required=True)
    p.add_argument("--text", required=True)
    p.add_argument("--policy", choices=["rrf", "post_filter", "freshness_weighted"],
                   default="freshness_weighted")
    p.add_argument("--decay", choices=["exponential", "linear", "step"])
    p.add_argument("--k", type=int, default=10)
    args = p.parse_args()
    spec = load(DOMAINS_DIR, args.domain)
    data = fetch(spec, args.text, post_filter=args.policy == "post_filter")
    print(json.dumps(rank(spec, data, args.policy, args.k, args.decay), default=str))


if __name__ == "__main__":
    main()
