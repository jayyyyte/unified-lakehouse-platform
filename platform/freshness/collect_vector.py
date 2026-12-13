"""Bind a published index to the exact source snapshot in its refresh ledger."""
import json

from embeddings.ledger import FILE
from mosaic_platform.runtime import db


def before_rewrites(rows, pin):
    """Only Iceberg replace operations preserve logical rows by contract."""
    chain = {str(snapshot): (parent, op) for snapshot, parent, op in rows}
    key, seen = str(pin), set()
    while key in chain and key not in seen:
        seen.add(key)
        parent, op = chain[key]
        if op != "replace" or parent is None:
            break
        yield parent
        key = str(parent)


def collect(conn, ix, record, history):
    with db.pg(ix.target.database) as target:
        event, built = target.execute(
            f"SELECT max(refreshed_at), max(embedded_at) FROM {ix.target.table}").fetchone()
    pin, position = None, None
    if built and FILE.exists():
        with FILE.open() as stream:
            for line in stream:
                row = json.loads(line)
                if (row.get("target") == ix.target.id and row.get("outcome") == "ok"
                        and db.parse_ts(row.get("embedded_at")) == built):
                    pin = db.parse_ts(row.get("pinned_at") or row.get("source_snapshot_committed_at"))
                    position = row.get("source_snapshot_id")
    proof = history(conn, ix.source.id, pin, position) if position is not None else None
    matched = position if proof is not None else None
    if pin and position is not None and proof is None and ix.source.id.startswith("iceberg."):
        catalog, schema, table = ix.source.id.split(".")
        _, versions = db.trino(f'SELECT snapshot_id, parent_id, operation FROM '
                               f'{catalog}.{schema}."{table}$snapshots"')
        for parent in before_rewrites(versions, position):
            proof = history(conn, ix.source.id, pin, parent)
            if proof is not None:
                matched = parent
                break
    record(conn, ix.target, event, proof, pin, str(position) if position is not None else None,
           {"source": ix.source.id, "embedded_at": built, "pinned_at": pin,
            "proof_snapshot_id": matched})
