"""E2. Compare two disposable Iceberg layouts on one pinned snapshot and inspect TopN."""
import argparse
import json
import statistics
import time
import uuid
from pathlib import Path

from tools.trino import query, query_with_columns, scalar

ROOT = Path(__file__).resolve().parents[1]


def pushdown(trials):
    out = {}
    for catalog, relation, key, score in [
        ("mysql", "ecommerce_tx.orders", "order_id", "total_amount"),
        ("postgresql", "public.inventory", "product_id", "stock_qty"),
    ]:
        sql = f"SELECT {key},{score} FROM {catalog}.{relation} ORDER BY {score} DESC,{key} LIMIT 100"
        samples = {"true": [], "false": []}
        plans = {}
        expected = None
        for i in range(trials + 1):
            for flag in list(samples)[::1 if i % 2 else -1]:
                session = {catalog + ".topn_pushdown_enabled": flag}
                if not i:
                    plans[flag] = query_with_columns("EXPLAIN (TYPE DISTRIBUTED) " + sql,
                                                     session=session)[1][0][0]
                stats = {}
                start = time.perf_counter()
                rows = query_with_columns(sql, session=session, stats=stats)[1]
                elapsed = time.perf_counter() - start
                if expected is not None and rows != expected:
                    raise RuntimeError("pushdown changed top hits")
                expected = rows
                if i:
                    sample = {k: stats.get(k) for k in ("processedRows", "processedBytes",
                                                       "physicalInputBytes", "cpuTimeMillis", "query_id")}
                    samples[flag].append(dict(sample, seconds=elapsed))
        out[catalog] = {"sql": sql, "plans": plans, "samples": samples}
        print(catalog, {flag: statistics.median(s["seconds"] for s in runs)
                        for flag, runs in samples.items()})
    return out


def benchmark(trials=5, keep_tables=False):
    source = "iceberg.gold.orders"
    snap = scalar('SELECT snapshot_id FROM iceberg.gold."orders$snapshots" '
                  'ORDER BY committed_at DESC LIMIT 1')
    suffix = uuid.uuid4().hex[:10]
    tables = {}
    query("CREATE SCHEMA IF NOT EXISTS iceberg.benchmark")
    try:
        for layout, parts in [("daily", "'day(created_at)', 'bucket(region, 16)'"),
                              ("monthly", "'month(created_at)'")]:
            table = f"iceberg.benchmark.e2_{layout}_{suffix}"
            query(f"CREATE TABLE {table} WITH (partitioning=ARRAY[{parts}]) AS "
                  f"SELECT * FROM {source} FOR VERSION AS OF {int(snap)}")
            tables[layout] = table
            query(f"ALTER TABLE {table} EXECUTE optimize")
            query(f"ANALYZE {table}")
        cutoff = scalar(f"SELECT to_iso8601(max(created_at) - interval '7' day) FROM {source} "
                        f"FOR VERSION AS OF {int(snap)}")
        queries = {
            "top": "SELECT order_id, total_amount FROM {} ORDER BY total_amount DESC, order_id LIMIT 100",
            "recent": ("SELECT region, count(*), sum(total_amount) FROM {} WHERE created_at >= "
                       f"from_iso8601_timestamp('{cutoff}') GROUP BY region ORDER BY region")}
        result = {"snapshot": snap, "rows": scalar(f"SELECT count(*) FROM {tables['daily']}"),
                  "tables": tables, "runs": {}, "cutoff": cutoff, "pushdown": pushdown(trials)}
        for name, template in queries.items():
            timings = {k: [] for k in tables}
            plans = {}
            expected = None
            for i in range(trials + 1):
                for layout in list(tables)[::1 if i % 2 else -1]:
                    sql = template.format(tables[layout])
                    if i == 0:
                        plans[layout] = query("EXPLAIN (TYPE DISTRIBUTED) " + sql)[0][0]
                    start = time.perf_counter()
                    rows = query(sql)
                    duration = time.perf_counter() - start
                    if expected is not None and rows != expected:
                        raise RuntimeError("layout results differ")
                    expected = rows
                    if i:
                        timings[layout].append(duration)
            result["runs"][name] = {"plans": plans, "seconds": timings,
                                    "median": {k: statistics.median(v) for k, v in timings.items()}}
            print(name, result["runs"][name]["median"])
        ledger = ROOT / "experiments/results/e2_lakehouse.jsonl"
        ledger.parent.mkdir(parents=True, exist_ok=True)
        with ledger.open("a", encoding="utf8") as f:
            f.write(json.dumps(result) + "\n")
    finally:
        if not keep_tables:
            for table in tables.values():
                query(f"DROP TABLE IF EXISTS {table}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--keep-tables", action="store_true",
                        help="retain temporary iceberg.benchmark tables after measurement")
    args = parser.parse_args()
    benchmark(trials=args.trials, keep_tables=args.keep_tables)


if __name__ == "__main__":
    main()
