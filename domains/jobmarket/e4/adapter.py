"""How E4 changes the jobmarket source, and puts it back."""
import json
import random
import time
from collections import Counter

from experiments import e4_adapter

EDIT = " Applications are reviewed every week."    # true of any posting, says nothing about the work
S = "jobmarket"
CORPUS = e4_adapter.ROOT / ".seed" / S / "manifest.json"


class Adapter(e4_adapter.Adapter):
    build = "+open_roles"
    live_relation = f"{S}.job_postings"
    supports = frozenset({"S8", "S9"})
    # Both directions: a posting that never arrived and one that was deleted count as well.
    mismatch_sql = (
        f"SELECT count(*) FROM iceberg.gold.open_roles g FULL OUTER JOIN postgresql.{S}.job_postings p ON g.posting_id=p.id "
        "WHERE g.posting_id IS NULL OR p.id IS NULL OR " + " OR ".join(
            f"g.{c} IS DISTINCT FROM p.{c}" for c in ("title", "description", "is_open", "priority", "role_family",
                                                     "salary_min", "salary_max", "deadline")))

    def __init__(self, pg=None, journal=None):
        super().__init__(pg, journal)
        self.postings = self.track(
            f"{S}.job_postings", "id",
            {"title": "text", "description": "text", "role_family": "text", "is_open": "boolean", "priority": "integer",
             "salary_min": "integer", "salary_max": "integer", "deadline": "timestamptz"})
        self.last_application = None            # highest id before S5 added its own

    @property
    def dirty(self):
        return super().dirty or self.last_application is not None

    def recall(self, line):
        if self.last_application is None:
            self.last_application = int(line["last_application"])

    def undo_extra(self):
        if self.last_application is not None:
            self.pg.query(f"DELETE FROM {S}.applications WHERE id > {self.last_application}")
            self.last_application = None

    def labels(self):
        return {int(i): family for i, family in self.pg.query_rows(f"SELECT id, role_family FROM {S}.job_postings")}

    def pairs(self):
        found = json.loads(CORPUS.read_text(encoding="utf-8"))["pairs"]
        return {a: b for pair in found for a, b in (pair, pair[::-1])}

    def invalidate(self, keys):
        self.postings.set({key: {"is_open": False} for key in keys})

    def adjust(self, factors):
        before = self.postings.original(factors)
        self.postings.set({key: {c: round(int(before[int(key)][c]) * f) for c in ("salary_min", "salary_max")}
                           for key, f in factors.items()})

    def edit_text(self, keys):
        before = self.postings.original(keys)
        self.postings.set({key: {"description": before[int(key)]["description"] + EDIT} for key in keys})

    def rewrite(self, keys, rng):
        labels = self.labels()
        partner = e4_adapter.exchange(keys, labels, rng)
        before = self.postings.original(partner)
        self.postings.set({i: {c: before[j][c] for c in ("title", "description", "role_family")}
                           for i, j in partner.items()})
        return {i: labels[j] for i, j in partner.items()}

    def traffic(self, seconds):
        """People apply and postings are promoted, about 25 row changes per second."""
        rng, ids = random.Random(3), sorted(self.labels())
        self.last_application = int(self.pg.scalar(f"SELECT coalesce(max(id), 0) FROM {S}.applications"))
        self.remember([dict(last_application=self.last_application)])
        started, writes = time.monotonic(), 0
        while time.monotonic() - started < seconds:
            self.pg.query(f"INSERT INTO {S}.applications (id, posting_id, candidate_id) SELECT "
                          f"(SELECT max(id) FROM {S}.applications) + n, {rng.choice(ids)}, "
                          f"(SELECT min(id) FROM {S}.candidates) FROM generate_series(1, 15) n")
            self.postings.set({key: {"priority": rng.randint(1, 100)} for key in rng.sample(ids, min(10, len(ids)))})
            writes += 25
            time.sleep(max(0.0, min(seconds, writes / 25) - (time.monotonic() - started)))

    def expire(self, keys, at):
        """S8: these postings stay open, but only until `at`."""
        self.postings.set({key: {"deadline": at.isoformat()} for key in keys})

    def indexed(self, keys):
        """How many of these postings the vector index holds."""
        return int(self.pg.scalar(f"SELECT count(*) FROM {S}.role_embeddings "
                                  f"WHERE posting_id IN ({','.join(str(int(k)) for k in keys)})"))

    def still_eligible(self, keys):
        """How many of these postings the source still accepts, by its own clock."""
        return int(self.pg.scalar(f"SELECT count(*) FROM {S}.job_postings WHERE is_open AND deadline > now() "
                                  f"AND id IN ({','.join(str(int(k)) for k in keys)})"))

    def revoke_groups(self, hits):
        """S9: for each query, the company with most of its first ten hits withdraws every posting."""
        company = {int(i): int(c) for i, c in self.pg.query_rows(f"SELECT id, company_id FROM {S}.job_postings")}
        chosen = set()
        for row in hits:
            seen = Counter(company[key] for key in row[:10])
            chosen.add(min(seen, key=lambda c: (-seen[c], c)))
        rows = self.pg.query_rows(f"SELECT id FROM {S}.job_postings WHERE is_open AND "
                                  f"company_id IN ({','.join(map(str, sorted(chosen)))})")
        closed = sorted(int(i) for i, in rows)
        self.invalidate(closed)
        return closed
