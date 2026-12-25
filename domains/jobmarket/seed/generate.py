"""Generate the jobmarket corpus as CSV (ADR 0012, M8-B1 and M8-B2).

    python mosaic.py generate --domain jobmarket

Deterministic given (seed, now); both are in manifest.json, together with the pairs of
near-duplicate postings that E4 follows.

Deadlines lie 180 to 540 days ahead, which is longer than a real posting stays up. With realistic
ones the corpus would lose postings by itself between two measurements.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import vocab

SEED = 20261225
POSTINGS, PAIRS, COMPANIES, CANDIDATES, APPLICATIONS = 2_000, 150, 110, 500, 3_000
CLOSED, EXPIRED, REOPENED, PAIRS_HALF_CLOSED = 200, 100, 150, 40
AGENCY_SHARE = 0.3

COLUMNS = {
    "companies": ["id", "name", "industry"],
    "job_postings": ["id", "company_id", "title", "description", "is_open", "priority", "role_family", "seniority",
                     "location", "salary_min", "salary_max", "deadline"],
    "candidates": ["id", "email"],
    "applications": ["id", "posting_id", "candidate_id"],
    "job_status_events": ["id", "posting_id", "status"],
}


def _describe(parts) -> str:
    text = " ".join((parts["opening"], parts["tooling"], parts["closing"])).format(**parts["words"])
    return re.sub(r"\ba (?=[AEIi]|MLOps)", "an ", text)


def _posting(rng, family) -> dict:
    v = vocab.FAMILIES[family]
    level = rng.choices(list(vocab.SENIORITY), weights=[20, 40, 28, 12])[0]
    title = rng.choice(v["titles"])
    (a, b), skills = rng.sample(v["tasks"], 2), rng.sample(v["skills"], 4)
    salary = rng.randint(40, 90) * vocab.SENIORITY[level]
    parts = dict(opening=rng.choice(vocab.OPENINGS), tooling=rng.choice(vocab.TOOLING), closing=rng.choice(vocab.CLOSINGS),
                 words=dict(title=title, a=a, b=b, x=skills[0], y=skills[1], z=skills[2], place=rng.choice(v["settings"])))
    return dict(title=title if level == "Mid" else f"{level} {title}", role_family=family, seniority=level,
                location=rng.choice(vocab.LOCATIONS), salary_min=int(salary) * 1000,
                salary_max=int(salary * rng.uniform(1.1, 1.4)) * 1000 + 1000, priority=rng.randint(1, 100),
                description=_describe(parts), _parts=parts, _spare=skills[3])


def _twin(rng, original) -> dict:
    """The same job advertised by somebody else: one tool differs, and so may every fact."""
    parts = dict(original["_parts"], words=dict(original["_parts"]["words"], z=original["_spare"]))
    return dict(original, description=_describe(parts), location=rng.choice(vocab.LOCATIONS), priority=rng.randint(1, 100))


def _companies(rng) -> list[dict]:
    names = [f"{a} {b}" for a in vocab.NAME_A for b in vocab.NAME_B]
    rng.shuffle(names)
    rows = [dict(name=n, industry=rng.choice(vocab.INDUSTRIES)) for n in names[:COMPANIES]]
    rows += [dict(name=f"{n} Staffing", industry="Staffing") for n in vocab.AGENCY]
    return [dict(id=i, **row) for i, row in enumerate(rows, 1)]


def generate(out: Path, seed: int = SEED, now: datetime | None = None) -> dict[str, int]:
    rng = random.Random(seed)
    now = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    out.mkdir(parents=True, exist_ok=True)
    companies = _companies(rng)
    agencies = [c["id"] for c in companies if c["industry"] == "Staffing"]
    employers = [c["id"] for c in companies if c["industry"] != "Staffing"]
    # An agency advertises few kinds of jobs, so one client pulling out can hit many results of one query.
    families = list(vocab.FAMILIES)
    recruits = {f: [agencies[i % 10], agencies[(i + 3) % 10]] for i, f in enumerate(families)}

    def company(family, other_than=None):
        while True:
            pick = rng.choice(recruits[family] if rng.random() < AGENCY_SHARE else employers)
            if pick != other_than:
                return pick

    groups, seen = [], set()                         # one posting, or two that are near-duplicates
    n = 0
    while n < POSTINGS - PAIRS:
        family = families[n % len(families)]
        post = _posting(rng, family)
        if post["description"] in seen:
            continue
        seen.add(post["description"])
        post["company_id"] = company(family)
        group = [post]
        if n < PAIRS:
            group.append(dict(_twin(rng, post), company_id=company(family, post["company_id"])))
            seen.add(group[1]["description"])
        groups.append(group)
        n += 1
    postings = [p for g in groups for p in g]
    ids = rng.sample(range(1, POSTINGS + 1), POSTINGS)
    for p, i in zip(postings, ids):
        p["id"] = i
    pairs = sorted(sorted(p["id"] for p in g) for g in groups if len(g) == 2)

    single = [g[0]["id"] for g in groups if len(g) == 1]
    half = [rng.choice(pair) for pair in rng.sample(pairs, PAIRS_HALF_CLOSED)]
    closed = {*half, *rng.sample(single, CLOSED - PAIRS_HALF_CLOSED)}
    expired = set(rng.sample(sorted(set(single) - closed), EXPIRED))
    for p in postings:
        p["is_open"] = "false" if p["id"] in closed else "true"
        days = -rng.uniform(1, 60) if p["id"] in expired else rng.uniform(181, 539)
        p["deadline"] = (now + timedelta(days=days)).replace(microsecond=0).isoformat()
    postings.sort(key=lambda p: p["id"])

    reopened = set(rng.sample([p["id"] for p in postings if p["id"] not in closed], REOPENED))
    history = [(p["id"], s) for p in postings
               for s in (["open", "closed"] if p["id"] in closed else ["open", "closed", "reopened"]
                         if p["id"] in reopened else ["open"])]
    tables = {
        "companies": companies,
        "job_postings": postings,
        "candidates": [dict(id=i, email=f"candidate{i}@example.invalid") for i in range(1, CANDIDATES + 1)],
        "applications": [dict(id=i, posting_id=rng.randint(1, POSTINGS), candidate_id=rng.randint(1, CANDIDATES))
                         for i in range(1, APPLICATIONS + 1)],
        "job_status_events": [dict(id=i, posting_id=p, status=s) for i, (p, s) in enumerate(history, 1)],
    }
    for name, rows in tables.items():
        with (out / f"{name}.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, COLUMNS[name], extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    counts = {name: len(rows) for name, rows in tables.items()}
    (out / "manifest.json").write_text(json.dumps(dict(seed=seed, now=now.isoformat(), counts=counts, pairs=pairs)),
                                       encoding="utf-8", newline="\n")
    return counts


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=Path(".seed/jobmarket"))
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--now", type=datetime.fromisoformat, help="clock anchor, ISO 8601; default: current UTC")
    a = p.parse_args()
    now = a.now.replace(tzinfo=timezone.utc) if a.now and a.now.tzinfo is None else a.now
    for name, n in generate(a.out, a.seed, now).items():
        print(f"  {name:<18} {n:>6,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
