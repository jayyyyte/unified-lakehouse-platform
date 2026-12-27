"""Narrowed candidates combined with freshness evidence: K1-K4 and the decision rule of ADR 0013.

The first query set was already seen when `fw_narrow` was proposed, so on it this module only
describes (`exploratory`, a section of the ordinary report). The hypotheses are judged on the
second set, recorded by `mosaic.py e4 --only text --queries confirm`, and only by the rules that
section D of the ADR fixed beforehand. Host side, standard library only, no database.
"""
import statistics
import sys
from collections import defaultdict

from experiments import e4_analyze as e4
from experiments.e4_adapter import domains

FW, FULL, NARROW, BOTH = "freshness_weighted", "rrf", "rrf_narrow", "fw_narrow"
GRID = (FULL, FW, NARROW, BOTH)
SIZES = (10, 20, 30, 50)
MARGIN = 0.02                               # K4: the largest acceptable loss of label nDCG in S6
REPORT = e4.RESULTS / "e4_confirm_report.md"


def measure(events, pools):
    """(scenario, policy, metric) -> query -> values, for the unchanged state and both text changes."""
    scorer, table = e4.Scorer(events, pools), defaultdict(lambda: defaultdict(list))
    for row in pools:
        if row["scenario"] not in ("S0", "S6", "S7"):
            continue
        target = e4.ranking(scorer.reference(row), NARROW)
        for policy in GRID:
            keys = e4.ranking(row, policy)
            if keys is None or target is None:
                continue
            found = dict(scorer.score(row, keys), narrow=e4.ndcg(keys, target))
            for metric, value in found.items():
                table[row["scenario"], policy, metric][row["text"]].append(value)
    return table


def difference(table, scenario, metric, a, b):
    """Mean and 95% interval of a minus b, paired by query and trial."""
    left, right = table[scenario, a, metric], table[scenario, b, metric]
    return e4.bootstrap({q: [x - y for x, y in zip(left[q], right[q], strict=True)] for q in left})


def differences(table):
    return {"K1": [difference(table, "S7", "wrong", BOTH, NARROW)],
            "K2": [difference(table, "S7", "label", BOTH, NARROW), difference(table, "S7", "label", BOTH, FW)],
            "K3": [difference(table, "S6", "narrow", BOTH, NARROW)],
            "K4": [difference(table, "S6", "label", BOTH, NARROW)]}


def judge(diffs):
    """One domain. An interval that touches 0 refutes K1, K2 and K3."""
    return {"K1": diffs["K1"][0][2] < 0, "K2": all(d[1] > 0 for d in diffs["K2"]),
            "K3": diffs["K3"][0][2] < 0, "K4": diffs["K4"][0][1] >= -MARGIN}


def decide(verdicts):
    """Section D3. verdicts: domain -> {K: bool}. A hypothesis holds only if it holds on every domain."""
    held = {k: all(v[k] for v in verdicts.values()) for k in ("K1", "K2", "K3", "K4")}
    if not held["K1"]:
        return held, "Recommend `rrf_narrow`: once candidates are narrowed, evidence about the text adds nothing proven."
    if held["K2"] and held["K4"]:
        return held, "Adopt `fw_narrow` in the platform and recommend it in the report."
    return held, "Report a trade-off: fewer wrong-content hits, less relevance. Do not adopt it yet."


def _grid(table):
    out = ["| Policy | S0 nDCG (label) | S6 nDCG (label) | S6 nDCG (narrow oracle) | S7 nDCG (label) | S7 wrong content@10 | Fewest results |",
           "|---|---:|---:|---:|---:|---:|---:|"]
    for policy in GRID:
        cells = [e4.cell(e4.bootstrap(table[s, policy, m]) if table[s, policy, m] else None)
                 for s, m in (("S0", "label"), ("S6", "label"), ("S6", "narrow"), ("S7", "label"), ("S7", "wrong"))]
        sizes = [v for s in ("S0", "S6", "S7") for vs in table[s, policy, "size"].values() for v in vs]
        out.append(f"| {policy} | " + " | ".join(cells) + f" | {min(sizes, default='-')} |")
    return out


def _sizes(events, pools):
    """Sensitivity to the number of candidates. Reported, never used to choose it (M9-B2)."""
    scorer = e4.Scorer(events, pools)
    out = ["| Candidates | " + " | ".join(f"{p} {s}" for p in (NARROW, BOTH) for s in ("S6 label", "S7 label", "S7 wrong")) + " |",
           "|---:|" + "---:|" * 6]
    for size in SIZES:
        values = []
        for policy in (NARROW, BOTH):
            for scenario, metric in (("S6", "label"), ("S7", "label"), ("S7", "wrong")):
                values.append(statistics.fmean(scorer.score(row, e4.ranking(row, policy, size=size))[metric]
                                               for row in pools if row["scenario"] == scenario))
        out.append(f"| {size} | " + " | ".join(f"{v:.3f}" for v in values) + " |")
    return out


def exploratory(events, pools):
    """The section of the ordinary report. No verdicts: these queries were seen before (ADR 0013, C1)."""
    table = measure(events, pools)
    if not table["S6", BOTH, "narrow"]:
        return []
    names = {"K1": ["S7 wrong content@10, minus rrf_narrow"],
             "K2": ["S7 nDCG (label), minus rrf_narrow", "S7 nDCG (label), minus freshness_weighted"],
             "K3": ["S6 nDCG (narrow oracle), minus rrf_narrow"], "K4": ["S6 nDCG (label), minus rrf_narrow"]}
    return ["## Narrowed candidates and evidence together (exploratory, ADR 0013)", "",
            "Narrow oracle: `rrf_narrow` on the pool recorded after the index was refreshed. This query set was seen before "
            "the hypotheses were written, so nothing is judged here.", "", *_grid(table), "",
            "| `fw_narrow` | Difference |", "|---|---:|",
            *(f"| {name} | {e4.cell(d)} |" for k, ds in differences(table).items() for name, d in zip(names[k], ds)), "",
            "Number of index hits the SQL channel may rank:", "", *_sizes(events, pools)]


def main():
    verdicts, body = {}, []
    for domain in domains():
        try:
            source, events, pools = e4.load(domain, query_set="confirm")
        except SystemExit:
            print(f"no finished confirmation run of domain '{domain}' yet")
            continue
        start = next(e for e in events if e["event"] == "start" and e["run"] == source["S0"])
        finished = sum(e["event"] == "finished" for e in events)
        table = measure(events, pools)
        diffs = differences(table)
        verdicts[domain] = judge(diffs)
        body += [f"## {domain}", "",
                 f"Run `{start['run']}` ({start['at'][:19]} UTC), commit `{start['revision']}`, seed {start['seed']}, "
                 f"{start['trials']} trials, {len({r['text'] for r in pools})} queries. "
                 f"Finished confirmation runs on this domain: {finished}; the latest is used.", "", *_grid(table), "",
                 "| | Difference | Held here |", "|---|---|---|",
                 *(f"| {k} | {'; '.join(e4.cell(d) for d in ds)} | {'yes' if verdicts[domain][k] else '**no**'} |"
                   for k, ds in diffs.items()), "",
                 "Sensitivity to the number of candidates (not used to choose it):", "", *_sizes(events, pools), ""]
    if not verdicts:
        return 1
    out = ["# E4 confirmation - narrowed candidates with freshness evidence", "",
           "New queries, hypotheses and decision rule fixed beforehand in "
           "[ADR 0013](../../docs/adr/0013-narrowed-evidence-fusion.md), section D. Brackets are 95% bootstrap intervals over "
           "queries; differences are paired.", "",
           "- **K1**: S7 wrong content@10, `fw_narrow` minus `rrf_narrow`, interval below 0.",
           "- **K2**: S7 nDCG (label), `fw_narrow` minus `rrf_narrow`, then minus `freshness_weighted`, both intervals above 0.",
           "- **K3**: S6 nDCG (narrow oracle), `fw_narrow` minus `rrf_narrow`, interval below 0. This one is a cost.",
           f"- **K4**: S6 nDCG (label), `fw_narrow` minus `rrf_narrow`, lower bound at least -{MARGIN}.", "", *body, "## Decision", ""]
    missing = sorted(set(domains()) - set(verdicts))
    if missing:
        out.append(f"None yet: no finished run on {', '.join(missing)}, and every hypothesis must hold on every domain.")
    else:
        held, rule = decide(verdicts)
        out += ["| | " + " | ".join(held) + " |", "|---|" + "---|" * len(held),
                "| Held on every domain | " + " | ".join("yes" if v else "**no**" for v in held.values()) + " |", "", rule]
    text = "\n".join(out) + "\n"
    REPORT.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
