"""Compare HNSW configurations against an exact scan without touching the serving index."""
import argparse
import json
import statistics
import time

from embeddings import ledger
from embeddings.ann import _pct, _set_path
from embeddings.index import _text
from embeddings.model import Encoder, to_pgvector
from mosaic_platform.governance.guard import check_embedding_inputs
from mosaic_platform.freshness.register import DOMAINS_DIR
from mosaic_platform.runtime import db
from mosaic_platform.spec.retrieval_spec import load


def build_pool(ix, cur):
    """E3 measures every entity. Only eligible embeddings stay in the serving relation."""
    with db.pg(db.PLATFORM_DB) as conn:
        check = check_embedding_inputs(conn, ix.source.id, ix.text)
        if not check.ok:
            raise RuntimeError(check.describe())
    cur.execute(f"SELECT max(embedded_at) FROM {ix.target.table}")
    published = cur.fetchone()[0]
    snapshot = None
    with ledger.FILE.open() as stream:
        for line in stream:
            entry = json.loads(line)
            if (entry.get("target") == ix.target.id and entry.get("outcome") == "ok"
                    and db.parse_ts(entry.get("embedded_at")) == published):
                snapshot = entry["source_snapshot_id"]
    if not snapshot:
        raise RuntimeError("Missing source pin in the refresh ledger")
    _, rows = db.trino(f"SELECT {ix.key}, {', '.join(ix.text)} FROM {ix.source.relation} "
                       f"FOR VERSION AS OF {int(snapshot)}")
    cur.execute(f"CREATE TEMP TABLE e3_pool ON COMMIT DROP AS "
                f"SELECT {ix.key}, embedding FROM {ix.target.table}")
    cur.execute(f"SELECT {ix.key} FROM e3_pool")
    present = {r[0] for r in cur.fetchall()}
    missing = [r for r in rows if r[0] not in present]
    if len(present) + len(missing) != len(rows):
        raise RuntimeError("source and index keys disagree")
    if missing:
        vectors = Encoder(ix.model, ix.dimensions).encode([_text(r, ix) for r in missing])
        with cur.copy("COPY e3_pool FROM STDIN") as cp:
            for row, vector in zip(missing, vectors, strict=True):
                cp.write_row([row[0], to_pgvector(vector)])
    cur.execute("ANALYZE e3_pool")
    print("serving", len(present), "temporary extra vectors", len(missing))
    return len(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain", default="ecommerce")
    ap.add_argument("--samples", type=int, default=100)
    args = ap.parse_args()
    ix = load(DOMAINS_DIR, args.domain).index(None)
    with db.pg(ix.target.database) as conn, conn.cursor() as cur:
        cur.execute(f"SELECT embedding::text FROM {ix.target.table} "
                    f"ORDER BY md5({ix.key}::text || 'mosaic') LIMIT %s", (args.samples,))
        queries = [row[0] for row in cur.fetchall()]
        if not queries:
            raise RuntimeError("empty index")
        n = build_pool(ix, cur)
        sql = f"SELECT {ix.key} FROM {ix.target.table} ORDER BY embedding <=> %s::vector LIMIT 10"
        cur.execute("EXPLAIN " + sql, (queries[0],))
        planner = [r[0] for r in cur.fetchall() if "Order By:" not in r[0]]
        print("unpinned", planner)
        def run(statement, exact, ef):
            _set_path(cur, exact, ef)
            cur.execute("EXPLAIN " + statement, (queries[0],))
            plan = " ".join(r[0] for r in cur.fetchall())
            if (not exact and "e3_hnsw" not in plan) or (exact and "Seq Scan" not in plan):
                raise RuntimeError(plan)
            hits, latency = [], []
            for vector in queries:
                start = time.perf_counter()
                cur.execute(statement, (vector,))
                hits.append({row[0] for row in cur.fetchall()})
                latency.append((time.perf_counter() - start) * 1000)
            return hits, {f"p{p}_ms": _pct(latency, p / 100) for p in (50, 95, 99)}
        truth, baseline = run(sql.replace(ix.target.table, "e3_pool"), True, 40)
        for m, construction in [(8, 64), (16, 64), (16, 128), (32, 128)]:
            with conn.transaction(force_rollback=True):
                cur.execute("CREATE TEMP TABLE e3 AS SELECT * FROM e3_pool")
                cur.execute("SET LOCAL maintenance_work_mem='512MB'")
                t = time.perf_counter()
                cur.execute("CREATE INDEX e3_hnsw ON e3 USING hnsw (embedding vector_cosine_ops) "
                            f"WITH (m={m}, ef_construction={construction})")
                build = time.perf_counter() - t
                index_bytes = conn.execute("SELECT pg_relation_size('e3_hnsw')").fetchone()[0]
                cur.execute("ANALYZE e3")
                cur.execute("SET LOCAL enable_indexscan=on")
                cur.execute("SET LOCAL enable_seqscan=on")
                cur.execute("EXPLAIN " + sql.replace(ix.target.table, "e3"), (queries[0],))
                pool_plan = [r[0] for r in cur.fetchall() if "Order By:" not in r[0]]
                for ef in (10, 40, 100, 200):
                    hits, times = run(sql.replace(ix.target.table, "e3"), False, ef)
                    recall = statistics.mean(len(g & t) / len(t) for g, t in zip(hits, truth))
                    event = dict(event="e3", rows=n, queries=len(queries), m=m,
                                 ef_construction=construction, ef_search=ef, recall=recall, pool_plan=pool_plan,
                                 build_s=build, index_bytes=index_bytes, exact=baseline, planner=planner, **times)
                    print(json.dumps(event))
                    ledger.append(event)


if __name__ == "__main__":
    main()
