"""Materialise lineage for generated fields and explicit projections verified against dbt."""
import argparse
import json
import re

import yaml

from mosaic_platform.freshness.collect_cdc import topology
from mosaic_platform.freshness.collect_table import TARGET, artifacts
from mosaic_platform.freshness.register import DOMAINS_DIR
from mosaic_platform.runtime import db
from mosaic_platform.spec.retrieval_spec import load
from .guard import check_embedding_inputs


def edges(domain, config):
    topics, _ = topology()
    _, parents, _ = artifacts()
    nodes = json.loads((TARGET / "manifest.json").read_text())["nodes"]
    result, domain_datasets, domain_topics = set(), set(), set()
    for node in nodes.values():
        if node["resource_type"] != "model" or node["schema"] != "silver":
            continue
        raw = node["raw_code"]
        if f"domains/{domain}/" not in raw:
            continue
        match = re.search(r"-- ([\w.]+)\s+<-\s+([\w.]+)", raw)
        if not match:
            raise ValueError(f"missing lineage header in {node['alias']}")
        source, topic = match.groups()
        if topic not in topics:
            raise ValueError(topic)
        silver = "iceberg.silver." + node["alias"]
        domain_datasets.update((source, silver))
        domain_topics.add(topic)
        for col in re.findall(r'\{"name": "(\w+)"', raw):
            bronze = ("iceberg.bronze.cdc_events", f"{topic}.{col}")
            result.add((source, col, *bronze))
            result.add((*bronze, silver, col))
    for dst, fields in config["projections"].items():
        downstream = "iceberg.gold." + dst
        domain_datasets.add(downstream)
        for col, ref in fields.items():
            rel, src = ref.split(".")
            upstream = "iceberg.silver." + rel
            if upstream not in parents.get(downstream, []) or not any(
                    edge[2:] == (upstream, src) for edge in result):
                raise ValueError(f"unknown dependency {ref} -> {dst}.{col}")
            result.add((upstream, src, downstream, col))
    return result, domain_datasets, domain_topics


def roots_of(graph, target):
    """Find all upstream root (dataset, column) nodes feeding target across any hop count."""
    incoming = {}
    for src_ds, src_col, dst_ds, dst_col in graph:
        incoming.setdefault((dst_ds, dst_col), set()).add((src_ds, src_col))
    roots, stack, seen = set(), [target], set()
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        upstream = incoming.get(node)
        if not upstream:
            if node != target:
                roots.add(node)
        else:
            stack.extend(upstream)
    return sorted(roots)


def propagate(conn):
    conn.execute("""
        WITH RECURSIVE flow(ds,col,tag) AS (
            SELECT dataset_id,column_name,tag FROM platform.column_tags WHERE origin='declared'
            UNION
            SELECT l.dst_dataset_id,l.dst_column,f.tag FROM flow f
            JOIN platform.column_lineage l ON (l.src_dataset_id,l.src_column)=(f.ds,f.col)
        )
        INSERT INTO platform.column_tags SELECT ds,col,tag,'propagated' FROM flow
        ON CONFLICT DO NOTHING
    """)


def sync(conn, graph, tags, domain_datasets, domain_topics):
    """Replace one domain's lineage and declared tags, then recompute all propagated tags."""
    ds_list = sorted(domain_datasets)
    prefixes = [t + ".%" for t in sorted(domain_topics)]
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM platform.column_lineage "
            "WHERE src_dataset_id = ANY(%s) OR dst_dataset_id = ANY(%s) "
            "OR (src_dataset_id = 'iceberg.bronze.cdc_events' AND src_column LIKE ANY(%s)) "
            "OR (dst_dataset_id = 'iceberg.bronze.cdc_events' AND dst_column LIKE ANY(%s))",
            (ds_list, ds_list, prefixes, prefixes))
        cur.executemany("INSERT INTO platform.column_lineage VALUES (%s,%s,%s,%s) "
                        "ON CONFLICT DO NOTHING", sorted(graph))
        cur.execute("DELETE FROM platform.column_tags "
                    "WHERE origin = 'declared' AND dataset_id = ANY(%s)", (ds_list,))
        cur.executemany("INSERT INTO platform.column_tags VALUES (%s,%s,%s,'declared') "
                        "ON CONFLICT DO NOTHING", tags)
        cur.execute("DELETE FROM platform.column_tags WHERE origin = 'propagated'")
    propagate(conn)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--domain", required=True)
    args = parser.parse_args()
    spec = load(DOMAINS_DIR, args.domain)
    config = yaml.safe_load((DOMAINS_DIR / args.domain / "tags.yaml").read_text())
    graph, domain_datasets, domain_topics = edges(args.domain, config)
    tags = [(*key.rsplit(".", 1), tag) for key, tag in config["tags"].items()]
    domain_datasets.update(ds.id for ds in spec.datasets)
    domain_datasets.update(ds for ds, _, _ in tags)
    with db.pg(db.PLATFORM_DB) as conn, conn.cursor() as cur:
        sync(conn, graph, tags, domain_datasets, domain_topics)
        for ix in spec.embeddings:
            for field in ix.text:
                roots = roots_of(graph, (ix.source.id, field))
                if not roots:
                    raise RuntimeError(f"no source lineage for {ix.source.id}.{field}")
                with conn.transaction(force_rollback=True):
                    cur.execute("INSERT INTO platform.column_tags VALUES (%s,%s,'sensitive','declared') "
                                "ON CONFLICT DO NOTHING", roots[0])
                    propagate(conn)
                    guard = check_embedding_inputs(conn, ix.source.id, [field])
                    if guard.ok:
                        raise RuntimeError(f"guard missed {field}")
                print(f"{field}: sensitive propagation refused in rolled-back control")
        print(f"{len(graph)} edges, {len(tags)} source tags")


if __name__ == "__main__":
    main()
