"""Recover dbt execute anchors, including no-op runs. Resolve parents as of each anchor."""
import json
import re
from graphlib import TopologicalSorter
from pathlib import Path

from mosaic_platform.runtime import db
from .collect_cdc import minimum, read

TARGET = Path("/opt/mosaic/dbt-target")


def artifacts():
    def load(name):
        path = TARGET / (name + ".json")
        return json.loads(path.read_text()) if path.exists() else {}
    manifest = load("manifest")
    nodes = manifest.get("nodes", {})
    sources = {uid: f"{s['database']}.{s['schema']}.{s.get('identifier') or s.get('name')}"
               for uid, s in manifest.get("sources", {}).items()}
    models = {uid: f"{n['database']}.{n['schema']}.{n['alias']}"
              for uid, n in nodes.items() if n["resource_type"] == "model"}
    lookup = {**sources, **models}
    starts = {models[r["unique_id"]]: db.parse_ts(t["started_at"])
              for r in load("run_results").get("results", [])
              if r["status"] == "success" and r["unique_id"] in models
              for t in r["timing"] if t["name"] == "execute"}
    parents, topics = {}, {}
    for uid, ds in models.items():
        node = nodes[uid]
        parents[ds] = [lookup.get(p, p) for p in node["depends_on"]["nodes"]]
        match = re.search(r"<-\s+([\w.]+)", node["raw_code"])
        if match:
            topics[ds] = match.group(1)
    return starts, parents, topics


def collect(conn, tables, bronze, topics, beats, record, history):
    starts, parents, source = artifacts()
    graph = {k: [p for p in parents.get(k, []) if p in tables] for k in tables}
    by_anchor = {}

    def observe(key):
        ds = tables[key]
        old = conn.execute("SELECT anchor_ts, watermark_ts, complete_through, source_position, "
                           "detail FROM platform.watermarks WHERE dataset_id=%s", (key,)).fetchone()
        anchor = starts.get(key)
        if old and old[0] and old[2] is not None and (not anchor or old[0] >= anchor):
            record(conn, ds, old[1], old[2], old[0], old[3], old[4])
            return
        cat, schema, table = key.split(".")
        _, snapshots = db.trino(f'SELECT snapshot_id, committed_at FROM {cat}.{schema}.'
                                f'"{table}$snapshots" ORDER BY committed_at DESC LIMIT 1')
        position, committed = snapshots[0] if snapshots else (None, None)
        detail = {"anchor": "execute" if anchor else "commit"}
        anchor = anchor or db.parse_ts(committed)
        event, proof = None, None
        if position is not None:
            _, rows = db.trino(f"SELECT max({ds.row_timestamp_column}) FROM {key} "
                               f"FOR VERSION AS OF {int(position)}")
            event = db.parse_ts(rows[0][0])
        if anchor and ds.kind == "silver":
            name = topics.get(source.get(key))
            detail["connector"] = name
            try:
                if anchor not in by_anchor:
                    by_anchor[anchor] = read(bronze, topics, beats, anchor)[1]
                proofs = by_anchor[anchor]
                proof = proofs.get(name)
            except db.TrinoError as exc:
                if "snapshot" not in str(exc).lower():
                    raise
                detail["missing_snapshot"] = str(exc)
        elif anchor:
            upstream = {p: history(conn, p, anchor) for p in parents.get(key, [])}
            detail["parents"] = upstream
            proof = minimum(upstream.values())
        record(conn, ds, event, proof, anchor, str(position) if position is not None else None, detail)

    sorter = TopologicalSorter(graph)
    sorter.prepare()
    while sorter.is_active():
        for key in sorter.get_ready():
            observe(key)
            sorter.done(key)
