"""Bounded idle-source controls. Restore the original connector configuration on exit."""
import argparse
import time

from mosaic import compose, host_port, http, jobs, _pg_q
from tools.trino import query

BASE = f"http://localhost:{host_port('CONNECT_PORT')}/connectors"
MYSQL = BASE + "/mosaic-mysql-cdc"


def proof():
    rows = query("SELECT topic, max(_src_ts), count(*) FROM iceberg.bronze.cdc_events "
                 "WHERE topic LIKE '%.cdc_heartbeat' AND op='c' GROUP BY topic")
    return {r[0].split(".")[1]: r[1:] for r in rows}


def observe():
    if jobs("mosaic_platform.freshness", "cdc"):
        raise RuntimeError("collector failed")
    return _pg_q("SELECT CASE WHEN complete_through IS NULL THEN 'unproven' "
                 "WHEN complete_lag_seconds>60 THEN 'stalled' "
                 "WHEN lag_seconds IS NULL OR lag_seconds>60 THEN 'idle' ELSE 'fresh' END "
                 "FROM platform.watermarks WHERE dataset_id='iceberg.bronze.cdc_events'",
                 db="mosaic_platform")


def wait_for_both():
    before = proof()
    for _ in range(25):
        time.sleep(5)
        current = proof()
        if all(n in current and current[n] != before.get(n) for n in ("mysql", "postgres")):
            return current
    raise RuntimeError(f"heartbeat timeout {before} -> {current}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stop-worker", action="store_true")
    if parser.parse_args().stop_worker:
        return verify_worker()
    original = http(MYSQL + "/config")[1]
    assert original["heartbeat.interval.ms"] == "30000"
    print("initial", wait_for_both(), flush=True)
    disabled = dict(original)
    disabled.pop("heartbeat.action.query")
    disabled["heartbeat.interval.ms"] = "0"
    try:
        http(MYSQL + "/config", "PUT", disabled)
        time.sleep(30)
        a = proof()
        time.sleep(70)
        b = proof()
        print("negative", a, b, flush=True)
        assert a["mysql"] == b["mysql"] and a["postgres"] != b["postgres"]
        assert observe() == "stalled"
    finally:
        http(MYSQL + "/config", "PUT", original)
    print("restored", wait_for_both(), flush=True)
    assert observe() in ("idle", "fresh")
    print("PASS heartbeat negative control and recovery")


def verify_worker():
    """Freeze all CDC writers, including optional domains, without killing the broker."""
    wait_for_both()
    try:
        if compose("stop", "-t", "60", "kafka-connect"):
            raise RuntimeError("Connect stop failed")
        time.sleep(18)
        initial = proof()
        time.sleep(45)
        assert initial == proof()
        assert observe() == "stalled"
    finally:
        if compose("start", "kafka-connect"):
            raise RuntimeError("Connect restart failed")
    print("after worker recovery", wait_for_both())
    assert observe() in ("idle", "fresh")
    print("PASS worker stall and recovery")


if __name__ == "__main__":
    main()
