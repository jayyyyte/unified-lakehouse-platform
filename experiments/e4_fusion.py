"""Small controlled E4. Host drives CDC. The jobs runtime compares policies on one pool."""
import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICIES = ("rrf", "post_filter", "freshness_weighted")


def ndcg(keys, oracle, k=10):
    gain = {key: k - i for i, key in enumerate(oracle[:k])}
    def dcg(items):
        return sum(gain.get(v, 0) / math.log2(i + 2) for i, v in enumerate(items[:k]))
    return dcg(keys) / dcg(oracle) if gain else 0.0


def measure(texts):
    from mosaic_platform.freshness.register import DOMAINS_DIR
    from mosaic_platform.spec.retrieval_spec import load
    from mosaic_platform.retrieval.__main__ import fetch, rank
    spec = load(DOMAINS_DIR, "ecommerce")
    result = []
    for text in texts:
        data = fetch(spec, text, oracle=True)
        truth = [r["key"] for r in rank(spec, data, "oracle")]
        row = {"text": text, "oracle": truth, "ages": data["ages"], "top": data["ann"][0][0]}
        if any(v is None or v > 1 for v in data["ages"].values()):
            raise RuntimeError(f"refresh both channels before E4: {row}")
        for policy in POLICIES:
            keys = [r["key"] for r in rank(spec, data, policy)]
            row[policy] = {"keys": keys, "stale": sum(key not in data["live"] for key in keys) / 10,
                           "ndcg": ndcg(keys, truth)}
        result.append(row)
    print("@@E4 " + json.dumps(result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-stale-index", action="store_true",
                        help="skip refreshing the embedding index after restoring stock")
    args = parser.parse_args()

    from tools.embeddings.verify import jobs, SEMANTIC_PROBES, PostgresSession, wait_bronze
    from tools.trino import scalar

    def sample():
        rc, output = jobs("experiments.e4_fusion", "--measure", *[t for t, _ in SEMANTIC_PROBES])
        if rc:
            raise RuntimeError(output[-1800:])
        return json.loads(next(s[5:] for s in output.splitlines() if s.startswith("@@E4 ")))

    def sync(stamp):
        wait_bronze(stamp)
        subprocess.run([sys.executable, str(ROOT / "mosaic.py"), "dbt", "--", "build", "-s",
                        "+product_catalog"], check=True)
        if scalar("SELECT count(*) FROM iceberg.gold.product_catalog g JOIN "
                  "postgresql.public.inventory i ON g.product_id=i.product_id "
                  "WHERE g.stock_qty IS DISTINCT FROM i.stock_qty"):
            raise RuntimeError("Gold disagrees with live stock")

    pg = PostgresSession()
    idle = sample()
    ids = sorted({int(row["top"]) for row in idle})
    targets = ",".join(map(str, ids))
    rows = pg.query_rows("SELECT product_id, stock_qty, updated_at::text FROM inventory "
                         f"WHERE product_id IN ({targets}) AND stock_qty>0")
    if len(rows) != len(ids):
        raise RuntimeError("refresh index first: top hit already unavailable")
    path = ROOT / "experiments/results/e4_fusion.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as log:
        log.write(json.dumps({"before": rows, "idle": idle}) + "\n")
    clock = "SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS.US\"Z\"')"
    stamp = pg.scalar(clock)
    values = ",".join(f"({int(pid)}, {int(qty)}, '{ts}'::timestamptz)" for pid, qty, ts in rows)
    mutated = False
    restored = None
    try:
        changed_ids = pg.query_rows(
            f"UPDATE inventory i SET stock_qty=0, updated_at='{stamp}' FROM "
            f"(VALUES {values}) AS v(id,qty,ts) WHERE i.product_id=v.id AND "
            "i.stock_qty=v.qty AND i.updated_at=v.ts RETURNING i.product_id")
        mutated = bool(changed_ids)
        if len(changed_ids) != len(ids):
            raise RuntimeError("concurrent source change during E4")
        sync(stamp)
        changed = sample()
    finally:
        if mutated:
            restored = pg.scalar(clock)
            restored_ids = pg.query_rows("UPDATE inventory i SET stock_qty=v.qty, updated_at=v.ts FROM "
                                         f"(VALUES {values}) AS v(id,qty,ts) WHERE i.product_id=v.id AND "
                                         f"i.stock_qty=0 AND i.updated_at='{stamp}' RETURNING i.product_id")
            if len(restored_ids) != len(changed_ids):
                raise RuntimeError("concurrent change, inspect the E4 ledger before retrying")
            sync(restored)
            if not args.keep_stale_index:
                subprocess.run([sys.executable, str(ROOT / "mosaic.py"), "embed", "refresh"],
                               check=True)
    with path.open("a", encoding="utf-8") as log:
        log.write(json.dumps({"stockout": changed, "restored_at": restored}) + "\n")
    report = ["# E4 · Controlled stockouts with an SLA grace period", "", f"UTC {stamp}. Three queries, top ANN keys {ids}.",
              "One shared pool per query. Live stock determines eligibility and SQL rank.",
              "Oracle uses exact cosine over unchanged text vectors with live eligibility.",
              "Linear relevance 10 to 1 by oracle rank. Means over three queries, one trial.",
              "", "| Scenario | Policy | Stale-hit@10 | nDCG@10 |", "|---|---|---:|---:|"]
    for label, group in [("idle", idle), ("stockout", changed)]:
        for policy in POLICIES:
            stale, score = [sum(r[policy][m] for r in group)/len(group) for m in ("stale", "ndcg")]
            report.append(f"| {label} | {policy} | {stale:.4f} | {score:.4f} |")
    print("\n".join(report))
    (ROOT / "experiments/results/e4_grace_report.md").write_text("\n".join(report)+"\n", encoding="utf8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--measure"]:
        measure(sys.argv[2:])
    else:
        main()
