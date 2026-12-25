"""E4: which fusion policy returns fewer stale hits, and what does it cost? (ADR 0011, part B)

    python mosaic.py e4                      full protocol, then the report
    python mosaic.py e4 --trials 1 --quick   one trial, no real-time wait, no load generator
    python mosaic.py e4 --only text          only the text scenarios S6 and S7, and the costs
    python mosaic.py e4 --analyze            recompute the report from the recorded pools

The host drives the source and the refreshes. The jobs container only records candidate
pools: both ranked lists, what Gold knows about each index hit, the registry's proofs and
the live truth. Every policy is then scored offline on the same pools (e4_analyze.py), so a
difference between two policies can only come from the formula.

Needs a stack with no other writer. Every change to stock, price and text is reversed, also on
failure; the S5 load-generator phase is not (it is ordinary traffic).
"""
import argparse
import datetime as dt
import json
import random
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "ecommerce"
QUERIES = json.loads(Path(__file__).with_name("e4_queries.json").read_text(encoding="utf-8"))["queries"]
MARK = "@@E4 "
EDIT = " Ships in recyclable packaging."          # S6: true of anything, says nothing about the entity
COST_POLICIES = ("rrf", "post_filter", "freshness_weighted")


# ------------------------------------------------------------- inside the jobs container
def _spec():
    from mosaic_platform.freshness.register import DOMAINS_DIR
    from mosaic_platform.spec.retrieval_spec import load
    return load(DOMAINS_DIR, DOMAIN)


def record_pools(label):
    """Append one pool per query. Nothing is ranked here."""
    from mosaic_platform.retrieval.__main__ import fetch
    spec = _spec()
    with open("/opt/mosaic/results/e4_pools.jsonl", "a", encoding="utf-8") as out:
        for q in QUERIES:
            d = fetch(spec, q["text"], oracle=True)
            out.write(json.dumps(dict(
                label, text=q["text"], leaf=q["leaf"], now=d["now"], proofs=d["proofs"], slas=d["slas"],
                sql=[k for k, _ in d["sql"]], ann=d["ann"], exact=[k for k, _ in d["exact"]],
                facts=d["facts"], live=d["live"]), default=str) + "\n")
    print(f"{MARK}{len(QUERIES)}")


def record_cost(repeats):
    """Wall time per policy, interleaved in random order after a warm-up."""
    from mosaic_platform.retrieval.__main__ import fetch, rank
    spec, rng, rows = _spec(), random.Random(11), []
    for policy in COST_POLICIES:
        fetch(spec, "warm-up", policy)
    plan = [(p, q["text"]) for p in COST_POLICIES for q in QUERIES for _ in range(repeats)]
    rng.shuffle(plan)
    for policy, text in plan:
        start = time.perf_counter()
        data = fetch(spec, text, policy)
        rank(spec, data, policy)
        rows.append(dict(policy=policy, total=(time.perf_counter() - start) * 1000, **data["timings"]))
    print(MARK + json.dumps(rows))


def run_block(policy):
    """One policy over every query, so that the host can count what it read at the source."""
    from mosaic_platform.retrieval.__main__ import fetch
    spec = _spec()
    for q in QUERIES:
        fetch(spec, q["text"], policy)
    print(f"{MARK}{len(QUERIES)}")


# ------------------------------------------------------------------------------ on the host
class Source:
    """Reversible changes to the live source."""

    def __init__(self):
        from tools.dbsession import PostgresSession
        self.pg = PostgresSession()
        self.stock, self.price, self.text = {}, {}, {}

    def set_text(self, values):
        """values: {id: (name, description, category_id)}. Small batches keep the command line short."""
        new = [int(i) for i in values if int(i) not in self.text]
        if new:
            for i, *row, ts in self.pg.query_rows("SELECT id, name, description, category_id, updated_at FROM products "
                                                  f"WHERE id IN ({','.join(map(str, new))})"):
                self.text[int(i)] = (*row, f"'{ts}'::timestamptz")
        self._write_text({i: (*row, "now()") for i, row in values.items()})

    def _write_text(self, values):
        def quote(s):
            return "'" + s.replace("'", "''") + "'"
        items = list(values.items())
        for start in range(0, len(items), 20):
            rows = ",".join(f"({int(i)}, {quote(name)}, {quote(text)}, {int(cat)}, {ts})"
                            for i, (name, text, cat, ts) in items[start:start + 20])
            done = self.pg.query_rows(
                f"UPDATE products t SET name=v.name, description=v.text, category_id=v.cat, updated_at=v.ts "
                f"FROM (VALUES {rows}) AS v(id, name, text, cat, ts) WHERE t.id=v.id RETURNING t.id")
            if len(done) != len(items[start:start + 20]):
                raise RuntimeError(f"products: changed {len(done)} rows of a batch of {len(items[start:start + 20])}")

    def _write(self, table, key, column, values):
        """values: {id: (new value, updated_at expression)}."""
        if not values:
            return
        rows = ",".join(f"({int(i)}, {float(v)}, {ts})" for i, (v, ts) in values.items())
        done = self.pg.query_rows(
            f"UPDATE {table} t SET {column}=v.val, updated_at=v.ts FROM (VALUES {rows}) AS v(id, val, ts) "
            f"WHERE t.{key}=v.id RETURNING t.{key}")
        if len(done) != len(values):
            raise RuntimeError(f"{table}: changed {len(done)} of {len(values)} rows")

    def scans(self):
        """How often anything has read the live stock table."""
        return int(self.pg.scalar("SELECT coalesce(seq_scan,0)+coalesce(idx_scan,0) FROM pg_stat_user_tables "
                                  "WHERE relname='inventory' AND schemaname='public'"))

    def _save(self, store, table, key, column, ids):
        new = [int(i) for i in ids if int(i) not in store]
        if new:
            for i, value, ts in self.pg.query_rows(
                    f"SELECT {key}, {column}, updated_at FROM {table} WHERE {key} IN ({','.join(map(str, new))})"):
                store[int(i)] = (value, f"'{ts}'::timestamptz")

    def set_stock(self, values):
        self._save(self.stock, "inventory", "product_id", "stock_qty", values)
        self._write("inventory", "product_id", "stock_qty", {i: (v, "now()") for i, v in values.items()})

    def scale_price(self, factors):
        self._save(self.price, "products", "id", "price", factors)
        self._write("products", "id", "price",
                    {i: (round(float(self.price[i][0]) * f, 2), "now()") for i, f in factors.items()})

    def restore(self):
        """Put every touched row back, original timestamp included."""
        self._write("inventory", "product_id", "stock_qty", self.stock)
        self._write("products", "id", "price", self.price)
        self._write_text(self.text)
        self.stock, self.price, self.text = {}, {}, {}


def _cli(*args):
    log = ROOT / "logs" / "e4.log"
    log.parent.mkdir(exist_ok=True)
    with log.open("a", encoding="utf-8") as out:
        rc = subprocess.run([sys.executable, str(ROOT / "mosaic.py"), *args], stdout=out, stderr=out).returncode
    if rc:
        raise RuntimeError(f"mosaic.py {' '.join(args)} failed ({rc}); see {log}")


def _job(*args):
    from tools.embeddings.verify import jobs
    rc, output = jobs("experiments.e4_fusion", *args)
    found = [line[len(MARK):] for line in output.splitlines() if line.startswith(MARK)]
    if rc or not found:
        raise RuntimeError(output[-1800:])
    return json.loads(found[-1])


def refresh_gold(changed=True):
    """Rebuild Gold and insist that it agrees with the source before anything is measured.

    A write can be split across Bronze micro-batches, so one build may see only part of it.
    """
    from tools.trino import scalar
    if changed:
        time.sleep(12)              # one Bronze trigger
    for attempt in range(4):
        _cli("dbt", "--", "run", "-s", "+product_catalog")      # the comparison below replaces its tests
        wrong = scalar("SELECT count(*) FROM iceberg.gold.product_catalog g "
                       "JOIN postgresql.public.inventory i ON g.product_id=i.product_id "
                       "JOIN postgresql.public.products p ON p.id=g.product_id "
                       "WHERE g.stock_qty IS DISTINCT FROM i.stock_qty OR g.price IS DISTINCT FROM p.price "
                       "OR g.name IS DISTINCT FROM p.name OR g.description IS DISTINCT FROM p.description "
                       "OR g.category_id IS DISTINCT FROM p.category_id")
        if not wrong:
            return
        time.sleep(10)
    raise RuntimeError(f"Gold still disagrees with the source on {wrong} rows")


def _last_pools(run, trial, scenario):
    path = ROOT / "experiments/results/e4_pools.jsonl"
    with path.open(encoding="utf-8") as lines:
        rows = [json.loads(line) for line in lines]
    return [r for r in rows if (r["run"], r["trial"], r["scenario"]) == (run, trial, scenario)]


def protocol(run, trials, seed, quick, only, log):
    src, t0 = Source(), time.monotonic()

    def pool(trial, scenario):
        _job("--pool", json.dumps(dict(run=run, trial=trial, scenario=scenario)))
        print(f"  [{time.monotonic() - t0:6.0f}s] trial {trial} {scenario} recorded", flush=True)

    def note(**fields):
        log.write(json.dumps(dict(run=run, at=dt.datetime.now(dt.timezone.utc).isoformat(), **fields)) + "\n")
        log.flush()

    def measure_cost():
        """Read-only, so it can run while a waiting period passes."""
        note(event="cost", rows=_job("--cost", "3"))
        from tools.trino import scalar
        scans, statements = {}, {}
        for policy in COST_POLICIES:
            before, since = src.scans(), scalar("SELECT to_iso8601(current_timestamp)")
            _job("--block", policy)
            time.sleep(12)                          # PostgreSQL reports idle sessions' counters late
            scans[policy] = src.scans() - before
            statements[policy] = scalar(
                "SELECT count(*) FROM system.runtime.queries WHERE \"user\"='mosaic-jobs' "
                "AND query LIKE '%postgresql.public.inventory%' "
                f"AND created >= from_iso8601_timestamp('{since}')")
        note(event="source_reads", queries=len(QUERIES), scans=scans, statements=statements)

    def relational(trial, rng, hits):
        """S1-S4: stock and price move, the text does not."""
        sold = sorted({rng.choice(h[:3]) for h in hits})
        note(event="S1", trial=trial, sold_out=sold)
        src.set_stock({key: 0 for key in sold})
        pool(trial, "S1")                       # the source knows, Gold does not
        refresh_gold()
        pool(trial, "S2")                       # Gold knows, the index does not
        if trial == 0 and not quick:
            resume = time.monotonic() + 330     # past one Gold SLA (300 s) for real
            measure_cost()
            time.sleep(max(0, resume - time.monotonic()))
            pool(trial, "S2-waited")

        src.restore()
        refresh_gold()
        _cli("embed", "refresh")
        repriced = {key: rng.uniform(0.8, 1.2) for h in hits for key in rng.sample(h[:10], 3)}
        note(event="S3", trial=trial, repriced=repriced)
        src.scale_price(repriced)
        refresh_gold()
        pool(trial, "S3")

        src.restore()
        gone = sorted({rng.choice(h[:3]) for h in hits})
        note(event="S4", trial=trial, restocked=gone)
        src.set_stock({key: 0 for key in gone})
        refresh_gold()
        _cli("embed", "refresh")                # an index built while they were sold out
        src.restore()
        refresh_gold()
        pool(trial, "S4")
        _cli("embed", "refresh")

    def textual(trial, rng, hits):
        """S6 and S7: the same entities get a harmless edit, then the content of something else.

        Each is recorded against the old vectors and again after a refresh; the second pool is the
        reference order. The index is current when either change is made.
        """
        chosen = sorted({rng.choice(h[:3]) for h in hits})
        rows = {int(i): (name, text, int(cat)) for i, name, text, cat in
                src.pg.query_rows("SELECT id, name, description, category_id FROM products")}
        note(event="S6", trial=trial, edited=chosen)
        src.set_text({i: (rows[i][0], rows[i][1] + EDIT, rows[i][2]) for i in chosen})
        refresh_gold()
        pool(trial, "S6")
        _cli("embed", "refresh")
        pool(trial, "S6-refreshed")

        # Exchange name, description and category with an entity of another category, so the
        # catalogue as a whole keeps the same content.
        free = sorted(set(rows) - set(chosen))
        rng.shuffle(free)
        swapped = {}
        for i in chosen:
            j = next(j for j in free if j not in swapped and rows[j][2] != rows[i][2])
            swapped[i], swapped[j] = rows[j], rows[i]
        names = dict(src.pg.query_rows("SELECT id, name FROM categories"))
        note(event="S7", trial=trial, rewritten=chosen, leaves={i: names[str(row[2])] for i, row in swapped.items()})
        src.set_text(swapped)
        refresh_gold()
        pool(trial, "S7")
        _cli("embed", "refresh")
        pool(trial, "S7-refreshed")
        src.restore()
        refresh_gold()
        _cli("embed", "refresh")

    leaves = src.pg.query_rows("SELECT p.id, c.name FROM products p JOIN categories c ON c.id=p.category_id")
    note(event="start", trials=trials, seed=seed, quick=quick, only=only, leaves={int(i): name for i, name in leaves})
    try:
        refresh_gold(changed=False)
        _cli("embed", "refresh")
        for trial in range(trials):
            rng = random.Random(f"{seed}-{trial}")
            pool(trial, "S0")
            hits = [[key for key, _ in row["ann"]] for row in _last_pools(run, trial, "S0")]
            if only != "text":
                relational(trial, rng, hits)
            textual(trial, random.Random(f"{seed}-{trial}-text"), hits)
    finally:
        if src.stock or src.price or src.text:
            print("  restoring the source", flush=True)
            src.restore()
    if not quick and only != "text":
        subprocess.run([sys.executable, "-m", "tools.loadgen.run", "start", "--rate", "25", "--duration", "60"],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        pool(0, "S5-before")
        refresh_gold()
        pool(0, "S5-after")
    if quick or only == "text":
        measure_cost()
    _cli("cycle", "--steps", "dbt,collect,embed")
    note(event="finished", seconds=round(time.monotonic() - t0))
    print(f"  protocol finished in {time.monotonic() - t0:.0f}s", flush=True)


def main():
    if sys.argv[1:2] == ["--pool"]:
        return record_pools(json.loads(sys.argv[2]))
    if sys.argv[1:2] == ["--cost"]:
        return record_cost(int(sys.argv[2]))
    if sys.argv[1:2] == ["--block"]:
        return run_block(sys.argv[2])
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--seed", default="20261222")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--only", choices=["all", "text"], default="all")
    parser.add_argument("--analyze", action="store_true")
    args = parser.parse_args()
    from experiments import e4_analyze
    if not args.analyze:
        with (ROOT / "experiments/results/e4_runs.jsonl").open("a", encoding="utf-8") as log:
            protocol(uuid.uuid4().hex[:10], args.trials, args.seed, args.quick, args.only, log)
    return e4_analyze.main()


if __name__ == "__main__":
    sys.exit(main())
