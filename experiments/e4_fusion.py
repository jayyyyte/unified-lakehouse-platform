"""E4: which fusion policy returns fewer stale hits, and what does it cost? (ADR 0011, part B)

    python mosaic.py e4                      full protocol, then the report
    python mosaic.py e4 --domain <domain>    the same on another domain (ADR 0012)
    python mosaic.py e4 --trials 1 --quick   one trial, no real-time wait, no load generator
    python mosaic.py e4 --only text          only the text scenarios S6 and S7, and the costs
    python mosaic.py e4 --only extra         only S8 and S9, for a domain that supports them
    python mosaic.py e4 --only text --queries confirm --seed 20261227    new queries for K1-K4 (ADR 0013)
    python mosaic.py e4 --analyze            recompute the report from the recorded pools

The host drives the source and the refreshes. The jobs container only records candidate
pools: both ranked lists, what Gold knows about each index hit, the registry's proofs and
the live truth. Every policy is then scored offline on the same pools (e4_analyze.py), so a
difference between two policies can only come from the formula.

What a change means at the source is the business of domains/<domain>/e4/adapter.py. Needs a
stack with no other writer. Every change is reversed, also on failure, except the S5 traffic
where the domain's adapter says so.
"""
import argparse
import datetime as dt
import json
import random
import secrets
import subprocess
import sys
import time
from pathlib import Path

from collections.abc import Callable
from dataclasses import dataclass

from experiments import source_lock
from experiments.e4_adapter import QUERY_SETS, domains, load_adapter, load_queries

ROOT = Path(__file__).resolve().parents[1]
MARK = "@@E4 "
EXPIRY_LEAD = 240                               # seconds in which S8 must rebuild Gold and the index
COST_POLICIES = ("rrf", "post_filter", "freshness_weighted")


# ------------------------------------------------------------- inside the jobs container
def _spec(domain):
    from mosaic_platform.freshness.register import DOMAINS_DIR
    from mosaic_platform.spec.retrieval_spec import load
    return load(DOMAINS_DIR, domain)


def record_pools(label):
    """Append one pool per query. Nothing is ranked here."""
    from mosaic_platform.retrieval.__main__ import fetch
    spec = _spec(label["domain"])
    with open("/opt/mosaic/results/e4_pools.jsonl", "a", encoding="utf-8") as out:
        queries = load_queries(label["domain"], name=label["query_set"])
        for q in queries:
            d = fetch(spec, q["text"], oracle=True)
            out.write(json.dumps(dict(
                label, text=q["text"], leaf=q["leaf"], kind=q.get("kind"), now=d["now"], proofs=d["proofs"], slas=d["slas"],
                sql=[k for k, _ in d["sql"]], ann=d["ann"], exact=[k for k, _ in d["exact"]], fusion=spec.fusion,
                facts=d["facts"], values=d["values"], live=d["live"]), default=str) + "\n")
    print(f"{MARK}{len(queries)}")


def record_cost(domain, queries, repeats):
    """Wall time per policy, interleaved in random order after a warm-up."""
    from mosaic_platform.retrieval.__main__ import fetch, rank
    spec, rng, rows, queries = _spec(domain), random.Random(11), [], load_queries(domain, name=queries)
    for policy in COST_POLICIES:
        fetch(spec, "warm-up", policy)
    plan = [(p, q["text"]) for p in COST_POLICIES for q in queries for _ in range(repeats)]
    rng.shuffle(plan)
    for policy, text in plan:
        start = time.perf_counter()
        data = fetch(spec, text, policy)
        rank(spec, data, policy)
        rows.append(dict(policy=policy, total=(time.perf_counter() - start) * 1000, **data["timings"]))
    print(MARK + json.dumps(rows))


def run_block(domain, queries, policy):
    """One policy over every query, so that the host can count what it read at the source."""
    from mosaic_platform.retrieval.__main__ import fetch
    spec, queries = _spec(domain), load_queries(domain, name=queries)
    for q in queries:
        fetch(spec, q["text"], policy)
    print(f"{MARK}{len(queries)}")


def proof_ages(domain):
    """Age of what the registry can prove about each channel, in units of that dataset's SLA."""
    from mosaic_platform.freshness.__main__ import report
    from mosaic_platform.runtime import db
    spec = _spec(domain)
    ids = {"sql": spec.channels["sql"]["dataset"], "ann": spec.index(spec.channels["ann"]["index"]).target.id}
    with db.pg(db.PLATFORM_DB) as conn:
        rows = {r["dataset"]: r for r in report(conn)}
    print(MARK + json.dumps({c: rows[i]["complete_lag_seconds"] / rows[i]["sla"]
                             if rows[i]["complete_lag_seconds"] is not None else None for c, i in ids.items()}))


# ------------------------------------------------------------------------------ on the host
def _scans(adapter):
    """How often anything has read the live relation."""
    schema, name = adapter.live_relation.split(".")
    return int(adapter.pg.scalar("SELECT coalesce(seq_scan,0)+coalesce(idx_scan,0) FROM pg_stat_user_tables "
                                 f"WHERE relname='{name}' AND schemaname='{schema}'"))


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


def refresh_gold(adapter, changed=True):
    """Rebuild Gold and insist that it agrees with the source before anything is measured.

    A write can be split across Bronze micro-batches, so one build may see only part of it.
    """
    from tools.trino import scalar
    if changed:
        time.sleep(12)              # one Bronze trigger
    problem = None
    for attempt in range(4):
        try:
            _cli("dbt", "--", "run", "-s", adapter.build)       # the comparison below replaces its tests
        except RuntimeError as exc:                             # e.g. Trino and Nessie disagreeing for a moment
            problem = str(exc)
            print(f"  Gold build {attempt + 1} of 4 failed: {problem}", flush=True)
        else:
            wrong = scalar(adapter.mismatch_sql)
            if not wrong:
                return
            problem = f"Gold still disagrees with the source on {wrong} rows"
        time.sleep(10)
    raise RuntimeError(problem)


def await_watermarks(domain, refresh, note, attempts=10, pause=30):
    """Refresh until both channels are proven within their SLA (STATUS finding 31).

    Right after `up` the connectors have proven nothing new yet: the data is right but its
    watermark is as old as the last stop, and every formula that uses age is measured wrongly.
    """
    for _ in range(attempts):
        refresh()
        ages = _job("--proofs", domain)
        if all(age is not None and age <= 1 for age in ages.values()):
            note(event="watermarks", ages_sla=ages)
            return
        print(f"  watermarks not current yet (age in SLA units: {ages}); waiting {pause} s", flush=True)
        time.sleep(pause)
    raise RuntimeError(f"watermarks did not become current: {ages}")


def close_run(domain, note, seconds):
    """The measurement is complete here. The cycle only leaves the stack fresh, so if it fails the
    command fails, but the recorded run stays usable (`--analyze`)."""
    note(event="finished", seconds=seconds)
    print(f"  protocol finished in {seconds}s", flush=True)
    _cli("cycle", "--domain", domain, "--steps", "dbt,collect,embed")


def refresh_index(domain):
    _cli("embed", "refresh", "--", "--domain", domain)


def _utcnow():
    return dt.datetime.now(dt.timezone.utc)


@dataclass(frozen=True)
class Steps:
    """What S8 and S9 need from the outside, so that their order can be tested without a stack."""
    adapter: object
    pool: Callable                      # pool(scenario)
    note: Callable
    gold: Callable                      # rebuild Gold until it agrees with the source
    index: Callable
    now: Callable = _utcnow
    sleep: Callable = time.sleep


def expiry(do, rng, hits):
    """S8: entities stop being eligible because time passes. No row changes, so no event is sent."""
    chosen, at = sorted({rng.choice(h[:3]) for h in hits}), do.now() + dt.timedelta(seconds=EXPIRY_LEAD)
    do.note(event="S8", expired=chosen, expires_at=at.isoformat())
    try:
        do.adapter.expire(chosen, at)
        do.gold()
        do.index()
        # An index built after the expiry never held them, and every policy would look perfect.
        held = do.adapter.indexed(chosen)
        if do.now() >= at or held != len(chosen):
            raise RuntimeError(f"S8 not measurable: the index holds {held} of {len(chosen)} entities and they expire at "
                               f"{at:%H:%M:%S}, now {do.now():%H:%M:%S}; raise EXPIRY_LEAD")
        do.sleep((at - do.now()).total_seconds() + 5)
        # The source's clock decides, and it is not this one. Recording early would show no stale hit at all.
        for _ in range(24):
            alive = do.adapter.still_eligible(chosen)
            if not alive:
                break
            do.sleep(5)
        else:
            raise RuntimeError(f"S8 not measurable: {alive} of {len(chosen)} entities are still eligible two minutes "
                               "after they should have expired; compare the clocks of host and containers")
        do.pool("S8")
    finally:
        do.adapter.restore()
    do.gold()
    do.index()


def bulk_closure(do, rng, hits):
    """S9: many hits of one query stop being eligible together."""
    try:
        do.note(event="S9", closed=do.adapter.revoke_groups(hits))
        do.gold()
        do.pool("S9")
    finally:
        do.adapter.restore()
    do.gold()
    do.index()


def _last_pools(run, trial, scenario):
    path = ROOT / "experiments/results/e4_pools.jsonl"
    with path.open(encoding="utf-8") as lines:
        rows = [json.loads(line) for line in lines]
    return [r for r in rows if (r["run"], r["trial"], r["scenario"]) == (run, trial, scenario)]


def protocol(domain, run, trials, seed, quick, only, query_set, log):
    src, t0 = load_adapter(domain), time.monotonic()

    def pool(trial, scenario):
        _job("--pool", json.dumps(dict(domain=domain, query_set=query_set, run=run, trial=trial, scenario=scenario)))
        print(f"  [{time.monotonic() - t0:6.0f}s] trial {trial} {scenario} recorded", flush=True)

    def note(**fields):
        log.write(json.dumps(dict(domain=domain, query_set=query_set, run=run, at=dt.datetime.now(dt.timezone.utc).isoformat(), **fields)) + "\n")
        log.flush()

    def measure_cost():
        """Read-only, so it can run while a waiting period passes."""
        note(event="cost", rows=_job("--cost", domain, query_set, "3"))
        from tools.trino import scalar
        scans, statements = {}, {}
        for policy in COST_POLICIES:
            before, since = _scans(src), scalar("SELECT to_iso8601(current_timestamp)")
            _job("--block", domain, query_set, policy)
            time.sleep(12)                          # PostgreSQL reports idle sessions' counters late
            scans[policy] = _scans(src) - before
            statements[policy] = scalar(
                "SELECT count(*) FROM system.runtime.queries WHERE \"user\"='mosaic-jobs' "
                f"AND query LIKE '%postgresql.{src.live_relation}%' "
                f"AND created >= from_iso8601_timestamp('{since}')")
        note(event="source_reads", queries=len(load_queries(domain, name=query_set)), scans=scans, statements=statements)

    def relational(trial, rng, hits):
        """S1-S4: facts move, the text does not."""
        gone = sorted({rng.choice(h[:3]) for h in hits})
        note(event="S1", trial=trial, invalidated=gone)
        src.invalidate(gone)
        pool(trial, "S1")                       # the source knows, Gold does not
        refresh_gold(src)
        pool(trial, "S2")                       # Gold knows, the index does not
        if trial == 0 and not quick:
            resume = time.monotonic() + 330     # past one Gold SLA (300 s) for real
            measure_cost()
            time.sleep(max(0, resume - time.monotonic()))
            pool(trial, "S2-waited")

        src.restore()
        refresh_gold(src)
        refresh_index(domain)
        adjusted = {key: rng.uniform(0.8, 1.2) for h in hits for key in rng.sample(h[:10], 3)}
        note(event="S3", trial=trial, adjusted=adjusted)
        src.adjust(adjusted)
        refresh_gold(src)
        pool(trial, "S3")

        src.restore()
        gone = sorted({rng.choice(h[:3]) for h in hits})
        note(event="S4", trial=trial, revalidated=gone)
        src.invalidate(gone)
        refresh_gold(src)
        refresh_index(domain)                # an index built while they were ineligible
        src.restore()
        refresh_gold(src)
        pool(trial, "S4")
        refresh_index(domain)

    def textual(trial, rng, hits):
        """S6 and S7: the same entities get a harmless edit, then the content of something else.

        Each is recorded against the old vectors and again after a refresh; the second pool is the
        reference order. The index is current when either change is made.
        """
        chosen = sorted({rng.choice(h[:3]) for h in hits})
        note(event="S6", trial=trial, edited=chosen)
        src.edit_text(chosen)
        refresh_gold(src)
        pool(trial, "S6")
        refresh_index(domain)
        pool(trial, "S6-refreshed")

        # The adapter exchanges content between labels, so the collection keeps the same content.
        leaves = src.rewrite(chosen, rng)
        note(event="S7", trial=trial, rewritten=chosen, leaves=leaves)
        refresh_gold(src)
        pool(trial, "S7")
        refresh_index(domain)
        pool(trial, "S7-refreshed")
        src.restore()
        refresh_gold(src)
        refresh_index(domain)

    recovered = src.recover()
    if recovered:
        print(f"  put back {recovered} changes that an interrupted run had left at the source", flush=True)
    revision = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True,
                              text=True).stdout.strip()
    note(event="start", revision=revision, recovered=recovered, trials=trials, seed=seed, quick=quick, only=only, leaves=src.labels(),
         supports=sorted(src.supports), pairs=src.pairs())
    try:
        def refresh():
            refresh_gold(src, changed=bool(recovered))
            refresh_index(domain)
        await_watermarks(domain, refresh, note)
        for trial in range(trials):
            rng = random.Random(f"{seed}-{trial}")
            pool(trial, "S0")
            hits = [[key for key, _ in row["ann"]] for row in _last_pools(run, trial, "S0")]
            if only == "all":
                relational(trial, rng, hits)
            if only != "extra":
                textual(trial, random.Random(f"{seed}-{trial}-text"), hits)
            if only != "text":
                do = Steps(src, lambda name, trial=trial: pool(trial, name), lambda **kw: note(trial=trial, **kw),
                           lambda: refresh_gold(src), lambda: refresh_index(domain))
                for name, step in (("S8", expiry), ("S9", bulk_closure)):
                    if name in src.supports:
                        step(do, random.Random(f"{seed}-{trial}-{name}"), hits)
    finally:
        if src.dirty:
            print("  restoring the source", flush=True)
            src.restore()
    if not quick and only == "all":
        try:
            src.traffic(60)
            pool(0, "S5-before")
            refresh_gold(src)
            pool(0, "S5-after")
        finally:
            if src.dirty:
                src.restore()
                refresh_gold(src)
    if quick or only != "all":
        measure_cost()
    close_run(domain, note, round(time.monotonic() - t0))


def main():
    if sys.argv[1:2] == ["--pool"]:
        return record_pools(json.loads(sys.argv[2]))
    if sys.argv[1:2] == ["--cost"]:
        return record_cost(sys.argv[2], sys.argv[3], int(sys.argv[4]))
    if sys.argv[1:2] == ["--block"]:
        return run_block(sys.argv[2], sys.argv[3], sys.argv[4])
    if sys.argv[1:2] == ["--proofs"]:
        return proof_ages(sys.argv[2])
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--domain", choices=domains(), default="ecommerce")
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--seed", default="20261222")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--only", choices=["all", "text", "extra"], default="all")
    parser.add_argument("--queries", choices=sorted(QUERY_SETS), default="main")
    parser.add_argument("--analyze", action="store_true")
    args = parser.parse_args()
    if args.queries == "confirm" and args.only != "text" and not args.analyze:
        parser.error("the confirmation set is only for --only text (ADR 0013, C2)")
    from experiments import e4_analyze, e4_confirm
    if not args.analyze:
        source_lock.hold("e4")
        with (ROOT / "experiments/results/e4_runs.jsonl").open("a", encoding="utf-8") as log:
            protocol(args.domain, secrets.token_hex(5), args.trials, args.seed, args.quick, args.only, args.queries, log)
    return e4_confirm.main() if args.queries == "confirm" else e4_analyze.main(args.domain)


if __name__ == "__main__":
    sys.exit(main())
