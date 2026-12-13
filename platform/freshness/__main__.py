"""Store one consistent observation and its history in a single transaction."""
import argparse
import datetime as dt
import json

from mosaic_platform.runtime import db
from mosaic_platform.spec import retrieval_spec as specs
from . import collect_cdc, collect_table, collect_vector
from .register import DOMAINS_DIR, PLATFORM_DATASETS

UTC = dt.timezone.utc


def state(event, proof, sla, now):
    if proof is None or not sla:
        return "unproven"
    if (now - proof).total_seconds() > sla:
        return "stalled"
    return "fresh" if event and (now - event).total_seconds() <= sla else "idle"


def record(conn, ds, event, proof, anchor, position, detail):
    now = dt.datetime.now(UTC)
    def lag(t):
        return (now - t).total_seconds() if t else None

    values = (ds.id, event, now, lag(event), proof, lag(proof), anchor, position,
              json.dumps(detail, default=str))
    cols = ("dataset_id, watermark_ts, observed_at, lag_seconds, complete_through, "
            "complete_lag_seconds, anchor_ts, source_position, detail")
    args = ", ".join(["%s"] * len(values))
    updates = ", ".join(f"{k}=excluded.{k}" for k in cols.split(", ")[1:])
    conn.execute(f"INSERT INTO platform.watermarks ({cols}, collector) VALUES ({args}, %s) "
                 f"ON CONFLICT(dataset_id) DO UPDATE SET {updates}, collector=excluded.collector",
                 (*values, ds.kind))
    conn.execute(f"INSERT INTO platform.watermark_history ({cols}) VALUES ({args})", values)


def history(conn, dataset, anchor, position=None):
    if not anchor:
        return None
    row = conn.execute(
        "SELECT complete_through, source_position FROM platform.watermark_history "
        "WHERE dataset_id=%s AND anchor_ts<=%s ORDER BY anchor_ts DESC, id DESC LIMIT 1",
        (dataset, anchor)).fetchone()
    if not row or (position is not None and row[1] != str(position)):
        return None
    return row[0]


def collect(conn, scope="all"):
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('mosaic.collect'))")
    active = dict(conn.execute("SELECT dataset_id, domain FROM platform.datasets").fetchall())
    specs_by_domain = [specs.load(DOMAINS_DIR, d) for d in sorted(set(active.values()) - {None})]
    tables = {ds.id: ds for spec in specs_by_domain for ds in spec.datasets
              if ds.id in active and ds.kind in ("silver", "gold")}
    bronze, = specs.load_platform_datasets(PLATFORM_DATASETS)
    topics, beats = collect_cdc.topology()
    if bronze.id not in active:
        print("No registered Bronze dataset. Run register after the first refresh.")
        return
    if scope in ("all", "table"):
        collect_table.collect(conn, tables, bronze, topics, beats, record, history)
    if scope in ("all", "vector"):
        for spec in specs_by_domain:
            for ix in spec.embeddings:
                if ix.target.id in active:
                    collect_vector.collect(conn, ix, record, history)
    if scope in ("all", "cdc"):
        event, proofs = collect_cdc.read(bronze, topics, beats)
        record(conn, bronze, event, collect_cdc.minimum(proofs.values()), dt.datetime.now(UTC),
               None, {"proof": proofs, "offsets": collect_cdc.offsets(proofs)})


def report(conn):
    rows = conn.execute(
        "SELECT d.dataset_id, w.watermark_ts, w.complete_through, d.freshness_sla_seconds, "
        "w.detail, w.observed_at FROM platform.datasets d LEFT JOIN platform.watermarks w USING(dataset_id) "
        "ORDER BY d.dataset_id").fetchall()
    now = dt.datetime.now(UTC)
    return [dict(dataset=name, state=state(event, proof, sla, now), watermark_ts=event,
                 complete_through=proof, sla=sla, detail=detail, observed_at=observed,
                 complete_lag_seconds=(now - proof).total_seconds() if proof else None)
            for name, event, proof, sla, detail, observed in rows]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scope", choices=["cdc", "table", "vector", "all", "show"])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    with db.pg(db.PLATFORM_DB) as conn:
        if args.scope != "show":
            collect(conn, args.scope)
        rows = report(conn)
    if args.json:
        print(json.dumps(rows, default=str))
    else:
        print(f"{'dataset':48} {'state':10} {'event (UTC)':26} complete through (UTC)")
        def stamp(t):
            return t.astimezone(UTC).isoformat(timespec="seconds") if t else "-"
        for r in rows:
            print(f"{r['dataset']:48} {r['state']:10} {stamp(r['watermark_ts']):26} "
                  f"{stamp(r['complete_through'])}")


if __name__ == "__main__":
    main()
