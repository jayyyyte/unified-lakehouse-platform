"""Isolate the full benchmark in a new Compose project. Keep both sets of volumes."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from mosaic import ROOT, _bronze_status, docker_bin, docker_env, _mysql_q, _pg_q
from tools.trino import query

SEED = ROOT / ".seed/full"
WORK = SEED / "runtime"
PROJECT = "mosaicfull"


def run(*args, full=True):
    env = dict(os.environ)
    if full:
        env.update(COMPOSE_PROJECT_NAME=PROJECT, BRONZE_TRIGGER_SECONDS="1")
    command = [sys.executable, "-u", *args]
    if not full:
        return subprocess.run(command, cwd=ROOT, env=env, check=True)
    with (WORK / "experiments/results/full.log").open("a", encoding="utf-8") as log:
        with subprocess.Popen(command, cwd=WORK, env=env, text=True, errors="replace",
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
            for line in child.stdout:
                log.write(line)
                log.flush()
                print(line, end="", flush=True)
            if child.wait():
                raise subprocess.CalledProcessError(child.returncode, command)


def disk():
    gib = shutil.disk_usage(Path(os.environ.get("LOCALAPPDATA", ROOT))).free / 2**30
    if gib < 10:
        raise RuntimeError(f"Stopping benchmark with {gib:.1f} GiB remaining")
    return gib


def prepare():
    if os.environ.get("COMPOSE_PROJECT_NAME"):
        raise RuntimeError("Unset COMPOSE_PROJECT_NAME first")
    volumes = subprocess.check_output([docker_bin(), "volume", "ls", "-q"],
                                      text=True, env=docker_env()).splitlines()
    if WORK.exists():
        if not (WORK / "docker/compose.yaml").is_file() or not all(
                PROJECT + "_" + v in volumes for v in ["mysql-data", "postgres-data", "spark-state"]):
            raise RuntimeError("incomplete project")
        return
    if any(v.startswith(PROJECT + "_") for v in volumes) or disk() < 30:
        raise RuntimeError("Use an empty project with adequate free space")
    WORK.mkdir()
    for folder in ("docker", "sql", "platform", "tools", "domains/ecommerce", "pipelines", "experiments"):
        shutil.copytree(ROOT / folder, WORK / folder, ignore=shutil.ignore_patterns(
            "__pycache__", "target", "logs", "_generated", "_domains", "results"))
    shutil.copy2(ROOT / "mosaic.py", WORK / "mosaic.py")
    (WORK / "experiments/results").mkdir()


def bootstrap():
    subprocess.run([docker_bin(), "compose", "-p", PROJECT, "-f", str(WORK / "docker/compose.yaml"),
                    "up", "-d", "--wait", "kafka", "mysql", "postgres"], check=True, env=docker_env())
    for path in (WORK / "domains/ecommerce/connectors").glob("*.json"):
        config = json.loads(path.read_text())["config"]
        for rel in config["table.include.list"].split(","):
            subprocess.run([docker_bin(), "exec", "mosaic-kafka", "/opt/kafka/bin/kafka-topics.sh",
                            "--bootstrap-server", "localhost:9092", "--create", "--if-not-exists",
                            "--partitions", "1", "--replication-factor", "1", "--topic",
                            config["topic.prefix"] + "." + rel], check=True, env=docker_env())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    stages = ["load", "dbt", "embed", "register", "maintain", "e2", "e3"]
    parser.add_argument("--from-step", choices=stages, default="load",
                        help="resume a previously verified project without reloading the sources")
    first = parser.parse_args().from_step
    if first != "load" and not WORK.is_dir():
        raise RuntimeError("Cannot resume without the isolated runtime")
    pending = stages[stages.index(first):]
    manifest = json.loads((SEED / "manifest.json").read_text())
    if manifest["scale"] != "full":
        raise ValueError("full corpus required")
    prepare()
    disk()
    # Keep Windows awake only for this process. No persistent change to power plans.
    if os.name == "nt":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    run("mosaic.py", "down", full=False)
    try:
        if first == "load":
            bootstrap()
        run("mosaic.py", "up", "--timeout", "480")
        expected = manifest["counts"]
        counts = {}
        for table in expected:
            read = _mysql_q if table in ("orders", "order_items", "payments") else _pg_q
            counts[table] = int(read(f"SELECT count(*) FROM {table}"))
        print("Existing full rows", counts, flush=True)
        if not any(counts.values()) and first == "load":
            run("-m", "tools.seed.load", "--dir", str(SEED))
        elif counts != expected:
            raise RuntimeError("Partial load, existing data left in place")
        disk()
        if first == "load":
            run("mosaic.py", "connectors")
        deadline = time.monotonic() + 5400
        attempts = 0
        while time.monotonic() < deadline:
            if attempts or first == "load":
                time.sleep(30)
            status = _bronze_status() or {}
            total = status.get("totals", {}).get("written", 0)
            print("Bronze", total, "expected", sum(expected.values()), "free GiB", round(disk(), 1),
                  flush=True)
            attempts += 1
            if total >= sum(expected.values()) or attempts % 5 == 0 or attempts == 1:
                rows = query("SELECT regexp_extract(topic, '[^.]+$'), count(*) FROM "
                             "iceberg.bronze.cdc_events WHERE op='r' GROUP BY 1")
                counts = dict(rows)
                if all(counts.get(t) == n for t, n in expected.items()):
                    print("Bronze verified", counts)
                    break
            if status.get("active") is False or (not status and attempts >= 3):
                raise RuntimeError("Bronze stopped")
        else:
            raise TimeoutError("Bronze catch-up")
        if "dbt" in pending:
            run("mosaic.py", "dbt", "--", "build", "--threads", "2")
        if "embed" in pending:
            run("mosaic.py", "tags")
            run("mosaic.py", "embed", "refresh")
        if "register" in pending:
            run("mosaic.py", "register")
            run("mosaic.py", "collect")
        for step in ("maintain", "e2", "e3"):
            if step in pending:
                disk()
                run("mosaic.py", step)
    finally:
        try:
            run("mosaic.py", "down")
        finally:
            run("mosaic.py", "up", "--profile", "console", full=False)
            run("mosaic.py", "doctor", full=False)
            if os.name == "nt":
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


if __name__ == "__main__":
    main()
