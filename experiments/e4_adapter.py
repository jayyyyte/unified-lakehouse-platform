"""What E4 needs from a domain (ADR 0012, M8-C1).

`domains/<domain>/e4/` holds everything the experiment knows about one domain:

    adapter.py     class Adapter: how to change, and put back, the live source
    queries.json   hand-written queries, each with the label of its right answers
    queries_confirm.json   a second, disjoint set for claims first seen on the first one (ADR 0013)
    report.json    the sentences of the report that only make sense for this domain

Two limits every domain shares: entity keys are integers, and the relation that decides whether
an entity is eligible lives in PostgreSQL.
"""
from __future__ import annotations

import importlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NULL = r"\N"
BATCH = 20                          # rows per statement; the text travels on a command line


def domains() -> list[str]:
    return sorted(p.parents[1].name for p in (ROOT / "domains").glob("*/e4/adapter.py"))


def _read(domain, name, root=None):
    root = root or Path(os.environ.get("MOSAIC_DOMAINS_DIR") or
                        next(p for p in (ROOT / "domains", Path("/opt/mosaic/domains")) if p.is_dir()))
    return json.loads((root / domain / "e4" / name).read_text(encoding="utf-8"))


QUERY_SETS = {"main": "queries.json", "confirm": "queries_confirm.json"}


def load_queries(domain: str, root: Path | None = None, name: str = "main") -> list[dict]:
    return _read(domain, QUERY_SETS[name], root)["queries"]


def load_wording(domain: str) -> dict:
    return _read(domain, "report.json")


def load_class(domain: str) -> type["Adapter"]:
    return importlib.import_module(f"domains.{domain}.e4.adapter").Adapter


def journal_path(domain: str) -> Path:
    return ROOT / "experiments/results" / f"e4_undo_{domain}.jsonl"


def load_adapter(domain: str) -> "Adapter":
    return load_class(domain)(journal=journal_path(domain))


def forget(domain: str) -> None:
    """The whole source was just reloaded, so whatever an earlier run left behind is gone."""
    journal_path(domain).unlink(missing_ok=True)


class ReversibleTable:
    """Changes rows of one source table and remembers what they were before the first change."""

    def __init__(self, pg, table: str, key: str, columns: dict[str, str], stamp: str | None = None,
                 remember=None):
        self.remember = remember or (lambda lines: None)         # called before anything is written
        self.pg, self.table, self.key, self.stamp = pg, table, key, stamp
        self.columns = {**columns, **({stamp: "timestamptz"} if stamp else {})}
        self.saved: dict[int, dict] = {}

    @property
    def dirty(self) -> bool:
        return bool(self.saved)

    def original(self, keys) -> dict[int, dict]:
        """The rows as they were before this object touched them. NULL is the text \\N."""
        keys = [int(k) for k in keys]
        new = sorted(set(keys) - self.saved.keys())
        for start in range(0, len(new), 500):
            part = new[start:start + 500]
            fields = ", ".join(f"coalesce({c}::text, '{NULL}')" for c in self.columns)
            rows = self.pg.query_rows(f"SELECT {self.key}, {fields} FROM {self.table} "
                                      f"WHERE {self.key} IN ({','.join(map(str, part))})")
            if len(rows) != len(part) or any(len(r) != len(self.columns) + 1 for r in rows):
                raise RuntimeError(f"{self.table}: cannot save {len(part)} rows exactly")
            found = {int(k): dict(zip(self.columns, values)) for k, *values in rows}
            self.remember([dict(table=self.table, id=k, row=row) for k, row in found.items()])
            self.saved.update(found)
        return {k: self.saved[k] for k in keys}

    def set(self, values: dict[int, dict]) -> None:
        """values: {key: {column: new value}}, the same columns in every row."""
        values = {int(k): row for k, row in values.items()}
        self.original(values)
        self._write(values, "now()")

    def restore(self) -> None:
        self._write(self.saved, None)
        self.saved = {}

    def _literal(self, column, value) -> str:
        kind = self.columns[column]
        if value is None or value == NULL:
            return f"NULL::{kind}"
        return "'" + str(value).replace("'", "''") + f"'::{kind}"

    def _write(self, values, stamp) -> None:
        items = list(values.items())
        for start in range(0, len(items), BATCH):
            part = items[start:start + BATCH]
            names = list(part[0][1])
            rows = [[str(k), *(self._literal(c, row[c]) for c in names)] for k, row in part]
            if stamp and self.stamp:
                names, rows = [*names, self.stamp], [[*row, stamp] for row in rows]
            done = self.pg.query_rows(
                f"UPDATE {self.table} t SET {', '.join(f'{c}=v.n_{c}' for c in names)} "
                f"FROM (VALUES {', '.join('(' + ', '.join(row) + ')' for row in rows)}) "
                f"AS v({', '.join(['id', *(f'n_{c}' for c in names)])}) WHERE t.{self.key}=v.id RETURNING t.{self.key}")
            if len(done) != len(part):
                raise RuntimeError(f"{self.table}: changed {len(done)} of {len(part)} rows")


class Adapter:
    """The contract. A change is visible at the source when the method returns; restore() undoes all.

    What restore() needs is also written to `journal` before the first change, because a killed
    process or a stopped machine runs no `finally`. The next run puts it back with recover().
    """
    build = ""                                  # dbt selector that rebuilds what E4 reads
    mismatch_sql = ""                           # Trino: number of rows on which Gold and the source disagree
    live_relation = ""                          # schema.table whose reads the cost phase counts
    supports: frozenset = frozenset()           # optional scenarios: S8, S9

    def __init__(self, pg=None, journal: Path | None = None):
        self.journal = journal
        if pg is None:
            from tools.dbsession import PostgresSession
            pg = PostgresSession()
        self.pg = pg
        self.tables: list[ReversibleTable] = []

    @property
    def dirty(self) -> bool:
        return any(t.dirty for t in self.tables)

    def track(self, table, key, columns, stamp=None) -> ReversibleTable:
        self.tables.append(ReversibleTable(self.pg, table, key, columns, stamp, self.remember))
        return self.tables[-1]

    def remember(self, lines: list[dict]) -> None:
        if self.journal and lines:
            with self.journal.open("a", encoding="utf-8") as out:
                out.writelines(json.dumps(line) + "\n" for line in lines)
                out.flush()
                os.fsync(out.fileno())

    def recall(self, line: dict) -> None:
        """One journal line that is not a table row; for adapters that remember() more than rows."""
        raise ValueError(f"unknown journal line {line}")

    def undo_extra(self) -> None:
        """Undo what is not a changed row of a tracked table."""

    def recover(self) -> int:
        """Put back what a killed run left changed. Returns the number of journal lines used."""
        if not self.journal or not self.journal.is_file():
            return 0
        tables, used = {t.table: t for t in self.tables}, 0
        for text in self.journal.read_text(encoding="utf-8").splitlines():
            try:
                line = json.loads(text)
            except json.JSONDecodeError:        # torn by the kill, so the change it announces never happened
                break
            if "table" in line:
                tables[line["table"]].saved.setdefault(int(line["id"]), line["row"])
            else:
                self.recall(line)
            used += 1
        self.restore()
        return used

    def restore(self) -> None:
        """Every part is tried, so that one failure leaves as little changed as possible."""
        failed = []
        for undo in (*(t.restore for t in self.tables), self.undo_extra):
            try:
                undo()
            except RuntimeError as exc:
                failed.append(str(exc))
        if failed:
            raise RuntimeError("not restored: " + "; ".join(failed))
        if self.journal:
            self.journal.unlink(missing_ok=True)

    def labels(self) -> dict[int, str]:
        raise NotImplementedError

    def pairs(self) -> dict[int, int]:
        """Near-duplicates, both directions."""
        return {}

    def invalidate(self, keys) -> None:
        """S1, S2, S4: these entities stop being eligible."""
        raise NotImplementedError

    def adjust(self, factors: dict[int, float]) -> None:
        """S3: scale a fact that decides neither eligibility nor the embedded text."""
        raise NotImplementedError

    def edit_text(self, keys) -> None:
        """S6: append a sentence that says nothing about the entity."""
        raise NotImplementedError

    def rewrite(self, keys, rng) -> dict[int, str]:
        """S7: exchange the content with entities of another label. Returns every new label."""
        raise NotImplementedError

    def traffic(self, seconds: int) -> None:
        """S5: ordinary writes."""
        raise NotImplementedError


def exchange(keys, labels: dict[int, str], rng) -> dict[int, int]:
    """Partners for `rewrite`, both directions: each of `keys` with an entity of another label, so
    the collection as a whole keeps the same content."""
    chosen = {int(k) for k in keys}
    free = sorted(set(labels) - chosen)
    rng.shuffle(free)
    partner = {}
    for i in sorted(chosen):
        j = next(j for j in free if j not in partner and labels[j] != labels[i])
        partner[i], partner[j] = j, i
    return partner
