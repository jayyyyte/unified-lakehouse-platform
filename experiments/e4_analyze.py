"""Score every fusion policy on the pools of the latest E4 run and write the report.

Runs on the host with the standard library only. No database is contacted: a policy is a pure
function of a recorded pool, so the analysis can be repeated and audited later.
"""
import datetime as dt
import importlib.util
import json
import math
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

from experiments import fusion_history

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments/results"
REPORT = RESULTS / "e4_evidence_report.md"
K, DEPTH, LIMIT = 60, 50, 10
POLICIES = ("rrf", "post_filter", "gr1_eq52", "v1", "freshness_weighted")
SCENARIOS = [("S0", "nothing changed"), ("S1", "sold out, Gold not rebuilt yet"),
             ("S2", "sold out, Gold rebuilt"), ("S3", "repriced, still in stock"),
             ("S4", "back in stock, index built before"), ("S5-before", "60 s of traffic, Gold not rebuilt"),
             ("S5-after", "60 s of traffic, Gold rebuilt")]
AGES = [("as measured", 0), ("+4 min", 240), ("+6 min", 360), ("+10 min", 600), ("+30 min", 1800),
        ("+1 h", 3600), ("+1 day", 86400), ("+16 days", 16 * 86400)]

_spec = importlib.util.spec_from_file_location("mosaic_fusion", ROOT / "platform/retrieval/fusion.py")
fusion = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = fusion
_spec.loader.exec_module(fusion)


def _ts(value):
    return dt.datetime.fromisoformat(value) if value else None


def parse(row):
    row["ann"] = [(key, _ts(ts)) for key, ts in row["ann"]]
    row["facts"] = {int(key): (ok, _ts(ts)) for key, (ok, ts) in row["facts"].items()}
    row["proofs"] = {name: _ts(ts) for name, ts in row["proofs"].items()}
    row["now"], row["live_set"] = _ts(row["now"]), set(row["live"])
    return row


def ranking(row, policy, shift=0, kind="exponential", alpha=1.0, beta=1.0, at_floor=False):
    """Top keys of one policy on one pool, `shift` seconds after it was recorded.

    `at_floor` gives every changed entity the least weight it can get, as if the index were very old.
    """
    sql = [(key, None) for key in row["sql"]]
    ages = {c: max(0.0, (row["now"] - row["proofs"][c]).total_seconds() + shift) / row["slas"][c]
            if row["proofs"][c] else None for c in ("sql", "ann")}
    if policy == "gr1_eq52":
        hits = fusion_history.gr1_eq52(sql, row["ann"], ages, k=K, limit=LIMIT, kind=kind)
    elif policy == "v1":
        hits = fusion_history.v1(sql, row["ann"], row["facts"], ages, policy="freshness_weighted", kind=kind,
                                 k=K, limit=LIMIT, ann_sla=row["slas"]["ann"])
    else:
        channel = [fusion.Channel(rows, row["proofs"][c], 1e-6 if at_floor else row["slas"][c], w)
                   for c, rows, w in (("sql", sql, alpha), ("ann", row["ann"], beta))]
        hits = fusion.fuse(*channel, row["facts"], policy=policy, k=K, depth=DEPTH, limit=LIMIT, kind=kind,
                           live=row["live_set"])
    return [hit["key"] for hit in hits]


def oracle(row):
    ann = [(key, None) for key in row["exact"] if key in row["live_set"]][:DEPTH]
    hits = fusion.fuse(fusion.Channel([(key, None) for key in row["live"][:DEPTH]]), fusion.Channel(ann),
                       policy="rrf", k=K, depth=DEPTH, limit=LIMIT)
    return [hit["key"] for hit in hits]


def _dcg(gains):
    return sum(g / math.log2(i + 2) for i, g in enumerate(gains))


def ndcg(keys, truth, k=LIMIT):
    """Agreement with a reference order: linear gain k..1 by reference rank."""
    gain = {key: k - i for i, key in enumerate(truth[:k])}
    return _dcg([gain.get(key, 0) for key in keys[:k]]) / _dcg(sorted(gain.values(), reverse=True)) if gain else 0.0


def ndcg_label(keys, relevant, k=LIMIT):
    """Binary relevance from the corpus: the right leaf category and in stock at the source."""
    ideal = _dcg([1] * min(k, len(relevant)))
    return _dcg([key in relevant for key in keys[:k]]) / ideal if ideal else 0.0


def load():
    with (RESULTS / "e4_runs.jsonl").open(encoding="utf-8") as lines:
        events = [json.loads(line) for line in lines]
    finished = [e["run"] for e in events if e["event"] == "finished"]
    if not finished:
        sys.exit("no finished E4 run in the ledger")
    run = finished[-1]
    events = {(e["event"], e.get("trial")): e for e in events if e["run"] == run}
    with (RESULTS / "e4_pools.jsonl").open(encoding="utf-8") as lines:
        pools = [parse(row) for row in map(json.loads, lines) if row["run"] == run]
    return run, events, pools


def bootstrap(by_query, draws=4000):
    """Mean and 95% interval, resampling whole queries so repeats are not counted as independent."""
    means = [statistics.fmean(v) for v in by_query.values()]
    rng, n = random.Random(5), len(means)
    samples = sorted(statistics.fmean(rng.choices(means, k=n)) for _ in range(draws))
    return statistics.fmean(means), samples[int(.025 * draws)], samples[int(.975 * draws)]


def cell(stat):
    return f"{stat[0]:.3f} [{stat[1]:.3f}, {stat[2]:.3f}]"


def main():
    run, events, pools = load()
    start = events[("start", None)]
    leaves = {int(key): leaf for key, leaf in start["leaves"].items()}
    baseline = {(r["trial"], r["text"]): r for r in pools if r["scenario"] == "S0"}

    def score(row, keys):
        # S4 returns the source to its S0 state, but the index cannot contain what was sold out when
        # it was built. Its reference is therefore the S0 oracle, which had the whole catalogue.
        reference = baseline[row["trial"], row["text"]] if row["scenario"] == "S4" else row
        relevant = {key for key in row["live"] if leaves[key] == row["leaf"]}
        return dict(stale=sum(key not in row["live_set"] for key in keys) / LIMIT,
                    ndcg=ndcg(keys, oracle(reference)), label=ndcg_label(keys, relevant), size=len(keys))

    table = defaultdict(lambda: defaultdict(list))       # (scenario, policy, metric) -> query -> values
    for row in pools:
        for policy in POLICIES:
            for metric, value in score(row, ranking(row, policy)).items():
                table[row["scenario"], policy, metric][row["text"]].append(value)
    stats = {key: bootstrap(values) for key, values in table.items() if key[2] != "size"}

    def paired(scenario, metric, a, b):
        return bootstrap({q: [x - y for x, y in zip(table[scenario, a, metric][q], table[scenario, b, metric][q])]
                          for q in table[scenario, a, metric]})

    present = {row["scenario"] for row in pools}
    trials, queries = start["trials"], len({row["text"] for row in pools})
    out = ["# E4 - Fusion policies under controlled staleness", "",
           f"Run `{run}`, started {start['at'][:19]} UTC. {queries} fixed queries, {trials} randomized trial(s), "
           "design and hypotheses fixed beforehand in [ADR 0011](../../docs/adr/0011-evidence-based-fusion.md).",
           "Every policy is scored on the same recorded candidate pools. Brackets are 95% bootstrap intervals over "
           "queries.", "",
           "- **Stale-hit@10**: share of the ten slots held by an entity the live source calls ineligible.",
           "- **nDCG (oracle)**: agreement with RRF over perfectly fresh data. It measures fidelity, not relevance.",
           "- **nDCG (label)**: right leaf category and in stock at the source. Labels come from the corpus.",
           "- `gr1_eq52` is GR1 Eq. 5.2 as written; `v1` is the formula of 2026-12-15; `freshness_weighted` is ADR 0011.",
           ""]
    for scenario, title in SCENARIOS:
        if scenario not in present:
            continue
        out += [f"## {scenario} - {title}", "", "| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |",
                "|---|---:|---:|---:|---:|"]
        for policy in POLICIES:
            sizes = [v for values in table[scenario, policy, "size"].values() for v in values]
            out.append(f"| {policy} | {cell(stats[scenario, policy, 'stale'])} | {cell(stats[scenario, policy, 'ndcg'])} | "
                       f"{cell(stats[scenario, policy, 'label'])} | {min(sizes)} |")
        out.append("")

    out += ["## Stale-hit@10 as the last refresh recedes (S2)", "",
            "The recorded S2 pools, evaluated later without any refresh. Age enters a formula only through `now`, "
            "so the clock is moved instead of the data. In brackets: share of queries that got no result at all.", "",
            "| Time since recording | " + " | ".join(POLICIES) + " |", "|---|" + "---:|" * len(POLICIES)]
    s2 = [row for row in pools if row["scenario"] == "S2"]

    def at_age(rows, policy, shift, kind="exponential"):
        keys = [(row, ranking(row, policy, shift, kind)) for row in rows]
        return (statistics.fmean(sum(k not in row["live_set"] for k in ks) / LIMIT for row, ks in keys),
                statistics.fmean(not ks for _, ks in keys))
    grid = {(name, policy): at_age(s2, policy, shift) for name, shift in AGES for policy in POLICIES}
    for name, _ in AGES:
        out.append(f"| {name} | " + " | ".join(
            f"{grid[name, p][0]:.3f}" + (f" ({grid[name, p][1]:.0%} empty)" if grid[name, p][1] else "")
            for p in POLICIES) + " |")
    waited = [row for row in pools if row["scenario"] == "S2-waited"]
    if waited:
        first = {row["text"]: row for row in s2 if row["trial"] == 0}
        same = sum(ranking(row, p) == ranking(first[row["text"]], p,
                                              (row["now"] - first[row["text"]]["now"]).total_seconds())
                   for row in waited for p in POLICIES)
        gap = statistics.fmean((row["now"] - first[row["text"]]["now"]).total_seconds() for row in waited)
        out += ["", f"Check of the moved clock: trial 0 was recorded again after really waiting {gap:.0f} s. "
                f"{same} of {len(waited) * len(POLICIES)} rankings equal the ones computed by moving the clock. "
                "Stale-hit@10 on the waited pools: "
                + ", ".join(f"{p} {at_age(waited, p, 0)[0]:.3f}" for p in POLICIES) + "."]

    out += ["", "## What the evidence said about index hits", "",
            "Share of the 50 index hits per query in each state (ADR 0011, M6-A1).", "",
            "| Scenario | confirmed | changed | refuted | unchecked |", "|---|---:|---:|---:|---:|"]
    for scenario, _ in SCENARIOS:
        rows = [row for row in pools if row["scenario"] == scenario]
        seen = Counter()
        for row in rows:
            sql = fusion.Channel([], row["proofs"]["sql"], row["slas"]["sql"])
            ann = fusion.Channel([], row["proofs"]["ann"], row["slas"]["ann"])
            seen.update(fusion.verdict(*row["facts"].get(key, (False, None)), stamp, sql, ann)
                        for key, stamp in row["ann"])
        if rows:
            out.append(f"| {scenario} | " + " | ".join(
                f"{seen[s] / seen.total():.1%}" for s in ("confirmed", "changed", "refuted", "unchecked")) + " |")

    out += ["", "## Decay form (S3 and S5-after, nDCG against the oracle)", "",
            "| Scenario | exponential | linear | step |", "|---|---:|---:|---:|"]
    for scenario in ("S3", "S5-after"):
        rows = [row for row in pools if row["scenario"] == scenario]
        if rows:
            out.append(f"| {scenario} | " + " | ".join(
                f"{statistics.fmean(ndcg(ranking(r, 'freshness_weighted', kind=kind), oracle(r)) for r in rows):.4f}"
                for kind in ("exponential", "linear", "step")) + " |")

    out += ["", "Exploratory, added after S0-S4 had been seen: S3 reprices entities seconds after the refresh, so the "
            "attenuation is close to 1. The last column gives every changed entity the floor weight instead, which is where "
            "an index many SLAs old ends up.", "", "| Scenario | rrf | as measured | every change at the floor |", "|---|---:|---:|---:|"]
    for scenario in ("S3", "S5-after"):
        rows = [row for row in pools if row["scenario"] == scenario]
        if rows:
            cells = [bootstrap({q: [ndcg(ranking(r, p, **extra), oracle(r)) for r in rows if r["text"] == q]
                                for q in {r["text"] for r in rows}})
                     for p, extra in (("rrf", {}), ("freshness_weighted", {}), ("freshness_weighted", {"at_floor": True}))]
            out.append(f"| {scenario} | " + " | ".join(map(cell, cells)) + " |")

    out += ["", "## Sensitivity to alpha and beta (S0, nDCG by label)", "",
            "Not used to choose anything. Queries are split in two halves so that a choice made on one can be read on the "
            "other. The oracle cannot answer this question: it is RRF with equal weights.", "",
            "| alpha : beta | odd queries | even queries |", "|---|---:|---:|"]
    texts = list(dict.fromkeys(row["text"] for row in pools))
    for alpha, beta in ((1, 0), (2, 1), (1, 1), (1, 2), (1, 4), (0, 1)):
        halves = [statistics.fmean(score(r, ranking(r, "weighted", alpha=alpha, beta=beta))["label"]
                                   for r in baseline.values() if texts.index(r["text"]) % 2 == half) for half in (0, 1)]
        out.append(f"| {alpha} : {beta} | {halves[0]:.3f} | {halves[1]:.3f} |")

    cost = defaultdict(lambda: defaultdict(list))
    for row in events[("cost", None)]["rows"]:
        for step, value in row.items():
            if step != "policy":
                cost[row["policy"]][step].append(value)
    reads = events[("source_reads", None)]
    out += ["", "## Cost per query", "",
            "Milliseconds, interleaved in random order after a warm-up. The last two columns cover one block of "
            f"{reads['queries']} queries per policy: statements that Trino ran against the live stock table, and scans of "
            "that table counted by PostgreSQL (an IN list can count once per key).", "",
            "| Policy | p50 total | p95 total | p50 encode | p50 index | p50 Gold | p50 registry | p50 source | Source statements | Source scans |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for policy, steps in cost.items():
        ordered = sorted(steps["total"])
        out.append(f"| {policy} | {statistics.median(ordered):.0f} | {ordered[int(.95 * (len(ordered) - 1))]:.0f} | "
                   + " | ".join(f"{statistics.median(steps[s]):.0f}" if steps[s] else "-"
                                for s in ("encode", "ann", "sql", "registry", "live"))
                   + f" | {reads['statements'][policy]} | {reads['scans'][policy]} |")

    fw, checks = "freshness_weighted", []
    same = [ranking(r, fw, shift) == ranking(r, "rrf") for r in baseline.values() for _, shift in AGES]
    checks.append(("H1", all(same), f"{sum(same)} of {len(same)} idle rankings equal RRF, at every age"))
    worst = max(grid[name, fw][0] for name, _ in AGES)
    old = {p: max(grid[name, p][0] for name, _ in AGES) for p in ("v1", "gr1_eq52")}
    checks.append(("H2", worst == 0 and min(old.values()) > 0,
                   f"worst stale-hit over all ages: {fw} {worst:.3f}, v1 {old['v1']:.3f}, gr1_eq52 {old['gr1_eq52']:.3f}"))
    s1 = {p: stats["S1", p, "stale"][0] for p in ("rrf", "post_filter", fw)}
    checks.append(("H3", s1[fw] >= s1["rrf"] and s1["post_filter"] == 0,
                   "stale-hit with Gold behind: " + ", ".join(f"{p} {v:.3f}" for p, v in s1.items())))
    d_ndcg, d_stale = paired("S3", "ndcg", fw, "rrf"), paired("S3", "stale", fw, "rrf")
    checks.append(("H4", d_ndcg[2] < 0 and d_stale[0] == 0,
                   f"S3, {fw} minus rrf: nDCG {cell(d_ndcg)}, stale-hit {d_stale[0]:.3f}"))
    checks.append(("H5", reads["scans"][fw] == 0 == reads["statements"][fw] and reads["statements"]["post_filter"] == reads["queries"],
                   f"source statements over {reads['queries']} queries: "
                   + ", ".join(f"{p} {n}" for p, n in reads["statements"].items())))
    out += ["", "## Hypotheses", "", "| | Held | Evidence |", "|---|---|---|"]
    out += [f"| {name} | {'yes' if ok else '**no**'} | {text} |" for name, ok, text in checks]
    out += ["", "## Limits", "",
            "One machine, the `small` corpus (1,000 entities), synthetic text and one relational score (stock level). "
            "Text never changes, so nothing here measures an embedding that is itself out of date. The vector store "
            "shares a PostgreSQL server with the source, so the timings understate what isolating the source would save."]
    text = "\n".join(out) + "\n"
    REPORT.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
