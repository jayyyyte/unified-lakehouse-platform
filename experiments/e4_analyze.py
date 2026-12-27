"""Score every fusion policy on recorded E4 pools and write the report.

Each scenario comes from the latest finished run that recorded it.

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
from experiments.e4_adapter import load_wording

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments/results"
K, DEPTH, LIMIT = 60, 50, 10            # k and depth of pools recorded before they carried their own
POLICIES = ("rrf", "post_filter", "gr1_eq52", "v1", "v2", "freshness_weighted", "rrf_narrow", "fw_narrow")
NARROW = {"rrf_narrow": "rrf", "fw_narrow": "freshness_weighted"}     # the formula each one feeds
SCENARIOS = ("S0", "S1", "S2", "S3", "S4", "S5-before", "S5-after", "S6", "S7", "S8", "S9")
GOLD_BEHIND = ("S1", "S5-before")         # scenarios in which Gold and the source disagree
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
    # Pools of 2026-12-22 have no third element: the hash did not exist yet, and no scenario of that
    # protocol touched any text, so "not changed" is what it would have said.
    row["facts"] = {int(key): (ok, _ts(ts), rest[0] if rest else False)
                    for key, (ok, ts, *rest) in row["facts"].items()}
    if row.get("values") is not None:
        row["values"] = {int(key): value for key, value in row["values"].items()}
    row["proofs"] = {name: _ts(ts) for name, ts in row["proofs"].items()}
    row["now"], row["live_set"] = _ts(row["now"]), set(row["live"])
    return row


def settings(row):
    """k, depth, alpha and beta of the domain's retrieval.yaml when the pool was recorded."""
    cfg = row.get("fusion") or {}
    weights = cfg.get("weights") or {}
    return cfg.get("rrf_k", K), cfg.get("depth", DEPTH), float(weights.get("sql", 1.0)), float(weights.get("ann", 1.0))


def narrowed(row, size=None):
    """The SQL channel's order over the index hits it still calls eligible (STATUS finding 30).
    `size` keeps only the first hits as candidates; the index channel itself is not shortened.

    Pools recorded before 2026-12-25 have no values. Where Gold agreed with the source, the
    complete live order is the same order; elsewhere it cannot be rebuilt and the answer is None.
    """
    keys = [key for key, _ in row["ann"][:size] if row["facts"].get(key, (False,))[0]]
    values = row.get("values")
    if values is not None:
        return sorted(keys, key=lambda key: (values[key] is None, -(values[key] or 0), key))
    if row["scenario"] in GOLD_BEHIND:
        return None
    place = {key: i for i, key in enumerate(row["live"])}
    return sorted(keys, key=place.__getitem__)


def ranking(row, policy, shift=0, kind="exponential", alpha=None, beta=None, size=None):
    """Top keys of one policy on one pool, `shift` seconds after it was recorded.
    None when an old pool lacks what the policy needs."""
    k, depth, own_alpha, own_beta = settings(row)
    alpha, beta = own_alpha if alpha is None else alpha, own_beta if beta is None else beta
    keys = narrowed(row, size) if policy in NARROW else row["sql"]
    if keys is None:
        return None
    sql = [(key, None) for key in keys]
    ages = {c: max(0.0, (row["now"] - row["proofs"][c]).total_seconds() + shift) / row["slas"][c]
            if row["proofs"][c] else None for c in ("sql", "ann")}
    timed = {key: fact[:2] for key, fact in row["facts"].items()}
    if policy == "gr1_eq52":
        hits = fusion_history.gr1_eq52(sql, row["ann"], ages, k=k, limit=LIMIT, kind=kind)
    elif policy == "v1":
        hits = fusion_history.v1(sql, row["ann"], timed, ages, policy="freshness_weighted", kind=kind,
                                 k=k, limit=LIMIT, ann_sla=row["slas"]["ann"])
    elif policy == "v2":
        hits = fusion_history.v2(sql, row["ann"], timed, row["proofs"], row["slas"], k=k, depth=depth, limit=LIMIT)
    else:
        policy = NARROW.get(policy, policy)
        channel = [fusion.Channel(rows, row["proofs"][c], row["slas"][c], w)
                   for c, rows, w in (("sql", sql, alpha), ("ann", row["ann"], beta))]
        hits = fusion.fuse(*channel, row["facts"], policy=policy, k=k, depth=depth, limit=LIMIT, kind=kind,
                           live=row["live_set"])
    return [hit["key"] for hit in hits]


def reembedded(row, refreshed):
    """Emulates embedding changed texts at query time: the same hits, in the order the refreshed index
    gives them. Nothing in the platform does this; it shows what the attenuation leaves on the table."""
    place = {key: i for i, key in enumerate(refreshed["exact"])}
    ann = sorted(row["ann"], key=lambda hit: place.get(hit[0], len(place)))
    facts = {key: (ok, ts, False) for key, (ok, ts, _) in row["facts"].items()}
    return ranking(dict(row, ann=ann, facts=facts), "freshness_weighted")


def oracle(row):
    k, depth, *_ = settings(row)
    ann = [(key, None) for key in row["exact"] if key in row["live_set"]][:depth]
    hits = fusion.fuse(fusion.Channel([(key, None) for key in row["live"][:depth]]), fusion.Channel(ann),
                       policy="rrf", k=k, depth=depth, limit=LIMIT)
    return [hit["key"] for hit in hits]


def _dcg(gains):
    return sum(g / math.log2(i + 2) for i, g in enumerate(gains))


def ndcg(keys, truth, k=LIMIT):
    """Agreement with a reference order: linear gain k..1 by reference rank."""
    gain = {key: k - i for i, key in enumerate(truth[:k])}
    return _dcg([gain.get(key, 0) for key in keys[:k]]) / _dcg(sorted(gain.values(), reverse=True)) if gain else 0.0


def ndcg_label(keys, relevant, k=LIMIT):
    """Binary relevance from the corpus: the right label and eligible at the source."""
    ideal = _dcg([1] * min(k, len(relevant)))
    return _dcg([key in relevant for key in keys[:k]]) / ideal if ideal else 0.0


def stale_share(keys, live):
    """Of the ten slots, so an answer that is short is not made to look worse, or better, by its length."""
    return sum(key not in live for key in keys) / LIMIT


def twin_outcomes(row, keys, twins):
    """For each index hit that is no longer eligible while its near-duplicate still is, and is a hit
    too: (the ineligible one is absent from the answer, the eligible one is in it)."""
    hits = {key for key, _ in row["ann"]}
    return [(key not in keys, twins[key] in keys) for key in sorted(hits - row["live_set"])
            if twins.get(key) in hits & row["live_set"]]


def twin_cases(pools, policy, twins):
    return [case for row in pools if row["scenario"] in ("S2", "S8", "S9")
            for case in twin_outcomes(row, ranking(row, policy), twins[row["run"]])]


def new_hypotheses(mean, fewest):
    """H9-H12 of ADR 0012. mean: (scenario, policy, metric) -> value; fewest: (scenario, policy) -> size.
    `ok` is None when the scenario was not run on this domain."""
    fw, narrow = "freshness_weighted", "rrf_narrow"

    def judge(name, keys, test, text):
        values = [mean.get(key) for key in keys]
        if any(v is None for v in values):
            return name, None, "the domain has no such scenario"
        return name, bool(test(*values)), text + ", ".join(f"{p} {v:.3f}" for (_, p, _), v in zip(keys, values))
    shortest = fewest.get(("S9", fw))
    h12 = judge("H12", [("S9", fw, "stale")], lambda a: a == 0 and shortest == LIMIT, "S9 stale-hit: ")
    return [judge("H9", [("S2", narrow, "stale"), ("S2", fw, "stale")], lambda a, b: a == b == 0, "S2 stale-hit: "),
            judge("H10", [("S7", fw, "wrong"), ("S7", narrow, "wrong")], lambda a, b: a < b, "S7 wrong content@10: "),
            judge("H11", [("S8", "rrf", "stale"), ("S8", fw, "stale")], lambda a, b: a > 0 == b, "S8 stale-hit: "),
            h12 if h12[1] is None else (*h12[:2], f"{h12[2]}; fewest results {shortest}")]


def report_path(domain):
    return RESULTS / ("e4_evidence_report.md" if domain == "ecommerce" else f"e4_evidence_report_{domain}.md")


def _rows(path, domain, query_set):
    """The lines of one domain and query set. Lines written before ADR 0012 name no domain, and before
    ADR 0013 no set: there was only one."""
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as lines:
        return [row for row in map(json.loads, lines) if row.get("domain", "ecommerce") == domain
                and row.get("query_set", "main") == query_set]


def load(domain, results=RESULTS, query_set="main"):
    events = _rows(results / "e4_runs.jsonl", domain, query_set)
    finished = [e["run"] for e in events if e["event"] == "finished"]
    if not finished:
        sys.exit(f"no finished E4 run of domain '{domain}' with the '{query_set}' queries in the ledger")
    pools = [row for row in _rows(results / "e4_pools.jsonl", domain, query_set) if row["run"] in finished]
    source = {}                                     # scenario -> the latest finished run that has it
    for row in pools:
        source[row["scenario"]] = max(row["run"], source.get(row["scenario"], row["run"]), key=finished.index)
    # S0 of every run in use stays: it is the reference of that run's S4.
    pools = [parse(row) for row in pools if source[row["scenario"]] == row["run"]
             or row["scenario"] == "S0" and row["run"] in source.values()]
    return source, events, pools


def bootstrap(by_query, draws=4000):
    """Mean and 95% interval, resampling whole queries so repeats are not counted as independent."""
    means = [statistics.fmean(v) for v in by_query.values()]
    rng, n = random.Random(5), len(means)
    samples = sorted(statistics.fmean(rng.choices(means, k=n)) for _ in range(draws))
    return statistics.fmean(means), samples[int(.025 * draws)], samples[int(.975 * draws)]


def cell(stat):
    if stat is None:
        return "-"
    return f"{stat[0]:.3f} [{stat[1]:.3f}, {stat[2]:.3f}]"


class Scorer:
    """Scores answers on loaded pools against the live truth, the corpus labels and a reference order."""

    def __init__(self, events, pools):
        self.leaves = {e["run"]: {int(key): leaf for key, leaf in e["leaves"].items()}
                       for e in events if e["event"] == "start"}
        self.rewritten = {(e["run"], e["trial"]): {int(key): leaf for key, leaf in e["leaves"].items()}
                          for e in events if e["event"] == "S7"}
        self.at = {(r["run"], r["scenario"], r["trial"], r["text"]): r for r in pools}

    def reference(self, row):
        """The pool whose fresh ranking is the target. Where the index could not know an entity (S4) or
        its text (S6, S7), the target is the state in which it did."""
        name = {"S4": "S0", "S6": "S6-refreshed", "S7": "S7-refreshed"}.get(row["scenario"], row["scenario"])
        return self.at[row["run"], name, row["trial"], row["text"]]

    def score(self, row, keys):
        moved = self.rewritten.get((row["run"], row["trial"]), {}) if row["scenario"].startswith("S7") else {}
        leaf = {**self.leaves[row["run"]], **moved}
        relevant = {key for key in row["live"] if leaf[key] == row["leaf"]}
        return dict(stale=stale_share(keys, row["live_set"]),
                    wrong=sum(key in moved and moved[key] != row["leaf"] for key in keys) / LIMIT,
                    ndcg=ndcg(keys, oracle(self.reference(row))), label=ndcg_label(keys, relevant), size=len(keys))


def main(domain="ecommerce"):
    source, events, pools = load(domain)
    words = load_wording(domain)
    starts = {e["run"]: e for e in events if e["event"] == "start"}
    scorer = Scorer(events, pools)
    reference, score = scorer.reference, scorer.score
    baseline = [r for r in pools if r["scenario"] == "S0" and r["run"] == source["S0"]]

    table = defaultdict(lambda: defaultdict(list))       # (scenario, policy, metric) -> query -> values
    for row in pools:
        for policy in POLICIES:
            keys = ranking(row, policy)
            if keys is None:
                continue
            for metric, value in score(row, keys).items():
                table[row["scenario"], policy, metric][row["text"]].append(value)
        if row["scenario"] in ("S6", "S7"):
            for metric, value in score(row, reembedded(row, reference(row))).items():
                table[row["scenario"], "re-embed", metric][row["text"]].append(value)
    stats = {key: bootstrap(values) for key, values in table.items() if key[2] != "size"}

    def paired(scenario, metric, a, b):
        return bootstrap({q: [x - y for x, y in zip(table[scenario, a, metric][q], table[scenario, b, metric][q])]
                          for q in table[scenario, a, metric]})

    present = {row["scenario"] for row in pools}
    if not {"S1", "S2", "S3"} <= present:
        sys.exit(f"domain '{domain}' has no complete run yet; run `mosaic.py e4 --domain {domain}` once without --only")
    queries = len({row["text"] for row in pools})
    supported = {name for run in source.values() for name in starts[run].get("supports", ())}
    used = defaultdict(list)
    for name, run in source.items():
        used[run].append(name)
    out = ["# E4 - Fusion policies under controlled staleness", "",
           f"{queries} fixed queries, randomized trials, design and hypotheses fixed beforehand in "
           "[ADR 0011](../../docs/adr/0011-evidence-based-fusion.md) and "
           "[ADR 0012](../../docs/adr/0012-multi-domain-e4.md)."]
    out += [f"Run `{run}` ({starts[run]['at'][:19]} UTC, {starts[run]['trials']} trials): {', '.join(sorted(names))}."
            for run, names in used.items()]
    out += [
           "Every policy is scored on the same recorded candidate pools. Brackets are 95% bootstrap intervals over "
           "queries.", "",
           "- **Stale-hit@10**: share of the ten slots held by an entity the live source calls ineligible.",
           "- **nDCG (oracle)**: agreement with RRF over perfectly fresh data. It measures fidelity, not relevance.",
           f"- **nDCG (label)**: {words['label_metric']} Labels come from the corpus.",
           "- `gr1_eq52` is GR1 Eq. 5.2 as written; `v1` is the formula of 2026-12-15; `v2` is ADR 0011 as of "
           "2026-12-22, which attenuates an entity when any column changed; `freshness_weighted` attenuates it only when the "
           "embedded text changed. `rrf_narrow` is plain RRF whose SQL channel ranks only the index hits that Gold calls eligible. "
           "`fw_narrow` is `freshness_weighted` on that same narrowed channel ([ADR 0013](../../docs/adr/0013-narrowed-evidence-fusion.md)); "
           "here it is exploratory, its hypotheses are judged on new queries only.",
           ""]
    for scenario in SCENARIOS:
        if scenario in ("S8", "S9") and scenario not in supported:
            out += [f"## {scenario}", "", "Not applicable: nothing in this domain corresponds to it (ADR 0012, M8-C2).", ""]
        if scenario not in present or scenario in ("S6", "S7"):
            continue
        out += [f"## {scenario} - {words['titles'][scenario]}", "", "| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |",
                "|---|---:|---:|---:|---:|"]
        for policy in POLICIES:
            sizes = [v for values in table[scenario, policy, "size"].values() for v in values]
            out.append(f"| {policy} | {cell(stats.get((scenario, policy, 'stale')))} | {cell(stats.get((scenario, policy, 'ndcg')))} | "
                       f"{cell(stats.get((scenario, policy, 'label')))} | {min(sizes, default='-')} |")
        out.append("")

    if {"S6", "S7"} <= present:
        out += ["## Text changes (S6, S7)", "",
                words["s7_text"], "",
                "| Policy | S6 nDCG (oracle) | S6 nDCG (label) | S7 nDCG (oracle) | S7 nDCG (label) | S7 wrong content@10 |",
                "|---|---:|---:|---:|---:|---:|"]
        out += [f"| {p} | " + " | ".join(cell(stats[s, p, m]) for s, m in (
                    ("S6", "ndcg"), ("S6", "label"), ("S7", "ndcg"), ("S7", "label"), ("S7", "wrong"))) + " |"
                for p in (*POLICIES, "re-embed")]
        out.append("")

        from experiments.e4_confirm import exploratory
        out += exploratory(events, pools)

    kinds = {row["text"]: row["kind"] for row in pools if row.get("kind")}
    if kinds:
        names = list(dict.fromkeys(kinds.values()))
        out += ["## By kind of query (nDCG by label)", "",
                "| Policy | " + " | ".join(f"{s} {n} ({sum(k == n for k in kinds.values())})" for s in ("S0", "S2") for n in names)
                + " |", "|---|" + "---:|" * (2 * len(names))]
        for policy in POLICIES:
            by = {(s, n): [v for q, vs in table[s, policy, "label"].items() if kinds.get(q) == n for v in vs]
                  for s in ("S0", "S2") for n in names}
            out.append(f"| {policy} | " + " | ".join(f"{statistics.fmean(v):.3f}" if v else "-" for v in by.values()) + " |")
        out.append("")

    twins = {run: {int(a): b for a, b in e.get("pairs", {}).items()} for run, e in starts.items()}
    cases = {policy: twin_cases(pools, policy, twins) for policy in POLICIES}
    if cases["rrf"]:
        out += ["## Near-duplicates (S2, S8, S9)", "",
                f"{len(cases['rrf'])} cases in which an index hit is no longer eligible while its near-duplicate still is and is an "
                "index hit too. An answer should drop the first and may keep the second.", "",
                "| Policy | Ineligible one absent | Eligible one in the top ten |", "|---|---:|---:|"]
        out += [f"| {p} | {statistics.fmean(a for a, _ in c):.0%} | {statistics.fmean(b for _, b in c):.0%} |"
                for p, c in cases.items()]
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
        first = {row["text"]: row for row in s2 if row["trial"] == 0}    # same run: S2 and S2-waited go together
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
    for scenario in SCENARIOS:
        rows = [row for row in pools if row["scenario"] == scenario]
        seen = Counter()
        for row in rows:
            sql = fusion.Channel([], row["proofs"]["sql"], row["slas"]["sql"])
            ann = fusion.Channel([], row["proofs"]["ann"], row["slas"]["ann"])
            seen.update(fusion.verdict(*row["facts"].get(key, (False, None, None)), stamp, sql, ann)
                        for key, stamp in row["ann"])
        if rows:
            out.append(f"| {scenario} | " + " | ".join(
                f"{seen[s] / seen.total():.1%}" for s in ("confirmed", "changed", "refuted", "unchecked")) + " |")

    out += ["", "## Sensitivity to alpha and beta (S0, nDCG by label)", "",
            "Not used to choose anything. Queries are split in two halves so that a choice made on one can be read on the "
            "other. The oracle cannot answer this question: it is RRF with equal weights.", "",
            "| alpha : beta | odd queries | even queries |", "|---|---:|---:|"]
    texts = list(dict.fromkeys(row["text"] for row in pools))
    for alpha, beta in ((1, 0), (2, 1), (1, 1), (1, 2), (1, 4), (0, 1)):
        halves = [statistics.fmean(score(r, ranking(r, "weighted", alpha=alpha, beta=beta))["label"]
                                   for r in baseline if texts.index(r["text"]) % 2 == half) for half in (0, 1)]
        out.append(f"| {alpha} : {beta} | {halves[0]:.3f} | {halves[1]:.3f} |")

    cost = defaultdict(lambda: defaultdict(list))
    last = {e["event"]: e for e in events if e["run"] in starts and any(f["event"] == "finished" and f["run"] == e["run"]
                                                                         for f in events)}
    for row in last["cost"]["rows"]:
        for step, value in row.items():
            if step != "policy":
                cost[row["policy"]][step].append(value)
    reads = last["source_reads"]
    out += ["", "## Cost per query", "",
            f"Run `{last['cost']['run']}`. Milliseconds, interleaved in random order after a warm-up. The last two columns cover one block of "
            f"{reads['queries']} queries per policy: statements that Trino ran against {words['live_relation']}, and scans of "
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
    same = [ranking(r, fw, shift) == ranking(r, "rrf") for r in baseline for _, shift in AGES]
    checks.append(("H1", all(same), f"{sum(same)} of {len(same)} idle rankings equal RRF, at every age"))
    worst = max(grid[name, fw][0] for name, _ in AGES)
    old = {p: max(grid[name, p][0] for name, _ in AGES) for p in ("v1", "gr1_eq52")}
    checks.append(("H2", worst == 0 and min(old.values()) > 0,
                   f"worst stale-hit over all ages: {fw} {worst:.3f}, v1 {old['v1']:.3f}, gr1_eq52 {old['gr1_eq52']:.3f}"))
    s1 = {p: stats["S1", p, "stale"][0] for p in ("rrf", "post_filter", fw)}
    checks.append(("H3", s1[fw] >= s1["rrf"] and s1["post_filter"] == 0,
                   "stale-hit with Gold behind: " + ", ".join(f"{p} {v:.3f}" for p, v in s1.items())))
    d_ndcg, d_stale = paired("S3", "ndcg", "v2", "rrf"), paired("S3", "stale", "v2", "rrf")
    checks.append(("H4", d_ndcg[2] < 0 and d_stale[0] == 0,
                   f"S3, v2 (the formula it was written for) minus rrf: nDCG {cell(d_ndcg)}, stale-hit {d_stale[0]:.3f}"))
    checks.append(("H5", reads["scans"][fw] == 0 == reads["statements"][fw] and reads["statements"]["post_filter"] == reads["queries"],
                   f"source statements over {reads['queries']} queries: "
                   + ", ".join(f"{p} {n}" for p, n in reads["statements"].items())))
    if {"S6", "S7"} <= present:
        wrong = {p: stats["S7", p, "wrong"][0] for p in ("rrf", "post_filter", "v2", fw)}
        loss, gain = paired("S6", "ndcg", fw, "rrf"), paired("S7", "ndcg", fw, "rrf")
        checks.append(("H6", wrong[fw] < min(v for p, v in wrong.items() if p != fw) and gain[1] > 0,
                       "S7 wrong content@10: " + ", ".join(f"{p} {v:.3f}" for p, v in wrong.items())
                       + f"; nDCG {fw} minus rrf {cell(gain)}"))
        checks.append(("H7", loss[2] < 0, f"S6, nDCG {fw} minus rrf {cell(loss)}"))
        gaps = {(s, p): paired(s, "ndcg", "re-embed", p)[0] for s in ("S6", "S7") for p in ("rrf", fw)}
        checks.append(("H8", min(gaps.values()) >= 0,
                       "nDCG of re-embed minus: " + ", ".join(f"{p} in {s} {v:+.3f}" for (s, p), v in gaps.items())))
        if loss[0] < 0 < gain[0]:
            out += ["", "## When the attenuation pays", "",
                    f"It costs {-loss[0]:.3f} nDCG after a harmless edit and gains {gain[0]:.3f} after a replacement, so it helps "
                    f"on average only if more than {-loss[0] / (gain[0] - loss[0]):.0%} of text changes are replacements."]
    checks += new_hypotheses({key: stat[0] for key, stat in stats.items()},
                             {key[:2]: min(v for vs in by_query.values() for v in vs)
                              for key, by_query in table.items() if key[2] == "size" and by_query})
    out += ["", "## Hypotheses", "", "| | Held | Evidence |", "|---|---|---|"]
    out += [f"| {name} | {'not applicable' if ok is None else 'yes' if ok else '**no**'} | {text} |" for name, ok, text in checks]
    out += ["", "## Limits", "",
            words["limits"]]
    text = "\n".join(out) + "\n"
    report_path(domain).write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
