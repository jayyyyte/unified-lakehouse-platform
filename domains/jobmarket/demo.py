"""Activate the jobmarket domain and show the stale hit on it. Run via mosaic.py test-domain."""
import json
from pathlib import Path
import subprocess
import sys
import time

from experiments import source_lock
from experiments.e4_adapter import load_adapter
from experiments.e4_fusion import refresh_gold
from mosaic import compose, _compose_cmd, docker_env
from tools.embeddings.verify import jobs
from tools.trino import scalar
from .seed import generate, load

HERE = Path(__file__).parent
NAME = HERE.name
CORPUS = Path(".seed") / NAME
TEXT = "build streaming data pipelines with Spark and Kafka"
MODELS = ("silver__companies", "silver__candidates", "silver__job_postings", "silver__applications",
          "silver__job_status_events", "open_roles")


def cli(*args):
    subprocess.run([sys.executable, "mosaic.py", *args], check=True)


def wait_for(sql):
    for _ in range(50):
        if scalar(sql):
            return
        time.sleep(4)
    raise RuntimeError(sql)


def job(*args):
    rc, out = jobs(*args)
    if rc:
        raise RuntimeError(out[-1400:])
    return out


def in_index(k=5):
    out = job("embeddings", "query", "--domain", NAME, "--text", TEXT, "--k", str(k), "--json")
    return [hit["key"] for hit in json.loads(out.split("@@RESULT ")[1].splitlines()[0])["hits"]]


def fused(policy):
    out = job("mosaic_platform.retrieval", "--domain", NAME, "--text", TEXT, "--policy", policy)
    return [hit["key"] for hit in json.loads(out.splitlines()[0])]


def activate(source):
    template = HERE / "connectors/postgres-cdc.json.in"
    path = template.with_suffix("")
    if path.exists() and path.read_bytes() != template.read_bytes():
        raise RuntimeError("Local connector differs from template")
    subprocess.run(_compose_cmd() + ["exec", "-T", "postgres", "psql", "-U", "cdc",
                                     "-d", source.database, "-v", "ON_ERROR_STOP=1"],
                   input=(HERE / "ddl/postgres.sql").read_bytes(), check=True, env=docker_env())
    if not (CORPUS / "manifest.json").exists():
        generate.generate(CORPUS)
    load.load(CORPUS)
    if not path.exists():
        with path.open("xb") as fh:
            fh.write(template.read_bytes())
    cli("connectors", "--domain", NAME)
    if compose("restart", "-t", "60", "spark"):
        raise RuntimeError("Spark restart failed")
    wait_for("SELECT count(distinct topic)=6 FROM iceberg.bronze.cdc_events "
             "WHERE topic LIKE 'mosaic.jobs.jobmarket.%'")


def main():
    source_lock.hold("test-domain")
    adapter = load_adapter(NAME)
    activate(adapter.pg)
    # The heartbeat is written after the load, so once Bronze has a later one it has the corpus too.
    loaded = float(adapter.pg.scalar("SELECT extract(epoch FROM now())"))
    wait_for("SELECT count(*)>0 FROM iceberg.bronze.cdc_events WHERE topic='mosaic.jobs.jobmarket.job_heartbeat' "
             f"AND to_unixtime(_src_ts)>{loaded}")
    cli("dbt", "--", "build", "-s", *MODELS)
    refresh_gold(adapter, changed=False)
    cli("tags", "--domain", NAME)
    cli("embed", "refresh", "--", "--domain", NAME)
    cli("register", "--domain", NAME)
    cli("collect")

    first = in_index()[0]
    assert first in fused("rrf"), "the best index hit must start in the fused answer"
    try:
        adapter.invalidate([first])
        refresh_gold(adapter)
        assert in_index()[0] == first, "the index must not know yet"
        answer = fused("freshness_weighted")
        assert len(answer) == 10 and first not in answer, answer
        print(f"PASS: posting {first} is closed and still first in the index, and is gone from the fused answer {answer}")
    finally:
        adapter.restore()
        refresh_gold(adapter)
        cli("embed", "refresh", "--", "--domain", NAME)


if __name__ == "__main__":
    main()
