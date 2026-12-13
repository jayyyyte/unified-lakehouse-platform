import datetime as dt
import importlib.util
import json
import sys
import unittest
import contextlib
import io
import subprocess
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
for name, path in [("mosaic_platform", "platform"), ("embeddings", "pipelines/embeddings")]:
    spec = importlib.util.spec_from_file_location(name, ROOT / path / "__init__.py")
    sys.modules[name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sys.modules[name])

from mosaic_platform.freshness.__main__ import state, history
import mosaic
from mosaic_platform.freshness import collect_cdc, collect_table
from mosaic_platform.freshness.collect_vector import before_rewrites
from mosaic_platform.retrieval.fusion import decay, fuse
from mosaic_platform.spec.retrieval_spec import load
from experiments.e4_fusion import ndcg


class Watermarks(unittest.TestCase):
    def test_maintenance_never_crosses_a_data_write(self):
        rows = [(4, 3, "replace"), (3, 2, "replace"), (2, 1, "overwrite"), (1, None, "append")]
        self.assertEqual(list(before_rewrites(rows, 4)), [3, 2])
        self.assertEqual(list(before_rewrites(rows, 2)), [])
        self.assertEqual(list(before_rewrites(rows, 999)), [])

    def test_pinned_version_must_match(self):
        conn = Mock()
        t = dt.datetime.now(dt.timezone.utc)
        conn.execute.return_value.fetchone.return_value = (t, "123")
        self.assertIsNone(history(conn, "a", t, 124))
        self.assertEqual(history(conn, "a", t, 123), t)
        self.assertIsNone(history(conn, "a", None, 123))

    def test_missing_proof_is_not_replaced_by_event_time(self):
        t = dt.datetime.now(dt.timezone.utc)
        self.assertIsNone(collect_cdc.minimum([t, None]))
        self.assertIsNone(collect_cdc.minimum([]))
        event, proof = collect_cdc.aggregate([("snapshot", t, None)],
                                               {"snapshot": "reader"}, set())
        self.assertEqual(event, t)
        self.assertIsNone(proof["reader"])

    def test_same_anchor_reuses_cached_proof(self):
        conn, write = Mock(), Mock()
        start = dt.datetime.now(dt.timezone.utc)
        conn.execute.return_value.fetchone.return_value = (start, None, start, "123", {})
        ds = SimpleNamespace(id="c.s.t", kind="silver")
        with patch.object(collect_table, "artifacts", return_value=({ds.id: start}, {}, {})), \
                patch.object(collect_table, "read") as read:
            collect_table.collect(conn, {ds.id: ds}, None, {}, set(), write, None)
        read.assert_not_called()
        self.assertEqual(write.call_args.args[3:6], (start, start, "123"))

    def test_states_and_missing_connector(self):
        now = dt.datetime.now(dt.timezone.utc)
        old = now - dt.timedelta(seconds=61)
        self.assertEqual(state(now, now, 60, now), "fresh")
        self.assertEqual(state(old, now, 60, now), "idle")
        self.assertEqual(state(now, old, 60, now), "stalled")
        self.assertEqual(state(old, None, 60, now), "unproven")
        event, proofs = collect_cdc.aggregate([("a", old, None), ("b", now, now)],
                                             {"a": "A", "b": "B"}, {"b"})
        self.assertEqual(event, old)
        self.assertIsNone(collect_cdc.minimum(proofs.values()))

    def test_domains(self):
        for path in (ROOT / "domains").glob("*/retrieval.yaml"):
            spec = load(path.parents[1], path.parent.name)
            self.assertTrue(spec.channels)
        with patch.object(collect_cdc, "DOMAINS_DIR", ROOT / "domains"):
            topics, beats = collect_cdc.topology()
            self.assertGreaterEqual(len(beats), 2)
            self.assertTrue(beats.issubset(topics))

    def test_no_op_and_select(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp, patch.object(collect_table, "TARGET", Path(tmp)):
            model = {"resource_type": "model", "database": "a", "schema": "b", "alias": "c",
                     "raw_code": "-- x <- test.a.b", "depends_on": {"nodes": []}}
            run = {"status": "success", "unique_id": "m", "adapter_response": {"rows_affected": 0},
                   "timing": [{"name": "execute", "started_at": "2026-01-01T00:00:00Z"}]}
            Path(tmp, "manifest.json").write_text(json.dumps({"nodes": {"m": model}}))
            Path(tmp, "run_results.json").write_text(json.dumps({"results": [run]}))
            starts, _, topics = collect_table.artifacts()
            self.assertIn("a.b.c", starts)
            self.assertEqual(topics["a.b.c"], "test.a.b")

    def test_policies(self):
        def keys(policy):
            rows = fuse([(2, None)], [(1, 1), (2, 1)], {1: (False, 2), 2: (True, 1)},
                        {"sql": 0.1, "ann": 0.2}, policy=policy, kind="step", k=60,
                        limit=10, live={2})
            return [r["key"] for r in rows]
        self.assertIn(1, keys("rrf"))
        self.assertEqual(keys("post_filter"), [2])
        self.assertEqual(keys("freshness_weighted"), [2])
        self.assertEqual(decay("linear", 2), 0)
        self.assertEqual(decay("exponential", 0.8), decay("exponential", 0.1))
        self.assertLess(decay("exponential", 1.1), 1)
        self.assertEqual(decay("step", 1.1), 0)
        self.assertEqual(decay("exponential", None), 0)
        self.assertEqual(ndcg([], [1]), 0)
        self.assertEqual(ndcg([1, 2], [1, 2]), 1)
        self.assertLess(ndcg([2, 1], [1, 2]), 1)


class Preflight(unittest.TestCase):
    def check(self, volumes, probe, free=30, retention=-1):
        cfg = {"services": {
            "kafka": {"environment": {"KAFKA_LOG_RETENTION_MS": retention}},
            "mysql": {"command": ["--binlog_expire_logs_seconds=2592000"]},
            "spark": {"image": "spark"}},
            "volumes": {"spark-state": {"name": "spark"}, "kafka-data": {"name": "kafka"}}}
        start = {}
        with patch.object(mosaic, "docker_bin", return_value="docker"), \
                patch.object(mosaic, "docker_env", return_value={}), \
                patch.object(mosaic.shutil, "disk_usage", return_value=SimpleNamespace(free=free*2**30)), \
                patch.object(subprocess, "check_output", side_effect=[json.dumps(cfg), volumes, probe]), \
                contextlib.redirect_stdout(io.StringIO()):
            result = mosaic.preflight(startup=start)
        return result, start

    def test_fresh_broker(self):
        self.assertEqual(self.check("", ""), (0, {"bootstrap": True}))

    def test_unsafe_restart(self):
        vols = "spark\nkafka"
        self.assertEqual(self.check(vols, "2 900000", retention=604800000)[0], 1)
        self.assertEqual(self.check(vols, "2 900000"), (0, {}))
        self.assertEqual(self.check(vols, "2 5", free=1)[0], 1)
        self.assertEqual(self.check("spark", "2 5")[0], 1)
        self.assertEqual(self.check(vols, subprocess.CalledProcessError(1, "check"))[0], 1)
