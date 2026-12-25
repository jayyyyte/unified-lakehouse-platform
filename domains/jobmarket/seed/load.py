"""Make the jobmarket source equal to a generated corpus, through ordinary row changes.

    python -m domains.jobmarket.seed.load [--dir .seed/jobmarket]

Never TRUNCATE: Debezium skips such events by default and Silver only understands op=d, so
rows that are not in the new corpus would stay in Silver for good. Only rows that differ are
written, in one transaction, which also makes a second load of the same corpus free of events.
"""
from __future__ import annotations

import argparse
import csv
import subprocess
from pathlib import Path

from experiments.e4_adapter import forget
from .generate import COLUMNS

SCHEMA = "jobmarket"
TYPES = {"id": "bigint", "company_id": "bigint", "posting_id": "bigint", "candidate_id": "bigint", "is_open": "boolean",
         "priority": "integer", "salary_min": "integer", "salary_max": "integer", "deadline": "timestamptz"}
PARENTS_FIRST = ("companies", "candidates", "job_postings", "applications", "job_status_events")


def load_sql(table: str, columns: dict[str, str]) -> str:
    names = list(columns)
    rest = [c for c in names if c != "id"]
    return (f"INSERT INTO {SCHEMA}.{table} AS t ({', '.join(names)}) SELECT {', '.join(names)} FROM new_{table}\n"
            f"ON CONFLICT (id) DO UPDATE SET {', '.join(f'{c}=EXCLUDED.{c}' for c in rest)}\n"
            f"WHERE ({', '.join(f't.{c}' for c in rest)}) IS DISTINCT FROM ({', '.join(f'EXCLUDED.{c}' for c in rest)});\n")


def delete_sql(table: str) -> str:
    return f"DELETE FROM {SCHEMA}.{table} t WHERE NOT EXISTS (SELECT 1 FROM new_{table} n WHERE n.id = t.id);\n"


def _columns(table):
    return {c: TYPES.get(c, "text") for c in COLUMNS[table]}


def script(rows: dict[str, str] | None = None) -> str:
    """The psql script. `rows` maps a table to its CSV text, header included."""
    parts = ["BEGIN;\n"]
    for table in PARENTS_FIRST:
        parts.append(f"CREATE TEMP TABLE new_{table} ({', '.join(f'{c} {t}' for c, t in _columns(table).items())}) "
                     "ON COMMIT DROP;\n")
        if rows:
            parts.append(f"COPY new_{table} FROM STDIN WITH (FORMAT csv, HEADER true);\n{rows[table]}\\.\n")
    parts += [load_sql(t, _columns(t)) for t in PARENTS_FIRST]
    parts += [delete_sql(t) for t in reversed(PARENTS_FIRST)]
    return "".join(parts) + "COMMIT;\n"


def load(seed_dir: Path) -> None:
    from mosaic import _compose_cmd, docker_env
    from tools.dbsession import PostgresSession
    source = PostgresSession()
    rows = {t: (seed_dir / f"{t}.csv").read_text(encoding="utf-8") for t in PARENTS_FIRST}
    subprocess.run(_compose_cmd() + ["exec", "-T", "postgres", "psql", "-U", "cdc", "-d", source.database, "-q",
                                     "-v", "ON_ERROR_STOP=1"],
                   input=script(rows).encode(), check=True, env=docker_env())
    for table in PARENTS_FIRST:
        with (seed_dir / f"{table}.csv").open(encoding="utf-8", newline="") as fh:
            want = sum(1 for _ in csv.reader(fh)) - 1
        got = int(source.scalar(f"SELECT count(*) FROM {SCHEMA}.{table}"))
        print(f"  {table:<18} {got:>6,} rows")
        if got != want:
            raise RuntimeError(f"{table}: {got} rows at the source, {want} in the corpus")
    forget(SCHEMA)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dir", type=Path, default=Path(".seed/jobmarket"))
    load(p.parse_args().dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
