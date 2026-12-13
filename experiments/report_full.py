"""Summarise the latest complete isolated run, leaving the raw ledgers intact."""
import json
import math
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
FULL = ROOT / ".seed/full"
LEDGERS = FULL / "runtime/experiments/results"


def read(filename):
    return [json.loads(line) for line in (LEDGERS / filename).read_text(encoding="utf8").splitlines()
            if line.strip()]


def chart(rows, path):
    """Draw the measured grid with shared axes and a separate legend."""
    width, height = 840, 430
    left, bottom = 86, 358
    xmax = max(1, math.ceil(max(r["p95_ms"] for r in rows)))
    ymin = min(95, math.floor(min(r["recall"] for r in rows)*20)*5)
    def x(n):
        return left + 520*n/xmax
    def y(n):
        return bottom - 270*(n-ymin)/(100-ymin)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">',
           '<title>Recall at ten versus p95 latency for pgvector HNSW</title>',
           '<rect width="100%" height="100%" fill="#fafbf9"/>',
           '<g font-family="Segoe UI,Arial,sans-serif" font-size="14" fill="#213842">',
           '<text x="35" y="35" font-size="21" font-weight="bold">HNSW recall and latency</text>',
           '<text x="35" y="61">Recall@10 (%)</text>',
           '<text x="344" y="412" text-anchor="middle">p95 latency (ms)</text>']
    for i in range(6):
        v = ymin + i*(100-ymin)/5
        svg.append(f'<path d="M{left} {y(v)}h520" stroke="#d4dedb"/>')
        svg.append(f'<text x="70" y="{y(v)+5}" text-anchor="end">{v:g}</text>')
        svg.append(f'<text x="{x(i*xmax/5)}" y="381" text-anchor="middle">{i*xmax/5:g}</text>')
    svg.append('<text x="640" y="92" font-weight="bold">m / ef_construction</text>')
    pairs = sorted({(r["m"], r["ef_construction"]) for r in rows})
    for i, (m, ef) in enumerate(pairs):
        color = ["#167267", "#be5125", "#355dad", "#884795"][i]
        group = sorted((r for r in rows if (r["m"], r["ef_construction"]) == (m, ef)),
                       key=lambda r: r["ef_search"])
        points = " ".join(f'{x(r["p95_ms"]):.1f},{y(100*r["recall"]):.1f}' for r in group)
        svg.append(f'<polyline points="{points}" stroke="{color}" fill="none" stroke-width="2"/>')
        for r in group:
            svg.append(f'<circle cx="{x(r["p95_ms"])}" cy="{y(100*r["recall"])}" r="4" fill="{color}">'
                       f'<title>ef_search {r["ef_search"]}, {r["p95_ms"]:.2f} ms, '
                       f'{100*r["recall"]:.1f}%</title></circle>')
        svg.append(f'<path d="M640 {119+i*28}h24" stroke="{color}" stroke-width="3"/>'
                   f'<text x="675" y="{124+i*28}">{m} / {ef}</text>')
    svg += ['<text x="640" y="267" font-weight="bold">ef_search</text>',
            '<text x="640" y="292">10, 40, 100, 200</text>', '</g></svg>']
    path.write_text("\n".join(svg), encoding="utf8")


def main():
    manifest = json.loads((FULL / "manifest.json").read_text())
    total = sum(manifest["counts"].values())
    lines = ["# Full corpus · E2 and E3", "",
             f"Generator seed {manifest['seed']}, anchored at {manifest['now']}. "
             f"Seven source tables contain {total:,} rows. No table reaches the GR1 "
             "target of ten million rows. These are single-machine pilot measurements.", ""]
    result = read("e2_lakehouse.jsonl")[-1]
    lines += ["## E2 · Top-N through Trino", "",
              "The same top 100 query ran with the connector's topn_pushdown_enabled flag "
              "on and off. One warm-up per setting preceded five timed runs in alternating "
              "sequence. The runner compared the returned keys and scores on every run. "
              "Rows and bytes are Trino counters. Zero reported bytes cannot establish zero I/O.", "",
              "| Connector | Flag | Median seconds | Rows processed | Reported bytes | TopN in Trino plan |",
              "|---|---|---:|---:|---:|---|"]
    for engine, data in result["pushdown"].items():
        for flag, samples in data["samples"].items():
            seconds = median(s["seconds"] for s in samples)
            rows = median(s["processedRows"] for s in samples)
            size = median(s["processedBytes"] for s in samples)
            topn = any(token in data["plans"][flag] for token in ("TopN[", "TopNPartial["))
            lines.append(f"| {engine} | {flag} | {seconds:.3f} | {rows:,} | {size:,} | {topn} |")
    lines += ["", "## E2 · Iceberg layout", "",
              f"Both copies use {result['rows']:,} rows from snapshot {result['snapshot']}. "
              "Each was optimized and analyzed before the first query. The seven-day window "
              f"starts at {result['cutoff']}. Medians exclude one warm-up. Times include "
              "the client round trip.", "",
              "| Workload | Day × bucket 16 (s) | Month (s) | Daily / monthly |",
              "|---|---:|---:|---:|"]
    for workload, data in result["runs"].items():
        d, m = data["median"]["daily"], data["median"]["monthly"]
        lines.append(f"| {workload} | {d:.3f} | {m:.3f} | {d/m:.2f}× |")
    ledger = read("embedding_events.jsonl")
    sweep = [r for r in ledger if r["event"] == "e3"][-16:]
    refresh = [r for r in ledger if r["event"] == "refresh" and r["outcome"] == "ok"][-1]
    if len({(r["m"], r["ef_construction"], r["ef_search"]) for r in sweep}) != 16:
        raise ValueError("incomplete sweep")
    first = sweep[0]
    full_default = next(r for r in sweep if r["m"] == 16 and r["ef_construction"] == 64)
    pool_index = any("e3_hnsw" in line for line in full_default["pool_plan"])
    exact = first["exact"]
    automatic = "HNSW" if any("_hnsw" in line for line in first["planner"]) else "a sequential scan"
    lines += ["", "## E3 · pgvector", "",
              f"The serving index contains {refresh['rows_embedded']:,} eligible entities from "
              f"{refresh['rows_source']:,} source rows. HNSW construction took "
              f"{refresh['seconds']['hnsw_build']:.2f} seconds. The unforced planner chose "
              f"{automatic} on the first probe. The temporary benchmark pool contains "
              f"{first['rows']:,} vectors, including the remaining entities encoded from "
              "the same pinned Gold snapshot. With m=16 and ef_construction=64, "
              f"the unforced plan on this pool used HNSW = {pool_index}.", "",
              f"Each setting used the same {first['queries']} vectors sampled from the index "
              "and includes self matches. Recall compares the top 10 keys against a forced "
              "exact scan. Timings exclude encoding. Index sizes are relation sizes on disk. "
              "Each build used a temporary table in a rolled-back transaction.", "",
              "![Recall@10 and p95 latency](e3_recall.svg)", "",
              f"Exact p50 / p95 / p99 in milliseconds were {exact['p50_ms']:.2f} / "
              f"{exact['p95_ms']:.2f} / {exact['p99_ms']:.2f}.", "",
              "| m | ef construction | ef search | Build (s) | MiB | Recall@10 | p50 ms | p95 ms | p99 ms |",
              "|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in sweep:
        lines.append(f"| {r['m']} | {r['ef_construction']} | {r['ef_search']} | {r['build_s']:.1f} "
                     f"| {r['index_bytes']/2**20:.1f} | {r['recall']:.4f} | {r['p50_ms']:.2f} "
                     f"| {r['p95_ms']:.2f} | {r['p99_ms']:.2f} |")
    report = ROOT / "experiments/results/e2_e3_full_report.md"
    chart(sweep, report.with_name("e3_recall.svg"))
    report.write_text("\n".join(lines) + "\n", encoding="utf8")
    print(report)


if __name__ == "__main__":
    main()
