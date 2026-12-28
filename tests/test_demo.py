"""The web demo without a stack: the three columns, the rules of the page, and the HTTP server."""
import contextlib
import datetime as dt
import http.client
import io
import json
import threading
import time
import unittest

from experiments import e4_analyze, source_lock
from services.api.compare import TOP, compare
from services.demo.engine import Busy, Engine, Rejected, Unreachable
from services.demo.server import Server, load_configs, public

T0 = dt.datetime(2026, 12, 28, 9, 0, tzinfo=dt.timezone.utc)
LATER = T0 + dt.timedelta(minutes=5)
CFG = {"rrf_k": 60, "depth": 50, "decay": "exponential"}


def pool(changed=(), refuted=()):
    keys = list(range(1, 21))
    return dict(ann=[(k, T0) for k in keys], sql=[], values={k: (k * 7) % 20 for k in keys},
                facts={k: (k not in refuted, LATER, k in changed) for k in keys},
                proofs={"sql": LATER, "ann": T0}, slas={"sql": 300, "ann": 1800}, now=LATER, live_set=set(), scenario="S7")


class Compare(unittest.TestCase):
    def setUp(self):
        self.pool = pool(changed=(2,), refuted=(1,))
        self.out = compare(CFG, self.pool, e4_analyze.fusion)

    def test_same_order_as_the_measured_policies(self):
        for column, policy in (("rrf", "rrf_narrow"), ("mosaic", "fw_narrow")):
            self.assertEqual([r["key"] for r in self.out["columns"][column]],
                             e4_analyze.ranking(self.pool, policy)[:TOP])
        self.assertEqual([r["key"] for r in self.out["columns"]["semantic"]], [1, 2, 3, 4, 5])

    def test_demoted_rows_say_why(self):
        rows = {r["key"]: r for r in self.out["demoted"]}
        self.assertIsNone(rows[1]["rank"])
        self.assertEqual((rows[1]["evidence"], rows[1]["ann"]["weight"]), ("refuted", 0.0))
        self.assertEqual(rows[2]["evidence"], "changed")
        self.assertGreater(rows[2]["rank"], TOP)
        self.assertAlmostEqual(rows[2]["ann"]["weight"], 61 / 110)

    def test_scores_add_up_and_lists_do_not_overlap(self):
        shown = {r["key"] for r in self.out["columns"]["mosaic"]}
        for r in [r for rows in self.out["columns"].values() for r in rows] + self.out["demoted"]:
            self.assertAlmostEqual(r["score"], sum(p["adds"] for p in (r["ann"], r["sql"]) if p))
        self.assertFalse(shown & {r["key"] for r in self.out["demoted"]})


class Lock(unittest.TestCase):
    def test_only_one_holder(self):
        first = source_lock.hold("one", port=47654)
        with self.assertRaises(SystemExit):
            source_lock.hold("two", port=47654)
        first.close()
        source_lock.hold("two", port=47654).close()


class FakeOps:
    """A source, a Gold and an index as three dictionaries."""

    def __init__(self):
        self.rows = {k: dict(id=k, name=f"n{k}", category="A" if k < 5 else "B", description="", detail="",
                             status="1 in stock", available=True) for k in range(1, 9)}
        self.gold, self.original = self.copy(self.rows), self.copy(self.rows)
        self.in_bronze, self.fail, self.writes = threading.Event(), None, 0
        self.building, self.release = threading.Event(), threading.Event()
        self.release.set()

    @staticmethod
    def copy(rows):
        return {k: dict(v) for k, v in rows.items()}

    def recover(self, domain): return 0
    def await_current(self, domain, changed): pass
    def dirty(self, domain): return self.rows != self.original
    def restore(self, domain): self.rows = self.copy(self.original)
    def datasets(self): return []
    def arrived(self, *args): return self.in_bronze.is_set()
    def build_index(self, domain): pass

    def cards(self, domain, source, keys=None):
        return {k: dict(v) for k, v in (self.rows if source == "live" else self.gold).items() if keys is None or k in keys}

    def compare(self, domain, text):
        row = dict(key=1, rank=1, score=1.0, evidence="confirmed", ann=dict(rank=1, weight=1.0, adds=1.0), sql=None)
        return dict(columns=dict(semantic=[row], rrf=[row], mosaic=[row]), demoted=[])

    def change(self, domain, key, action, avoid):
        self.writes += 1
        if action == "sellout":
            self.rows[key].update(available=False, status="0 in stock")
            return dict(keys=[key], since=0)
        other = next(k for k in self.rows if self.rows[k]["category"] != self.rows[key]["category"] and k not in avoid)
        for field in ("name", "category"):
            self.rows[key][field], self.rows[other][field] = self.rows[other][field], self.rows[key][field]
        return dict(keys=[key, other], since=0)

    def build_gold(self, domain, changed):
        self.building.set()
        self.release.wait(5)
        if self.fail:
            raise RuntimeError(self.fail)
        self.gold = self.copy(self.rows)


class Rules(unittest.TestCase):
    def setUp(self):
        self.ops = FakeOps()
        self.engine = Engine({"ecommerce": load_configs()["ecommerce"]}, self.ops, poll=0.01, arrival_timeout=2)
        with contextlib.redirect_stdout(io.StringIO()):
            self.engine.prepare()

    def view(self):
        return self.engine.state()["domains"]["ecommerce"]

    def knows(self):
        return [s["id"] for s in self.view()["stages"] if s["knows"]]

    def until(self, check):
        end = time.monotonic() + 5
        while not check():
            self.assertLess(time.monotonic(), end, "timed out")
            time.sleep(0.005)

    def done(self):
        self.until(lambda: self.engine.job is None and not self.engine._gate.locked())

    def flag(self):
        return self.engine.search("ecommerce", "x")["semantic"]["results"][0]["wrong"]

    def test_a_change_travels_only_when_confirmed(self):
        self.assertEqual((self.view()["phase"], self.flag()), (0, None))
        self.engine.change("ecommerce", 1, "sellout")
        self.assertEqual((self.view()["phase"], self.knows(), self.flag()), (1, ["source"], "soldout"))
        self.ops.in_bronze.set()
        self.until(lambda: self.knows() == ["source", "kafka", "bronze"])
        self.engine.update("ecommerce", "gold")
        self.done()
        self.assertEqual((self.view()["phase"], "index" in self.knows()), (2, False))
        self.engine.update("ecommerce", "index")
        self.done()
        self.assertEqual(self.view()["phase"], 3)
        self.engine.reset()
        self.done()
        self.assertEqual((self.view()["phase"], self.ops.dirty("ecommerce"), self.flag()), (0, False, None))

    def test_swapped_content_is_wrong_until_indexed(self):
        change = self.engine.change("ecommerce", 1, "content")
        self.assertEqual((change["oldName"], change["name"], change["swappedWith"]), ("n1", "n5", "n5"))
        self.assertEqual(self.flag(), "content")
        self.ops.in_bronze.set()
        for stage in ("gold", "index"):
            self.engine.update("ecommerce", stage)
            self.done()
        self.assertIsNone(self.flag())

    def test_failed_build_leaves_gold_old(self):
        self.ops.in_bronze.set()
        self.ops.fail = "Gold still disagrees with the source on 1 rows"
        self.engine.change("ecommerce", 1, "sellout")
        with contextlib.redirect_stdout(io.StringIO()):
            self.engine.update("ecommerce", "gold")
            self.done()
        self.assertEqual(self.engine.state()["error"], {"stage": "gold", "message": self.ops.fail})
        self.assertNotIn("gold", self.knows())
        self.ops.fail = None
        self.engine.update("ecommerce", "gold")
        self.done()
        self.assertIsNone(self.engine.state()["error"])
        self.assertIn("gold", self.knows())

    def test_change_that_never_arrives_is_an_error(self):
        self.engine.arrival_timeout = 0.05
        self.engine.change("ecommerce", 1, "sellout")
        with contextlib.redirect_stdout(io.StringIO()):
            self.engine.update("ecommerce", "gold")
            self.done()
        self.assertIn("did not arrive", self.engine.error["message"])

    def test_nothing_starts_or_changes_during_a_job(self):
        self.ops.in_bronze.set()
        self.engine.change("ecommerce", 1, "sellout")
        self.ops.release.clear()
        self.engine.update("ecommerce", "gold")
        self.assertTrue(self.ops.building.wait(5))
        for call in (lambda: self.engine.change("ecommerce", 2, "sellout"), lambda: self.engine.update("ecommerce", "gold"),
                     self.engine.reset):
            with self.assertRaises(Busy):
                call()
        self.assertEqual(self.ops.writes, 1)
        self.ops.release.set()
        self.done()

    def test_nonsense_is_rejected_and_writes_nothing(self):
        e = self.engine
        for call in (lambda: e.change("nowhere", 1, "sellout"), lambda: e.change("ecommerce", 99, "sellout"),
                     lambda: e.change("ecommerce", "1; DROP", "sellout"), lambda: e.change("ecommerce", True, "sellout"),
                     lambda: e.change("ecommerce", 1, "delete"), lambda: e.update("ecommerce", "gold"),
                     lambda: e.update("ecommerce", "index"), lambda: e.search("ecommerce", " "),
                     lambda: e.search("ecommerce", "x" * 501)):
            with self.assertRaises(Rejected):
                call()
        self.assertEqual(self.ops.writes, 0)
        e.change("ecommerce", 1, "sellout")
        for call in (lambda: e.change("ecommerce", 1, "sellout"), lambda: e.update("ecommerce", "index")):
            with self.assertRaises(Rejected):
                call()

    def test_close_restores_the_source(self):
        self.engine.change("ecommerce", 1, "content")
        self.engine.close()
        self.assertFalse(self.ops.dirty("ecommerce"))


class Wording(unittest.TestCase):
    def test_every_domain_says_the_same_things(self):
        first, *others = load_configs().values()
        shape = lambda c: {k: sorted(v) if isinstance(v, dict) else type(v) for k, v in c.items()}
        self.assertTrue(others)
        for other in others:
            self.assertEqual(shape(first), shape(other))


class Http(unittest.TestCase):
    def setUp(self):
        self.engine = Engine({"ecommerce": load_configs()["ecommerce"]}, FakeOps(), poll=0.01)
        with contextlib.redirect_stdout(io.StringIO()):
            self.engine.prepare()
        self.server = Server(0, public(load_configs(), "live"), self.engine)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, method, path, body=None, **headers):
        port = self.server.server_port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        self.addCleanup(conn.close)
        send = {"Host": f"127.0.0.1:{port}", **({"Content-Type": "application/json"} if body is not None else {}),
                **{k.replace("_", "-"): v for k, v in headers.items()}}
        with contextlib.redirect_stdout(io.StringIO()):
            conn.request(method, path, body if body is None or isinstance(body, str) else json.dumps(body), send)
            answer = conn.getresponse()
            return answer.status, answer.read()

    def test_config_hides_sql(self):
        status, body = self.ask("GET", "/demo/config")
        data = json.loads(body)
        self.assertEqual((status, data["mode"], [d["id"] for d in data["domains"]]), (200, "live", ["ecommerce", "jobmarket"]))
        self.assertNotIn(b"SELECT", body)

    def test_only_static_files_are_served(self):
        for path in ("/../server.py", "/..%2fserver.py", "/nothing.js", "/../../../CLAUDE.md"):
            self.assertEqual(self.ask("GET", path)[0], 404, path)

    def test_foreign_pages_are_refused(self):
        body = {"domain": "ecommerce", "id": 1, "action": "sellout"}
        self.assertEqual(self.ask("POST", "/demo/change", body, Origin="http://evil.example")[0], 403)
        self.assertEqual(self.ask("POST", "/demo/change", body, Host="evil.example")[0], 403)
        self.assertEqual(self.ask("GET", "/demo/state", Host="evil.example")[0], 403)
        self.assertEqual(self.ask("POST", "/demo/change", json.dumps(body), Content_Type="text/plain")[0], 415)
        self.assertEqual(self.engine.ops.writes, 0)

    def test_status_codes(self):
        self.assertEqual(self.ask("GET", "/demo/state")[0], 200)
        self.assertEqual(self.ask("POST", "/demo/search", {"domain": "ecommerce", "text": "x"})[0], 200)
        self.assertEqual(self.ask("POST", "/demo/search", {"domain": "ecommerce", "text": ""})[0], 400)
        self.assertEqual(self.ask("POST", "/demo/search", "[1]")[0], 400)
        self.assertEqual(self.ask("POST", "/demo/search", "{")[0], 400)
        self.engine._gate.acquire()
        self.assertEqual(self.ask("POST", "/demo/reset", {})[0], 409)
        self.engine._gate.release()

        def gone(*args):
            raise Unreachable("x")
        self.engine.ops.compare = gone
        self.assertEqual(self.ask("POST", "/demo/search", {"domain": "ecommerce", "text": "x"})[0], 502)


if __name__ == "__main__":
    unittest.main()
