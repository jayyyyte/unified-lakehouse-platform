"""The jobmarket corpus and its labelled queries (ADR 0012, M8-B1..B3)."""
import csv
import datetime as dt
import json
import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from domains.jobmarket.seed import generate as gen, load, vocab
from experiments.e4_adapter import load_queries

ROOT = Path(__file__).resolve().parents[1]
NOW = dt.datetime(2026, 12, 25, 9, 0, tzinfo=dt.timezone.utc)
FILES = ("companies", "job_postings", "candidates", "applications", "job_status_events")


def words(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))


class Corpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls._tmp.name) / "a"
        cls.counts = gen.generate(cls.dir, now=NOW)
        cls.t = {}
        for name in FILES:
            with (cls.dir / f"{name}.csv").open(encoding="utf-8", newline="") as fh:
                cls.t[name] = list(csv.DictReader(fh))
        cls.jobs = {int(r["id"]): r for r in cls.t["job_postings"]}
        cls.manifest = json.loads((cls.dir / "manifest.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_same_seed_and_now_give_identical_files(self):
        again, other = Path(self._tmp.name) / "b", Path(self._tmp.name) / "c"
        gen.generate(again, now=NOW)
        gen.generate(other, seed=1, now=NOW)
        for path in self.dir.iterdir():
            self.assertEqual(path.read_bytes(), (again / path.name).read_bytes(), path.name)
        self.assertNotEqual((self.dir / "job_postings.csv").read_bytes(), (other / "job_postings.csv").read_bytes())

    def test_sizes(self):
        self.assertEqual({k: len(self.t[k]) for k in FILES[:4]},
                         dict(companies=120, job_postings=2000, candidates=500, applications=3000))
        self.assertTrue(2300 <= len(self.t["job_status_events"]) <= 2700)
        self.assertEqual(self.counts, {k: len(v) for k, v in self.t.items()})
        self.assertEqual(self.manifest["counts"], self.counts)

    def test_keys_resolve_and_are_unique(self):
        ids = {k: {r["id"] for r in rows} for k, rows in self.t.items()}
        for name, rows in self.t.items():
            self.assertEqual(len(ids[name]), len(rows), name)
        for child, column, parent in (("job_postings", "company_id", "companies"), ("applications", "posting_id", "job_postings"),
                                      ("applications", "candidate_id", "candidates"),
                                      ("job_status_events", "posting_id", "job_postings")):
            self.assertTrue({r[column] for r in self.t[child]} <= ids[parent], (child, column))

    def test_families_and_agencies(self):
        families = Counter(r["role_family"] for r in self.jobs.values())
        self.assertEqual(set(families), set(vocab.FAMILIES))
        self.assertEqual(len(families), 24)
        self.assertGreaterEqual(min(families.values()), 40)
        agencies = {r["id"] for r in self.t["companies"] if r["industry"] == "Staffing"}
        self.assertEqual(len(agencies), 10)
        per_company = Counter(r["company_id"] for r in self.jobs.values())
        self.assertGreaterEqual(min(per_company[a] for a in agencies), 40)

    def test_pairs_are_near_duplicates_from_different_companies(self):
        pairs = self.manifest["pairs"]
        self.assertEqual((len(pairs), len({i for p in pairs for i in p})), (150, 300))
        for a, b in ((self.jobs[a], self.jobs[b]) for a, b in pairs):
            self.assertEqual(a["role_family"], b["role_family"])
            self.assertNotEqual(a["company_id"], b["company_id"])
            self.assertNotEqual(a["description"], b["description"])
            x, y = words(a["description"]), words(b["description"])
            self.assertGreaterEqual(len(x & y) / len(x | y), 0.8, (a["description"], b["description"]))

    def test_eligibility_and_deadlines(self):
        closed = [r for r in self.jobs.values() if r["is_open"] == "false"]
        self.assertTrue(0.08 <= len(closed) / 2000 <= 0.12)
        days = [(dt.datetime.fromisoformat(r["deadline"]) - NOW).total_seconds() / 86400 for r in self.jobs.values()]
        self.assertTrue(0.04 <= sum(d < 0 for d in days) / 2000 <= 0.06)
        self.assertTrue(all(180 <= d <= 540 for d in days if d >= 0))

    def test_facts_are_well_formed(self):
        for r in self.jobs.values():
            self.assertTrue(1 <= int(r["priority"]) <= 100)
            self.assertLess(int(r["salary_min"]), int(r["salary_max"]))
        self.assertTrue(all(r["email"].endswith("@example.invalid") for r in self.t["candidates"]))
        for rows in self.t.values():
            for value in (v for r in rows for v in r.values()):
                self.assertTrue(value.isascii() and not set(value) & set("\t\r\n"), value)

    def test_texts_are_not_mass_produced_copies(self):
        self.assertGreaterEqual(len({r["description"] for r in self.jobs.values()}), 1950)


class Loading(unittest.TestCase):
    def test_a_reload_upserts_what_changed_and_deletes_what_is_gone(self):
        sql = load.load_sql("companies", {"id": "bigint", "name": "text"})
        for part in ("ON CONFLICT", "IS DISTINCT FROM"):
            self.assertIn(part, sql)
        self.assertIn("DELETE FROM jobmarket.companies", load.delete_sql("companies"))
        self.assertNotIn("TRUNCATE", (ROOT / "domains/jobmarket/seed/load.py").read_text(encoding="utf-8").upper()
                         .replace("NEVER TRUNCATE", ""))

    def test_children_are_deleted_before_parents_and_inserted_after_them(self):
        script = load.script()
        for child, parent in (("job_postings", "companies"), ("applications", "job_postings"),
                              ("applications", "candidates"), ("job_status_events", "job_postings")):
            self.assertLess(script.index(f"INSERT INTO jobmarket.{parent} "), script.index(f"INSERT INTO jobmarket.{child} "))
            self.assertLess(script.index(f"DELETE FROM jobmarket.{child} "), script.index(f"DELETE FROM jobmarket.{parent} "))
        self.assertTrue(script.startswith("BEGIN;") and script.rstrip().endswith("COMMIT;"))


class Contract(unittest.TestCase):
    ALIVE = "is_open AND deadline > current_timestamp"

    def test_the_clock_is_read_when_a_query_runs(self):
        import yaml
        spec = yaml.safe_load((ROOT / "domains/jobmarket/retrieval.yaml").read_text(encoding="utf-8"))
        source = spec["embeddings"][0]["source"]
        for sql in (spec["channels"]["sql"]["query"], spec["channels"]["live"]["query"], source["eligible"]):
            self.assertIn(self.ALIVE, sql)
        self.assertNotIn("current_timestamp", (ROOT / "domains/jobmarket/gold/open_roles.sql").read_text(encoding="utf-8"))
        self.assertEqual(spec["fusion"]["depth"], 50)
        self.assertNotIn("role_family", source["text"])


class Queries(unittest.TestCase):
    def test_queries_are_labelled_and_cover_every_case(self):
        queries = load_queries("jobmarket")
        self.assertEqual(len({q["text"] for q in queries}), 40)
        self.assertEqual(Counter(q["kind"] for q in queries), dict(plain=24, confusable=6, synonym=6, twin=4))
        self.assertEqual({q["leaf"] for q in queries if q["kind"] == "plain"}, set(vocab.FAMILIES))
        self.assertTrue({q["leaf"] for q in queries} <= set(vocab.FAMILIES))


if __name__ == "__main__":
    unittest.main()
