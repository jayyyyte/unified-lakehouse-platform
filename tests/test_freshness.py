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
from mosaic_platform.governance import propagate as gov_propagate
from mosaic_platform.retrieval import __main__ as retrieval_main
from mosaic_platform.retrieval.fusion import decay, entity_penalty, fuse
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

    def test_soft_decay_vs_hard_veto(self):
        t0 = dt.datetime(2026, 12, 15, 10, 0, tzinfo=dt.timezone.utc)
        t_recent = t0 + dt.timedelta(seconds=30)
        t_old = t0 + dt.timedelta(seconds=3600)
        facts = {1: (False, t_recent), 2: (True, t_recent), 3: (True, t0)}
        rows = fuse([], [(1, t0), (2, t0), (3, t0)], facts, {"sql": 0.1, "ann": 0.2},
                    policy="freshness_weighted", kind="exponential", k=60, limit=10, ann_sla=1800)
        by_key = {r["key"]: r for r in rows}
        self.assertNotIn(1, by_key)
        self.assertIn(2, by_key)
        self.assertIn(3, by_key)
        w2 = by_key[2]["channels"]["ann"]["weight"]
        w3 = by_key[3]["channels"]["ann"]["weight"]
        self.assertTrue(0.95 < w2 < w3 == 1.0)
        self.assertEqual(entity_penalty("linear", t_old, t0, 1800), 0.1)
        self.assertEqual(entity_penalty("step", t_recent, t0, 1800), 1.0)
        self.assertEqual(entity_penalty("step", t_old, t0, 1800), 0.5)
        self.assertEqual(entity_penalty("exponential", 2, 1, None), 0.5)

    def test_unproven_anchor_not_reused_and_source_parent_resolved(self):
        conn, write = Mock(), Mock()
        start = dt.datetime.now(dt.timezone.utc)
        conn.execute.return_value.fetchone.return_value = (start, None, None, "123", {})
        ds = SimpleNamespace(id="c.s.t", kind="silver", row_timestamp_column="_src_ts")
        with patch.object(collect_table, "artifacts",
                          return_value=({ds.id: start}, {}, {ds.id: "t.a"})), \
                patch.object(collect_table.db, "trino",
                             side_effect=[([], [(123, start.isoformat())]), ([], [[start.isoformat()]])]), \
                patch.object(collect_table, "read", return_value=(start, {"conn": start})) as read:
            collect_table.collect(conn, {ds.id: ds}, None, {"t.a": "conn"}, set(), write, None)
        read.assert_called_once()
        self.assertEqual(write.call_args.args[3], start)

        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp, patch.object(collect_table, "TARGET", Path(tmp)):
            manifest = {
                "sources": {"source.m.b.cdc": {"database": "iceberg", "schema": "bronze",
                                               "identifier": "cdc_events"}},
                "nodes": {"m": {"resource_type": "model", "database": "iceberg", "schema": "gold",
                                "alias": "g", "raw_code": "", "depends_on": {"nodes": ["source.m.b.cdc"]}}},
            }
            Path(tmp, "manifest.json").write_text(json.dumps(manifest))
            Path(tmp, "run_results.json").write_text(json.dumps({"results": []}))
            _, parents, _ = collect_table.artifacts()
            self.assertEqual(parents["iceberg.gold.g"], ["iceberg.bronze.cdc_events"])

    def test_governance_roots_and_domain_sync(self):
        graph = {
            ("src.a", "c1", "iceberg.bronze.cdc_events", "t.a.c1"),
            ("iceberg.bronze.cdc_events", "t.a.c1", "iceberg.silver.a", "c1"),
            ("iceberg.silver.a", "c1", "iceberg.gold.mid", "x"),
            ("src.b", "c2", "iceberg.gold.mid", "x"),
            ("iceberg.gold.mid", "x", "iceberg.gold.final", "y"),
        }
        self.assertEqual(gov_propagate.roots_of(graph, ("iceberg.gold.final", "y")),
                         [("src.a", "c1"), ("src.b", "c2")])
        self.assertEqual(gov_propagate.roots_of(graph, ("iceberg.gold.final", "missing")), [])

        conn = Mock()
        cur = Mock()
        conn.cursor.return_value = contextlib.nullcontext(cur)
        gov_propagate.sync(conn, graph, [("src.a", "c1", "sensitive")],
                           {"src.a", "iceberg.silver.a"}, {"t.a"})
        sqls = [call.args[0] for call in cur.execute.call_args_list]
        self.assertTrue(any("DELETE FROM platform.column_lineage" in s for s in sqls))
        self.assertTrue(any("origin = 'declared'" in s for s in sqls))
        self.assertTrue(any("origin = 'propagated'" in s for s in sqls))
        conn.execute.assert_called_once()

    def test_retrieval_null_score_and_api_validation(self):
        rows = [(1, None, True), (2, 10, True), (3, 25, True)]
        ordered = [r[0] for r in sorted(rows, key=retrieval_main._rank_key)]
        self.assertEqual(ordered, [3, 2, 1])

        api_spec = importlib.util.spec_from_file_location("mosaic_api_test",
                                                          ROOT / "services/api/__main__.py")
        api_mod = importlib.util.module_from_spec(api_spec)
        api_spec.loader.exec_module(api_mod)

        def invoke(method, path, payload=None, headers=None):
            h = api_mod.Handler.__new__(api_mod.Handler)
            h.path = path
            body = json.dumps(payload).encode() if payload is not None else b""
            hdr = {"Content-Type": "application/json", "Content-Length": str(len(body))}
            if headers:
                hdr.update(headers)
            class _Headers(dict):
                def get_content_type(self):
                    return self.get("Content-Type", "")
            h.headers = _Headers(hdr)
            h.rfile = io.BytesIO(body)
            sent = []
            h.send = lambda status, data, mime="application/json": sent.append((status, data, mime))
            getattr(h, f"do_{method}")()
            return sent[0]

        with patch.object(api_mod, "fetch") as mock_fetch:
            status, data, _ = invoke("POST", "/query?x=1", {"text": "tent", "policy": "oracle"})
            self.assertEqual(status, 400)
            self.assertIn("invalid policy", data["error"])
            mock_fetch.assert_not_called()

        with patch.object(api_mod.db, "pg") as mock_pg:
            status, data, _ = invoke("POST", "/stockout", {"product_id": True},
                                     {"X-Mosaic-Demo": "stockout"})
            self.assertEqual(status, 400)
            mock_pg.assert_not_called()

            mock_pg.return_value = contextlib.nullcontext(Mock())
            with patch.object(api_mod, "report", return_value=[{"dataset": "x", "detail": {}}]):
                status, data, _ = invoke("GET", "/freshness?ts=123")
                self.assertEqual(status, 200)
                self.assertEqual(data, [{"dataset": "x"}])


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
