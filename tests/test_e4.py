"""E4 on several domains (ADR 0012). No stack needed: the source is a fake that keeps rows in memory."""
import contextlib
import datetime as dt
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from experiments import e4_adapter, e4_analyze, e4_confirm, e4_fusion

ROOT = Path(__file__).resolve().parents[1]
NOW = dt.datetime(2026, 12, 25, 9, 0, tzinfo=dt.timezone.utc)


class FakePg:
    """Answers SELECTs from `rows` (id -> {column: text}) and applies UPDATEs written by ReversibleTable."""

    def __init__(self, rows, missing=()):
        self.rows, self.missing, self.log = rows, set(missing), []

    def query_rows(self, sql, sep="\t"):
        self.log.append(sql)
        if sql.startswith("SELECT"):
            ids = [int(i) for i in re.search(r"IN \(([\d,]+)\)", sql).group(1).split(",")]
            cols = re.findall(r"coalesce\((\w+)::text", sql)
            return [[str(i), *(self.rows[i][c] for c in cols)] for i in ids]
        cols = re.search(r"AS v\(([^)]*)\)", sql).group(1).split(", ")
        done = []
        for literal in re.findall(r"\((\d+(?:, (?:'(?:[^']|'')*'::\w+|NULL::\w+|now\(\)))+)\)", sql):
            key, *values = re.findall(r"^\d+|'(?:[^']|'')*'::\w+|NULL::\w+|now\(\)", literal)
            if int(key) in self.missing:
                continue
            for col, value in zip(cols[1:], values):
                text = "NOW" if value == "now()" else "\\N" if value.startswith("NULL") \
                    else value[1:value.rindex("'")].replace("''", "'")
                self.rows[int(key)][col[2:]] = text
            done.append([key])
        return done


def table(rows, **kw):
    pg = FakePg(rows, **kw)
    return pg, e4_adapter.ReversibleTable(pg, "t", "id", {"v": "integer", "name": "text"}, stamp="ts")


class Reversible(unittest.TestCase):
    def test_restore_writes_back_the_first_original_even_after_two_changes(self):
        rows = {1: {"v": "7", "name": "a", "ts": "2026-01-01 00:00:00+00"}}
        _, t = table(rows)
        t.set({1: {"v": 0}})
        t.set({1: {"v": 3}})
        self.assertEqual((rows[1]["v"], rows[1]["ts"], t.dirty), ("3", "NOW", True))
        t.restore()
        self.assertEqual(rows[1], {"v": "7", "name": "a", "ts": "2026-01-01 00:00:00+00"})
        self.assertFalse(t.dirty)

    def test_set_rejects_a_partial_update_and_can_still_restore(self):
        rows = {i: {"v": "7", "name": "a", "ts": "x"} for i in (1, 2)}
        pg, t = table(rows, missing=[2])
        with self.assertRaises(RuntimeError):
            t.set({1: {"v": 0}, 2: {"v": 0}})
        self.assertTrue(t.dirty)
        pg.missing.clear()
        t.restore()
        self.assertEqual(rows[1]["v"], "7")

    def test_quotes_and_nulls_survive_the_round_trip(self):
        rows = {1: {"v": "\\N", "name": "it's", "ts": "x"}}
        pg, t = table(rows)
        t.set({1: {"v": 1, "name": "that's"}})
        self.assertIn("'that''s'::text", pg.log[-1])
        t.restore()
        self.assertEqual((rows[1]["v"], rows[1]["name"]), ("\\N", "it's"))

    def test_every_row_is_written_across_batches(self):
        rows = {i: {"v": "7", "name": "a", "ts": "x"} for i in range(1, 46)}
        _, t = table(rows)
        t.set({i: {"v": 0} for i in rows})
        self.assertEqual({r["v"] for r in rows.values()}, {"0"})


class HardKill(unittest.TestCase):
    """The process dies without running any `finally`: only what is on disk is left."""

    def adapter(self, pg, journal):
        a = e4_adapter.Adapter(pg, journal=journal)
        a.t = a.track("t", "id", {"v": "integer", "name": "text"}, stamp="ts")
        a.u = a.track("u", "id", {"v": "integer", "name": "text"}, stamp="ts")
        return a

    def rows(self):
        return {i: {"v": "7", "name": "it's", "ts": "x"} for i in (1, 2)}

    def test_the_next_adapter_puts_the_rows_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal, rows = Path(tmp) / "undo.jsonl", self.rows()
            a = self.adapter(FakePg(rows), journal)
            a.t.set({1: {"v": 0}})
            a.t.set({1: {"v": 3}, 2: {"v": 3}})
            del a
            b = self.adapter(FakePg(rows), journal)
            self.assertEqual(b.recover(), 2)
            self.assertEqual(rows, self.rows())
            self.assertFalse(journal.exists())
            self.assertEqual(b.recover(), 0)

    def test_originals_are_on_disk_before_the_first_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal, rows = Path(tmp) / "undo.jsonl", self.rows()
            pg = FakePg(rows)
            real = pg.query_rows
            pg.query_rows = lambda sql, sep="\t": real(sql) if sql.startswith("SELECT") else self.fail("no journal") \
                if not journal.exists() else real(sql)
            self.adapter(pg, journal).t.set({1: {"v": 0}})

    def test_a_table_that_cannot_be_restored_does_not_stop_the_others(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal, first, second = Path(tmp) / "undo.jsonl", FakePg(self.rows()), FakePg(self.rows())
            a = self.adapter(first, journal)
            a.u.pg = second
            a.t.set({1: {"v": 0}})
            a.u.set({1: {"v": 0}})
            first.missing.add(1)
            with self.assertRaises(RuntimeError):
                a.restore()
            self.assertEqual(second.rows[1]["v"], "7")
            self.assertTrue(a.dirty and journal.exists())

    def test_a_torn_last_line_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal, rows = Path(tmp) / "undo.jsonl", self.rows()
            self.adapter(FakePg(rows), journal).t.set({1: {"v": 0}})
            with journal.open("a") as fh:
                fh.write('{"table": "t", "id"')
            self.assertEqual(self.adapter(FakePg(rows), journal).recover(), 1)
            self.assertEqual(rows, self.rows())


class Sharing(unittest.TestCase):
    def test_shared_files_name_no_domain(self):
        banned = re.compile(r"product|sku|invento|payment|posting|recruiter|salary|vacancy|stock|pric|sold|employer|deadline",
                            re.IGNORECASE)
        for name in ("e4_fusion.py", "e4_analyze.py", "e4_confirm.py", "e4_adapter.py"):
            for n, line in enumerate((ROOT / "experiments" / name).read_text(encoding="utf-8").splitlines(), 1):
                self.assertIsNone(banned.search(line), f"{name}:{n}: {line}")

    def ledger(self, folder, *runs):
        pool = dict(trial=0, scenario="S0", text="q", leaf="x", now="2026-01-01T00:00:00+00:00", proofs={}, slas={},
                    sql=[], ann=[], exact=[], facts={}, live=[])
        with (folder / "e4_runs.jsonl").open("w") as events, (folder / "e4_pools.jsonl").open("w") as pools:
            for run, domain in runs:
                tag = {"domain": domain} if domain else {}
                for event in ("start", "finished"):
                    events.write(json.dumps(dict(run=run, event=event, **tag)) + "\n")
                pools.write(json.dumps(dict(pool, run=run, **tag)) + "\n")

    def test_load_ignores_other_domains(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.ledger(Path(tmp), ("old", None), ("new", "jobmarket"))
            for domain, run in (("ecommerce", "old"), ("jobmarket", "new")):
                source, events, pools = e4_analyze.load(domain, Path(tmp))
                self.assertEqual(source, {"S0": run})
                self.assertEqual({e["run"] for e in events} | {p["run"] for p in pools}, {run})

    def test_missing_domain_run_exits_with_its_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.ledger(Path(tmp), ("old", None))
            with self.assertRaises(SystemExit) as stop:
                e4_analyze.load("jobmarket", Path(tmp))
            self.assertIn("jobmarket", str(stop.exception))
            with self.assertRaises(SystemExit):                 # no ledger file at all
                e4_analyze.load("jobmarket", Path(tmp) / "absent")


def pool(ann, *, rejected=(), values=None, live=(), scenario="S2", sql=()):
    row = dict(scenario=scenario, now="2026-01-01T01:00:00+00:00", sql=list(sql), exact=list(ann), live=list(live),
               ann=[[key, "2026-01-01T00:00:00+00:00"] for key in ann], slas=dict(sql=300, ann=1800),
               proofs=dict(sql="2026-01-01T00:30:00+00:00", ann="2026-01-01T00:00:00+00:00"),
               facts={str(key): [key not in rejected, "2025-01-01T00:00:00+00:00", False] for key in ann})
    if values is not None:
        row["values"] = {str(key): value for key, value in values.items()}
    return e4_analyze.parse(row)


class Narrow(unittest.TestCase):
    def test_ranks_only_eligible_index_hits_by_value_then_key(self):
        row = pool([5, 3, 9, 7], rejected=[9], values={5: 10, 3: 20, 7: 10, 9: 99})
        self.assertEqual(e4_analyze.narrowed(row), [3, 5, 7])

    def test_puts_missing_values_last(self):
        self.assertEqual(e4_analyze.narrowed(pool([1, 2], values={1: None, 2: -5})), [2, 1])

    def test_old_pool_is_rebuilt_from_live_order_only_when_gold_agrees(self):
        self.assertEqual(e4_analyze.narrowed(pool([5, 3, 9], rejected=[9], live=[3, 8, 5])), [3, 5])
        for scenario in ("S1", "S5-before"):
            self.assertIsNone(e4_analyze.narrowed(pool([5, 3], live=[3, 5], scenario=scenario)))

    def test_drops_an_ineligible_first_hit(self):
        hits = list(range(1, 51))
        row = pool(hits, rejected=[1], values={key: key for key in hits}, sql=range(100, 150))
        self.assertIn(1, e4_analyze.ranking(row, "rrf"))
        self.assertNotIn(1, e4_analyze.ranking(row, "rrf_narrow"))


class NarrowedEvidence(unittest.TestCase):
    """Properties that follow from the formula (ADR 0013, D2). They are not experimental evidence."""

    HITS = list(range(1, 51))
    VALUES = {key: (key * 37) % 101 for key in HITS}

    def both(self, rejected=(), changed=(), **kw):
        row = pool(self.HITS, rejected=rejected, values=self.VALUES, sql=range(100, 150), **kw)
        for key in changed:
            ok, stamp, _ = row["facts"][key]
            row["facts"][key] = (ok, stamp, True)
        return e4_analyze.ranking(row, "rrf_narrow"), e4_analyze.ranking(row, "fw_narrow")

    def test_equal_when_no_text_changed(self):
        plain, evidence = self.both()
        self.assertEqual(plain, evidence)

    def test_equal_and_clean_when_ten_eligible_hits_remain(self):
        rejected = self.HITS[:40]
        plain, evidence = self.both(rejected)
        self.assertEqual(plain, evidence)
        self.assertFalse(set(plain) & set(rejected))
        self.assertEqual(len(plain), 10)

    def test_below_ten_eligible_hits_only_plain_rrf_fills_up_with_outdated_ones(self):
        rejected = self.HITS[:44]
        plain, evidence = self.both(rejected)
        self.assertEqual((len(plain), len(set(plain) & set(rejected))), (10, 4))
        self.assertEqual(sorted(evidence), self.HITS[44:])

    def test_changed_text_is_demoted_but_not_removed(self):
        plain, evidence = self.both(changed=[1])
        self.assertLess(plain.index(1), evidence.index(1) if 1 in evidence else 99)
        row = pool([1, 2, 3], values={1: 3, 2: 2, 3: 1})
        row["facts"][1] = (*row["facts"][1][:2], True)
        self.assertIn(1, e4_analyze.ranking(row, "fw_narrow"))

    def test_an_entity_outside_the_index_never_appears(self):
        for keys in self.both():
            self.assertLessEqual(set(keys), set(self.HITS))

    def test_size_limits_the_sql_channel_only(self):
        row = pool([1, 2, 3], values={1: 1, 2: 2, 3: 3})
        self.assertEqual(e4_analyze.narrowed(row, 2), [2, 1])
        self.assertEqual(set(e4_analyze.ranking(row, "fw_narrow", size=2)), {1, 2, 3})


class Confirmation(unittest.TestCase):
    GOOD = {"K1": [(-.1, -.2, -.01)], "K2": [(.1, .01, .2), (.1, .01, .2)], "K3": [(-.1, -.2, -.01)], "K4": [(0, -.02, .1)]}

    def test_each_hypothesis_can_be_refuted(self):
        self.assertEqual(set(e4_confirm.judge(self.GOOD).values()), {True})
        for name, bad in (("K1", [(-.1, -.2, 0)]), ("K2", [(.1, .01, .2), (.1, 0, .2)]), ("K2", [(.1, 0, .2), (.1, .01, .2)]),
                          ("K3", [(-.1, -.2, 0)]), ("K4", [(0, -.021, .1)])):
            verdict = e4_confirm.judge({**self.GOOD, name: bad})
            self.assertEqual([k for k, ok in verdict.items() if not ok], [name])

    def test_decision_follows_the_table_and_needs_every_domain(self):
        yes = dict(K1=True, K2=True, K3=True, K4=True)
        for change, word in (({}, "Adopt"), ({"K3": False}, "Adopt"), ({"K2": False}, "trade-off"),
                             ({"K4": False}, "trade-off"), ({"K1": False}, "Recommend `rrf_narrow`")):
            self.assertIn(word, e4_confirm.decide({"a": yes, "b": {**yes, **change}})[1])

    def test_a_confirmation_run_never_replaces_the_main_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            Sharing.ledger(self, Path(tmp), ("old", "jobmarket"))
            for name in ("e4_runs.jsonl", "e4_pools.jsonl"):
                path = Path(tmp) / name
                lines = [json.loads(line) for line in path.read_text().splitlines()]
                with path.open("a") as out:
                    out.writelines(json.dumps(dict(line, run="new", query_set="confirm")) + "\n" for line in lines)
            for name, run in (("main", "old"), ("confirm", "new")):
                self.assertEqual(e4_analyze.load("jobmarket", Path(tmp), name)[0], {"S0": run})

    def test_query_sets_match_in_shape_and_share_no_text(self):
        from collections import Counter
        for domain in e4_adapter.domains():
            main, confirm = (e4_adapter.load_queries(domain, name=name) for name in ("main", "confirm"))
            shape = [Counter((q["leaf"], q.get("kind")) for q in qs) for qs in (main, confirm)]
            self.assertEqual(shape[0], shape[1], domain)
            texts = [q["text"].lower() for q in main + confirm]
            self.assertEqual(len(texts), len(set(texts)), domain)


class Watermarks(unittest.TestCase):
    def wait(self, ages, attempts=3):
        answers, notes, refreshed = iter(ages), [], []
        with mock.patch.object(e4_fusion, "_job", lambda *a: next(answers)), mock.patch.object(e4_fusion.time, "sleep"), \
                contextlib.redirect_stdout(io.StringIO()):
            e4_fusion.await_watermarks("d", lambda: refreshed.append(1), lambda **kw: notes.append(kw), attempts)
        return len(refreshed), notes

    def test_refreshes_until_both_are_proven_and_records_it(self):
        good = dict(sql=.4, ann=.1)
        refreshed, notes = self.wait([dict(sql=210.0, ann=35.0), dict(sql=.4, ann=None), good])
        self.assertEqual((refreshed, notes), (3, [dict(event="watermarks", ages_sla=good)]))

    def test_gives_up_instead_of_measuring(self):
        with self.assertRaisesRegex(RuntimeError, "watermarks"):
            self.wait([dict(sql=210.0, ann=35.0)] * 3)


class JobPg(FakePg):
    """FakePg plus the reads the jobmarket adapter makes on whole tables."""

    def query_rows(self, sql, sep="\t"):
        if sql.startswith("SELECT id, role_family"):
            return [[str(i), r["role_family"]] for i, r in self.rows.items()]
        if sql.startswith("SELECT id, company_id"):
            return [[str(i), r["company_id"]] for i, r in self.rows.items()]
        if sql.startswith("SELECT id FROM"):
            companies = re.search(r"company_id IN \(([\d,]+)\)", sql).group(1).split(",")
            return [[str(i)] for i, r in self.rows.items() if r["company_id"] in companies and r["is_open"] == "true"]
        return super().query_rows(sql, sep)

    def query(self, sql):
        self.log.append(sql)
        return ""

    def scalar(self, sql, default="0"):
        self.log.append(sql)
        return "77"


class Jobmarket(unittest.TestCase):
    def setUp(self):
        from domains.jobmarket.e4.adapter import Adapter
        self.rows = {i: dict(title=f"t{i}", description=f"d{i}", is_open="true", priority=str(i), role_family="AB"[i % 2],
                             company_id=str(i % 3), salary_min="1000", salary_max="2000",
                             deadline="2027-06-01 00:00:00+00") for i in range(1, 13)}
        self.before = {i: dict(r) for i, r in self.rows.items()}
        self.pg = JobPg(self.rows)
        self.a = Adapter(self.pg)

    def changed(self):
        return {i: {c for c in r if r[c] != self.before[i][c]} for i, r in self.rows.items() if r != self.before[i]}

    def undone(self):
        self.a.restore()
        self.assertEqual(self.rows, self.before)
        self.assertFalse(self.a.dirty)

    def test_invalidate_closes(self):
        self.a.invalidate([1, 2])
        self.assertEqual(self.changed(), {1: {"is_open"}, 2: {"is_open"}})
        self.assertEqual(self.rows[1]["is_open"].lower(), "false")
        self.undone()

    def test_adjust_scales_both_salaries_and_nothing_that_ranks(self):
        self.a.adjust({3: 1.2})
        self.assertEqual((self.rows[3]["salary_min"], self.rows[3]["salary_max"]), ("1200", "2400"))
        self.assertEqual(self.changed(), {3: {"salary_min", "salary_max"}})
        self.undone()

    def test_edit_then_rewrite_uses_the_unedited_text(self):
        import random
        self.a.edit_text([1])
        self.assertTrue(self.rows[1]["description"].startswith("d1 "))
        labels = self.a.rewrite([1], random.Random(1))
        self.assertEqual(len(labels), 2)
        self.assertEqual(labels[1], "A")                    # 1 was B
        other = next(i for i in labels if i != 1)
        self.assertEqual((self.rows[other]["title"], self.rows[other]["description"], self.rows[other]["role_family"]),
                         ("t1", "d1", "B"))
        self.assertTrue(all(c <= {"title", "description", "role_family"} for c in self.changed().values()))
        self.undone()

    def test_expire_moves_only_the_deadline(self):
        self.a.expire([5], dt.datetime(2026, 12, 25, tzinfo=dt.timezone.utc))
        self.assertEqual(self.a.still_eligible([5]), 77)
        self.assertIn("is_open AND deadline > now() AND id IN (5)", self.pg.log[-1])
        self.assertEqual(self.changed(), {5: {"deadline"}})
        self.undone()

    def test_revoke_groups_closes_the_most_frequent_company_of_each_query(self):
        # companies: 1,4,7,10 -> 1; 2,5,8,11 -> 2; 3,6,9,12 -> 0. A tie goes to the lowest id.
        self.rows[7]["is_open"] = self.before[7]["is_open"] = "false"
        closed = self.a.revoke_groups([[1, 4, 2], [10, 1, 3], [1, 2]])
        self.assertEqual(closed, [1, 4, 10])
        self.assertEqual(set(self.changed()), {1, 4, 10})
        self.undone()

    def test_traffic_is_undone_after_a_hard_kill(self):
        from domains.jobmarket.e4.adapter import Adapter
        with tempfile.TemporaryDirectory() as tmp:
            Adapter(self.pg, journal=Path(tmp) / "undo.jsonl").traffic(0.2)
            Adapter(self.pg, journal=Path(tmp) / "undo.jsonl").recover()
        self.assertEqual(self.rows, self.before)
        self.assertTrue(self.pg.log[-1].startswith("DELETE FROM jobmarket.applications WHERE id > 77"))

    def test_traffic_is_undone(self):
        self.a.traffic(0.2)
        self.assertTrue(self.changed() and all(c == {"priority"} for c in self.changed().values()))
        self.assertTrue(any("INSERT INTO jobmarket.applications" in q for q in self.pg.log))
        self.undone()
        self.assertTrue(any(q.startswith("DELETE FROM jobmarket.applications WHERE id > 77") for q in self.pg.log))


class FakeAdapter:
    """Records the order of what the protocol does. Time only moves in sleep() and in refreshes."""

    def __init__(self, held=None, lag=0):
        self.lag = dt.timedelta(seconds=lag)            # how far the source's clock is behind ours
        self.clock, self.did, self.held, self.dirty, self.at = NOW, [], held, False, None

    def expire(self, keys, at):
        self.did.append("expire")
        self.dirty, self.at = True, at

    def indexed(self, keys):
        return len(keys) if self.held is None else self.held

    def still_eligible(self, keys):
        return len(keys) if self.clock < self.at + self.lag else 0

    def revoke_groups(self, hits):
        self.did.append("revoke")
        self.dirty = True
        return [1, 2]

    def restore(self):
        self.did.append("restore")
        self.dirty = False


class Extra(unittest.TestCase):
    def run_step(self, step, adapter, refresh_seconds=60, fail_pool=False):
        import random

        def move(seconds):
            adapter.clock += dt.timedelta(seconds=seconds)

        def refresh(name):
            adapter.did.append(name)
            move(refresh_seconds)

        def pool(name):
            adapter.did.append((name, adapter.clock))
            if fail_pool:
                raise RuntimeError("pool failed")
        self.notes = []
        step(e4_fusion.Steps(adapter=adapter, pool=pool, note=lambda **kw: self.notes.append(kw),
                             gold=lambda: refresh("gold"), index=lambda: refresh("index"),
                             now=lambda: adapter.clock, sleep=move), random.Random(1), [[1, 2, 3], [4, 5, 6]])

    def test_expiry_records_after_the_deadline_without_rebuilding_gold(self):
        a = FakeAdapter()
        self.run_step(e4_fusion.expiry, a)
        names = [d if isinstance(d, str) else d[0] for d in a.did]
        self.assertEqual(names, ["expire", "gold", "index", "S8", "restore", "gold", "index"])
        self.assertGreater(next(d[1] for d in a.did if d[0] == "S8"), a.at)
        self.assertEqual(self.notes[0]["event"], "S8")

    def test_expiry_aborts_when_the_refresh_outlasts_the_deadline(self):
        a = FakeAdapter()
        with self.assertRaisesRegex(RuntimeError, "deadline|expir"):
            self.run_step(e4_fusion.expiry, a, refresh_seconds=300)
        self.assertNotIn("S8", [d[0] for d in a.did if isinstance(d, tuple)])
        self.assertEqual(a.did.count("restore"), 1)

    def test_expiry_aborts_when_the_index_lacks_an_entity(self):
        a = FakeAdapter(held=1)
        with self.assertRaises(RuntimeError):
            self.run_step(e4_fusion.expiry, a)
        self.assertEqual([d for d in a.did if isinstance(d, tuple)], [])
        self.assertFalse(a.dirty)

    def test_expiry_waits_for_the_clock_of_the_source(self):
        a = FakeAdapter(lag=30)
        self.run_step(e4_fusion.expiry, a)
        self.assertGreaterEqual(next(d[1] for d in a.did if d[0] == "S8"), a.at + a.lag)
        a = FakeAdapter(lag=3600)
        with self.assertRaisesRegex(RuntimeError, "still eligible"):
            self.run_step(e4_fusion.expiry, a)
        self.assertFalse([d for d in a.did if isinstance(d, tuple)])

    def test_closure_restores_even_if_recording_fails(self):
        a = FakeAdapter()
        with self.assertRaises(RuntimeError):
            self.run_step(e4_fusion.bulk_closure, a, fail_pool=True)
        self.assertFalse(a.dirty)

    def test_closure_order(self):
        a = FakeAdapter()
        self.run_step(e4_fusion.bulk_closure, a)
        self.assertEqual([d if isinstance(d, str) else d[0] for d in a.did],
                         ["revoke", "gold", "S9", "restore", "gold", "index"])

    def test_stale_hits_are_divided_by_ten_slots_even_when_fewer_are_filled(self):
        self.assertEqual(e4_analyze.stale_share([1, 2, 3, 4, 5, 6], {1, 2, 3, 4, 5}), 0.1)


class Interruptions(unittest.TestCase):
    """A build that fails once must not cost a whole run, and must not pass unnoticed either."""

    def refresh(self, outcomes, wrong):
        builds, checks = iter(outcomes), iter(wrong)

        def cli(*args):
            if not next(builds):
                raise RuntimeError("mosaic.py dbt failed (1)")
        out = io.StringIO()
        with mock.patch.object(e4_fusion, "_cli", cli), mock.patch.object(e4_fusion.time, "sleep"), \
                mock.patch("tools.trino.scalar", lambda sql: next(checks)), contextlib.redirect_stdout(out):
            e4_fusion.refresh_gold(e4_adapter.Adapter(pg=object()))
        return out.getvalue()

    def test_a_failed_build_is_retried_and_reported(self):
        self.assertIn("failed", self.refresh([False, True], [0]))

    def test_gold_that_never_agrees_stops_the_run(self):
        with self.assertRaisesRegex(RuntimeError, "7 rows"):
            self.refresh([True] * 4, [7] * 4)
        with self.assertRaisesRegex(RuntimeError, "failed"):
            self.refresh([False] * 4, [])

    def test_the_measurement_counts_even_if_the_closing_cycle_fails(self):
        notes = []
        with mock.patch.object(e4_fusion, "_cli", side_effect=RuntimeError("cycle failed")):
            with self.assertRaises(RuntimeError), contextlib.redirect_stdout(io.StringIO()):
                e4_fusion.close_run("ecommerce", lambda **kw: notes.append(kw), 5)
        self.assertEqual(notes, [dict(event="finished", seconds=5)])


class Settings(unittest.TestCase):
    def test_a_pool_is_scored_with_the_settings_of_its_domain(self):
        row = pool([1, 2, 3], values={1: 1, 2: 2, 3: 3}, sql=[7, 8, 9])
        self.assertEqual(e4_analyze.settings(row), (60, 50, 1.0, 1.0))      # recorded before settings were
        row["fusion"] = {"rrf_k": 10, "depth": 3, "weights": {"sql": 1.0, "ann": 3.0}}
        self.assertEqual(e4_analyze.settings(row), (10, 3, 1.0, 3.0))
        self.assertEqual(e4_analyze.ranking(row, "weighted")[:3], [1, 2, 3])
        self.assertEqual(e4_analyze.ranking(row, "weighted", alpha=9, beta=1)[:3], [7, 8, 9])


class Hypotheses(unittest.TestCase):
    """Each new hypothesis can fail (ADR 0012, section D)."""

    def test_each_one_can_be_refuted(self):
        judge = e4_analyze.new_hypotheses
        fw, narrow = "freshness_weighted", "rrf_narrow"
        good = {("S2", narrow, "stale"): 0, ("S2", fw, "stale"): 0, ("S7", fw, "wrong"): .01, ("S7", narrow, "wrong"): .1,
                ("S8", "rrf", "stale"): .1, ("S8", fw, "stale"): 0, ("S9", fw, "stale"): 0}
        sizes = {("S9", fw): 10}
        self.assertEqual([ok for _, ok, _ in judge(good, sizes)], [True] * 4)
        for name, key, value in (("H9", ("S2", narrow, "stale"), .1), ("H9", ("S2", fw, "stale"), .1),
                                 ("H10", ("S7", fw, "wrong"), .1), ("H11", ("S8", "rrf", "stale"), 0),
                                 ("H11", ("S8", fw, "stale"), .1), ("H12", ("S9", fw, "stale"), .1)):
            failed = [n for n, ok, _ in judge({**good, key: value}, sizes) if not ok]
            self.assertEqual(failed, [name], key)
        self.assertEqual([n for n, ok, _ in judge(good, {("S9", fw): 9}) if not ok], ["H12"])

    def test_scenarios_that_were_not_run_are_not_applicable(self):
        rows = e4_analyze.new_hypotheses({}, {})
        self.assertEqual({ok for _, ok, _ in rows}, {None})


class Pairs(unittest.TestCase):
    def test_counts_only_closed_hits_whose_open_twin_is_also_a_hit(self):
        # 1 and 2 are twins, 1 is closed; 3 is closed but its twin 4 is no hit; 5 and 6 are both closed.
        row = pool([1, 2, 3, 5, 6], rejected=[1, 3, 5, 6], live=[2, 4])
        twins = {1: 2, 2: 1, 3: 4, 4: 3, 5: 6, 6: 5}
        self.assertEqual(e4_analyze.twin_outcomes(row, [2, 1], twins), [(False, True)])
        self.assertEqual(e4_analyze.twin_outcomes(row, [2], twins), [(True, True)])


    def test_cases_come_from_every_scenario_in_which_gold_or_the_clock_knows(self):
        twins = {"r": {1: 2, 2: 1}}
        rows = [dict(pool([1, 2], rejected=[1], values={1: 1, 2: 2}, live=[2], scenario=name), run="r")
                for name in ("S1", "S2", "S7", "S8", "S9")]
        self.assertEqual(len(e4_analyze.twin_cases(rows, "freshness_weighted", twins)), 3)


class Domains(unittest.TestCase):
    def test_the_command_line_names_no_domain_but_the_default(self):
        text = (ROOT / "mosaic.py").read_text(encoding="utf-8")
        self.assertFalse('"jobmarket"' in text)

    def test_every_query_is_labelled_and_wording_is_complete(self):
        self.assertTrue({"ecommerce", "jobmarket"} <= set(e4_adapter.domains()))
        for domain in e4_adapter.domains():
            queries = e4_adapter.load_queries(domain)
            self.assertTrue(queries and all(q["text"] and q["leaf"] for q in queries))
            wording = e4_adapter.load_wording(domain)
            self.assertTrue({"titles", "label_metric", "s7_text", "live_relation", "limits"} <= set(wording))
            extra = {"S8", "S9"} - e4_adapter.load_class(domain).supports
            self.assertEqual(set(e4_analyze.SCENARIOS) - extra, set(wording["titles"]))


if __name__ == "__main__":
    unittest.main()
