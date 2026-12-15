"""One-shot Iceberg maintenance. Expiration is explicit, never part of a normal cycle."""
import argparse
import datetime as dt
import json
import re
import uuid
from urllib.request import urlopen

from pyspark.sql import SparkSession


def require_main():
    with urlopen("http://nessie:19120/api/v2/trees", timeout=10) as response:
        doc = json.load(response)
    if doc.get("hasMore") or [(r["name"], r["type"]) for r in doc["references"]] != [("main", "BRANCH")]:
        raise RuntimeError("GC requires an unshared, main-only catalog")


def maintain(spark, table, expire=False, trial=False):
    if not re.fullmatch(r"(bronze|silver|gold)\.[a-zA-Z_]\w*", table):
        raise ValueError(table)
    run = spark.sql
    name = "iceberg." + table

    def metrics():
        return [run(f"SELECT count(*) FROM {name}.{kind}").first()[0]
                for kind in ("files", "manifests", "snapshots")]

    def call(proc, extra=""):
        rows = run(f"CALL iceberg.system.{proc}(table => '{table}'{extra})").collect()
        print(table, proc, rows, flush=True)

    before = metrics()
    snap = run(f"SELECT snapshot_id, committed_at FROM {name}.snapshots "
               "ORDER BY committed_at DESC LIMIT 1").first()
    if not snap:
        return
    snap_id, committed_at = snap[0], snap[1]
    if committed_at.tzinfo is None:
        committed_at = committed_at.replace(tzinfo=dt.timezone.utc)
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=0 if trial else 7)
    if expire:
        require_main()
        if not trial and committed_at < cutoff:
            raise RuntimeError("Refresh this table before expiring old snapshots")
    count = run(f"SELECT count(*) FROM {name} VERSION AS OF {snap_id}").first()[0]
    if table.startswith("bronze.") or trial:
        call("rewrite_data_files", ", options => map('min-input-files','2',"
             "'max-concurrent-file-group-rewrites','1')")
    call("rewrite_manifests")
    if expire:
        cutoff_sql = cutoff.strftime("%Y-%m-%d %H:%M:%S.%f")
        run(f"ALTER TABLE {name} SET TBLPROPERTIES ('gc.enabled'='true')")
        try:
            call("expire_snapshots", f", older_than => TIMESTAMP '{cutoff_sql}', retain_last => 2")
        finally:
            run(f"ALTER TABLE {name} SET TBLPROPERTIES ('gc.enabled'='false')")
    after = metrics()
    if trial:
        assert run(f"SELECT count(*) FROM {name}").first()[0] == count
    else:
        assert run(f"SELECT count(*) FROM {name} VERSION AS OF {snap_id}").first()[0] == count
    print(f"{table} files/manifests/snapshots {before} -> {after}, rows={count}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trial", action="store_true")
    parser.add_argument("--expire", action="store_true")
    parser.add_argument("tables", nargs="*")
    args = parser.parse_args()
    spark = SparkSession.builder.appName("mosaic-maintenance").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    try:
        if args.trial:
            require_main()
            table = "bronze.maintenance_trial_" + uuid.uuid4().hex[:12]
            spark.sql(f"CREATE TABLE iceberg.{table} (n int) USING iceberg")
            try:
                for n in range(5):
                    spark.sql(f"INSERT INTO iceberg.{table} VALUES ({n})")
                maintain(spark, table, expire=True, trial=True)
            finally:
                spark.sql(f"DROP TABLE IF EXISTS iceberg.{table}")
        else:
            for table in args.tables:
                maintain(spark, table, args.expire)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
