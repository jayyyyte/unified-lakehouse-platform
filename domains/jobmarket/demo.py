"""Opt-in synthetic second domain. Run from the repository via mosaic.py test-domain."""
import json
from pathlib import Path
import subprocess
import sys
import time

from mosaic import compose, _compose_cmd, docker_env
from tools.dbsession import PostgresSession
from tools.embeddings.verify import jobs
from tools.trino import scalar

HERE = Path(__file__).parent
NAME = HERE.name
TEXT = "Data engineer Python Spark Kafka pipelines"


def cli(*args):
    subprocess.run([sys.executable, "mosaic.py", *args], check=True)


def wait_for(sql):
    for _ in range(50):
        if scalar(sql):
            return
        time.sleep(4)
    raise RuntimeError(sql)


def compare(policy):
    rc, out = jobs("mosaic_platform.retrieval", "--domain", NAME, "--text", TEXT,
                   "--policy", policy, "--k", "3")
    if rc:
        raise RuntimeError(out[-1400:])
    return [hit["key"] for hit in json.loads(out.splitlines()[0])]


def main():
    source = PostgresSession()
    template = HERE / "connectors/postgres-cdc.json.in"
    path = template.with_suffix("")
    if path.exists() and path.read_bytes() != template.read_bytes():
        raise RuntimeError("Local connector differs from template")
    subprocess.run(_compose_cmd() + ["exec", "-T", "postgres", "psql", "-U", "cdc",
                                     "-d", source.database, "-v", "ON_ERROR_STOP=1"],
                   input=(HERE / "ddl/postgres.sql").read_bytes(), check=True, env=docker_env())
    if not path.exists():
        with path.open("xb") as fh:
            fh.write(template.read_bytes())
    cli("connectors", "--domain", NAME)
    if compose("restart", "-t", "60", "spark"):
        raise RuntimeError("Spark restart failed")
    wait_for("SELECT count(distinct topic)=6 FROM iceberg.bronze.cdc_events "
             "WHERE topic LIKE 'mosaic.jobs.jobmarket.%'")
    cli("dbt", "--", "build", "-s", "silver__companies", "silver__candidates",
        "silver__job_postings", "silver__applications", "silver__job_status_events", "open_roles")
    cli("tags", "--domain", NAME)
    cli("embed", "refresh", "--", "--domain", NAME)
    cli("register", "--domain", NAME)
    cli("collect")

    def change(opened):
        target = "true" if opened else "false"
        since = source.scalar("SELECT extract(epoch FROM now())")
        source.query(f"UPDATE jobmarket.job_postings SET is_open={target} WHERE id=1")
        wait_for("SELECT count(*)>0 FROM iceberg.bronze.cdc_events WHERE "
                 "topic='mosaic.jobs.jobmarket.job_postings' AND op='u' "
                 f"AND to_unixtime(_src_ts)>={float(since)-0.01}")
        cli("dbt", "--", "build", "-s", "+open_roles")

    assert source.scalar("SELECT is_open FROM jobmarket.job_postings WHERE id=1") == "t"
    assert compare("rrf")[0] == 1
    try:
        change(False)
        rc, out = jobs("embeddings", "query", "--domain", NAME, "--text", TEXT, "--json")
        assert not rc and json.loads(out.split("@@RESULT ")[1].splitlines()[0])["hits"][0]["key"] == 1
        fixed = compare("freshness_weighted")
        assert fixed and 1 not in fixed, fixed
        print("PASS: closed role still first in ANN, excluded from fusion", fixed)
    finally:
        change(True)
        cli("embed", "refresh", "--", "--domain", NAME)


if __name__ == "__main__":
    main()
