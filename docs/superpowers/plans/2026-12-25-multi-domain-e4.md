# Multi-domain E4 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run the same fusion experiment (E4) on `ecommerce` and `jobmarket`, the latter with a corpus large and hard enough to challenge retrieval and fusion.

**Architecture:** `experiments/` keeps the protocol, pool recording, scoring and report. Each domain supplies `domains/<domain>/e4/`: an adapter that changes and restores its own source, its labelled queries and its report wording. `jobmarket` also gets a deterministic corpus generator and a CDC-safe loader.

**Tech Stack:** Python standard library, `unittest`, PyYAML; the existing Trino, PostgreSQL, Debezium, dbt and `jobs` containers. No new dependency.

**Spec:** [ADR 0012](../../adr/0012-multi-domain-e4.md). The fusion formula and hypotheses H1-H8 come from [ADR 0011](../../adr/0011-evidence-based-fusion.md).

## Global Constraints

- Work on branch `feat/multi-domain-e4`. **The user makes every commit.** Each "Checkpoint" lists files and a message; do not run `git commit` or `git push`.
- The fusion formula is frozen: `platform/retrieval/fusion.py` must not change.
- `platform/` contains no domain vocabulary; `python mosaic.py check-abstraction` passes.
- All corpus text, queries, code and report text are English and ASCII.
- Do not edit `platform/`, `experiments/`, `domains/` or `pipelines/embeddings/` while a job runs: they are bind-mounted live.
- Never load `jobmarket` with `TRUNCATE`.
- Queries and hypotheses are fixed before the first measurement and not edited afterwards.
- Do not pipe a command whose exit code matters. Report failures as failures.

## Review Focus

1. The run is interrupted while rows are changed: every row returns to its original value, `deadline` included (Tasks 1, 5).
2. Building Gold and the index takes longer than the S8 lead time: the run aborts and never records a pool in which the index could not have held the entity (Task 6).
3. The volume still holds rows the new corpus does not contain: they disappear from Silver and Gold too (Task 4).
4. A policy returns fewer than ten results after a bulk closure: the report shows it, and stale-hit is still divided by ten (Task 6).
5. The ledger holds runs of two domains, or none for the one requested: reports never mix, and a missing run gives a clear message (Task 1).

## File Structure

| File | Responsibility |
|---|---|
| `experiments/e4_adapter.py` (new) | adapter contract, `ReversibleTable`, `load_adapter`, `load_queries`, `load_wording` |
| `experiments/e4_fusion.py`, `e4_analyze.py` | protocol and scoring, domain-free |
| `domains/<domain>/e4/adapter.py`, `queries.json`, `report.json` | everything E4 knows about one domain |
| `domains/jobmarket/seed/vocab.py`, `generate.py`, `load.py` (new) | vocabulary, CSV corpus, upsert and delete |
| `platform/retrieval/__main__.py` | `fetch()` also returns `values` |
| `tests/test_e4.py`, `tests/test_jobmarket_corpus.py` (new) | no stack needed |

---

### Task 1: Separate the domain from E4 without changing any number

**Files:** Create `experiments/e4_adapter.py`, `domains/ecommerce/e4/{adapter.py,report.json}`, `tests/test_e4.py`. Move `experiments/e4_queries.json` to `domains/ecommerce/e4/queries.json`. Modify `experiments/e4_fusion.py`, `experiments/e4_analyze.py`, `mosaic.py` (`e4` parser).

**Interfaces - produces:**

```python
class ReversibleTable:
    def __init__(self, pg, table: str, key: str, columns: dict[str, str], stamp: str | None = None): ...
        # columns: name -> PostgreSQL type; stamp: column set to now() on write, restored exactly
    def set(self, values: dict[int, dict[str, object]]) -> None   # saves originals once, batches of 20, checks RETURNING count
    def restore(self) -> None
    dirty: bool

class Adapter:                       # each domain's adapter.py defines `Adapter` with these members
    build: str                       # dbt selector, e.g. "+product_catalog"
    mismatch_sql: str                # Trino count of rows on which Gold and the source disagree
    live_relation: str               # "public.inventory": whose reads the cost phase counts
    supports: frozenset[str]         # subset of {"S8", "S9"}
    def __init__(self, pg=None): ...              # opens PostgresSession only when pg is None
    def labels(self) -> dict[int, str]
    def pairs(self) -> dict[int, int]             # near-duplicates; {} when the domain has none
    def invalidate(self, keys) -> None            # S1, S2, S4
    def adjust(self, factors: dict[int, float]) -> None                    # S3
    def edit_text(self, keys) -> None             # S6
    def rewrite(self, keys, rng) -> dict[int, str]                         # S7: new label per changed key
    def traffic(self, seconds: int) -> None       # S5
    def restore(self) -> None
    dirty: bool

load_adapter(domain: str) -> Adapter
load_queries(domain: str, root: Path | None = None) -> list[dict]          # text, leaf, optional kind
load_wording(domain: str) -> dict                 # titles, label_metric, s7_text, live_relation, limits
```

`report.json` holds verbatim every domain-specific sentence now in `e4_analyze.py`. In the container, `load_queries` reads `/opt/mosaic/domains`; adapters are only imported on the host.

- [ ] **Step 1:** Write tests in `tests/test_e4.py`, with a fake `pg` that records SQL and returns preset rows:

```python
def test_restore_writes_back_the_first_original_even_after_two_changes(self): ...
    # original 7; set 0, then set 3; restore() writes 7 and the original stamp; dirty is False
def test_set_rejects_a_partial_update(self):
    with self.assertRaises(RuntimeError): table.set({1: {"v": 0}, 2: {"v": 0}})   # fake returns one row
def test_quotes_in_text_are_escaped(self): ...       # "it's" reaches SQL as 'it''s'
def test_shared_files_name_no_domain(self):
    banned = r"product|sku|invento|payment|posting|recruiter|salary|vacancy|stock|pric|sold|employer|deadline"
    # no match, case-insensitive, in e4_fusion.py, e4_analyze.py, e4_adapter.py
def test_load_ignores_other_domains(self): ...       # two-domain ledger in a temp dir
def test_missing_domain_run_exits_with_its_name(self): ...   # SystemExit mentions "jobmarket"
```

- [ ] **Step 2:** Run `python -m unittest tests.test_e4 -v`. Expected: failures because `experiments.e4_adapter` does not exist.
- [ ] **Step 3:** Implement `e4_adapter.py` and the `ecommerce` adapter by moving `Source` and the SQL out of `e4_fusion.py`. S5 keeps calling `tools.loadgen.run` and stays unreversed.
- [ ] **Step 4:** Make the protocol and analysis generic. Add `--domain` (default `ecommerce`) to `mosaic.py e4`, and pass it to `--pool`, `--cost` and `--block`. Every new ledger and pool row has `domain`; a row without it is `ecommerce`. `load(domain)` filters both files. Reports: `e4_evidence_report.md` for `ecommerce`, otherwise `e4_evidence_report_<domain>.md`. `refresh_gold(adapter, changed=True)` uses `build` and `mismatch_sql`; its retry loop is unchanged.
- [ ] **Step 5:** Run `python -m unittest discover -s tests -v`. Expected: all pass.
- [ ] **Step 6:** Run `python mosaic.py e4 --analyze`, then `git diff --ignore-cr-at-eol --exit-code -- experiments/results/e4_evidence_report.md`. Expected: exit 0. Any difference is a refactoring bug.
- [ ] **Step 7: Checkpoint.** `refactor(e4): move everything ecommerce-specific behind a domain adapter`

### Task 2: Add the `rrf_narrow` baseline

**Files:** Modify `platform/retrieval/__main__.py`, `experiments/e4_fusion.py`, `experiments/e4_analyze.py`, `tests/test_e4.py`.

**Interfaces - produces:** `fetch()` result gains `values: dict[key, float | None] | None`, the SQL channel's ranking value of every entity in `facts`. Pool rows gain `values`. `narrowed(row) -> list[int] | None` in `e4_analyze.py`.

- [ ] **Step 1:** Write tests:

```python
def test_narrowed_ranks_only_eligible_index_hits_by_value_then_key(self):
    # ann 5,3,9,7; Gold rejects 9; values 5:10, 3:20, 7:10 -> [3, 5, 7]
def test_narrowed_puts_missing_values_last(self): ...
def test_old_pool_is_rebuilt_from_live_order_only_when_gold_agrees(self):
    # no "values": S2 -> hits by position in live; S1 and S5-before -> None
def test_rrf_narrow_drops_an_ineligible_first_hit(self): ...
    # 50 hits, the first ineligible in Gold: it is absent from the top ten
```

- [ ] **Step 2:** Run them. Expected: FAIL, `narrowed` is undefined.
- [ ] **Step 3:** Implement. `rrf_narrow` is plain `rrf` with `narrowed(row)` as the SQL list. Append it last to `POLICIES`; print `-` where it is `None`.
- [ ] **Step 4:** Run all tests and `python mosaic.py check-abstraction`. Expected: pass.
- [ ] **Step 5:** Run `python mosaic.py e4 --analyze`. Expected: only `rrf_narrow` rows and columns are new, S1 shows `-`, S2 stale-hit is 0.000 and all earlier numbers are unchanged.
- [ ] **Step 6: Checkpoint.** `feat(e4): add RRF over a narrowed candidate set as a baseline`

### Task 3: Generate the `jobmarket` corpus and its queries

**Files:** Create `domains/jobmarket/seed/{vocab.py,generate.py}`, `domains/jobmarket/e4/queries.json`, `tests/test_jobmarket_corpus.py`. Modify `mosaic.py` (`generate --domain`, default `ecommerce`) and `.gitignore` (add `.seed/jobmarket/`: the corpus is reproducible from its seed and `now`, and only `.seed/full/` is ignored today).

**Interfaces - produces:** `vocab.FAMILIES: dict[str, dict]`; `generate(out: Path, seed: int = 20261225, now: datetime | None = None) -> dict[str, int]`. It writes one CSV per table and `manifest.json` with `seed`, `now`, `counts` and `pairs` (`[[id, id], ...]`). Default output is `.seed/jobmarket`.

The 24 families: Data Engineering, Data Center Operations, Data Science, Business Intelligence, Machine Learning Engineering, Backend Development, Frontend Development, Mobile Development, Site Reliability, Information Security, Physical Security, Quality Assurance Testing, Manufacturing Quality Control, Embedded Systems, Network Engineering, UX Design, Interior Design, Technical Writing, Customer Support, Account Management, Accounting, Nursing, Warehouse Logistics, Civil Engineering.

Confusable pairs: Data Engineering / Data Center Operations, Information Security / Physical Security, Quality Assurance Testing / Manufacturing Quality Control, UX Design / Interior Design, Account Management / Accounting. Every family has at least two title variants; Site Reliability includes "Site Reliability Engineer" and "Production Engineer".

- [ ] **Step 1:** Write tests on a corpus generated in a temp dir with a fixed `now`:

```python
# same (seed, now) twice -> identical bytes in every file; another seed -> different postings
# counts: companies 120, job_postings 2000, candidates 500, applications 3000, job_status_events 2300..2700
# every foreign key resolves; ids are unique; 24 families, each with at least 40 postings
# 150 pairs; both sides share a family, differ in company, description token Jaccard >= 0.8
# closed share 0.08..0.12; expired share 0.04..0.06; every other deadline is now + 180..540 days
# priority is an integer in 1..100; salary_min < salary_max
# all text is ASCII without tab or newline; every email ends in "@example.invalid"
# 10 companies are agencies, each with at least 40 postings
# queries: 40 unique texts; kind counts plain 24, confusable 6, synonym 6, twin 4
# every query leaf is a family; the plain queries cover all 24 families
```

- [ ] **Step 2:** Run `python -m unittest tests.test_jobmarket_corpus -v`. Expected: FAIL, module missing.
- [ ] **Step 3:** Write the vocabulary and generator, following `tools/seed`: title, description and family are produced together; one `random.Random(seed)`; no module-level clock.
- [ ] **Step 4:** Write the 40 queries by hand as a job seeker would phrase them, without copying a full generated sentence.
- [ ] **Step 5:** Run the tests. Expected: pass. Read 20 random postings and fix any that do not read as a plausible job.
- [ ] **Step 6: Checkpoint.** `feat(jobmarket): generate a labelled corpus with hard retrieval cases`

### Task 4: Load the corpus through CDC and repair the demo

**Files:** Create `domains/jobmarket/seed/load.py`. Modify `domains/jobmarket/ddl/postgres.sql`, `gold/open_roles.sql`, `retrieval.yaml`, `demo.py`.

**Interfaces - produces:** `load_sql(table: str, columns: dict[str, str]) -> str` and `load(seed_dir: Path) -> None`.

- [ ] **Step 1:** Add tests to `tests/test_jobmarket_corpus.py`:

```python
# load_sql contains "ON CONFLICT", "IS DISTINCT FROM" and "DELETE FROM", and never "TRUNCATE"
# children are deleted before parents, parents are upserted before children
# retrieval.yaml: fusion.depth == 50; "is_open AND deadline > current_timestamp" appears in the
#   sql query, the live query and `eligible`; role_family is not in the embedded text
# open_roles.sql has no "current_timestamp"
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement in one transaction: COPY into temp tables, upsert changed rows, delete rows absent from the corpus. DDL uses `ADD COLUMN IF NOT EXISTS` for `companies.industry text` and, on `job_postings`, `role_family text, seniority text, location text, salary_min integer, salary_max integer, deadline timestamptz`; the four sample postings are removed. Gold exposes the new `job_postings` columns.
- [ ] **Step 4:** Rewrite `demo.py`: apply DDL, generate if absent, load, register the connector, then build until `mismatch_sql` returns 0. Take the **first index hit** for its query instead of id 1, close it, assert that the index still returns it and that `freshness_weighted` does not, then restore. `mismatch_sql` comes from Task 5's adapter; write that attribute here with a `FULL OUTER JOIN`, so missing and extra rows both count.
- [ ] **Step 5:** Run all unit tests. Expected: pass.
- [ ] **Step 6:** With Docker running: `python mosaic.py preflight`, `python mosaic.py up`, `python mosaic.py doctor`, then `python mosaic.py test-domain --domain jobmarket`. Expected: every exit code 0 and `PASS`.
- [ ] **Step 7:** Prove deletion: insert posting 999999 at the source, build, see it in Gold, run the loader, build, and see `_is_deleted = true` in Silver and no row in Gold.
- [ ] **Step 8: Checkpoint.** `feat(jobmarket): load the corpus through CDC and exercise it in the demo`

### Task 5: The `jobmarket` adapter

**Files:** Create `domains/jobmarket/e4/{adapter.py,report.json}`. Modify `tests/test_e4.py`.

**Interfaces - produces:** the Task 1 contract with `supports = {"S8", "S9"}`, plus:

```python
def expire(self, keys, at: datetime) -> None          # S8: sets deadline
def indexed(self, keys) -> int                        # how many of keys the index holds
def revoke_groups(self, hits: list[list[int]]) -> list[int]   # S9: returns the closed keys
```

- [ ] **Step 1:** Write tests with the fake `pg`:

```python
# invalidate -> is_open false; adjust scales salary_min and salary_max and leaves priority alone
# rewrite swaps title, description and role_family only with another family, and returns both new labels
# expire then restore gives back the original deadline
# revoke_groups takes the most frequent company in each query's first ten hits (tie: lowest id)
#   and closes each open posting of those companies once
# traffic, then restore: priorities are back and the inserted applications are gone
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement on `ReversibleTable`. `traffic` inserts applications and changes random priorities at about 25 operations per second. `pairs()` reads the corpus manifest.
- [ ] **Step 4:** Run all tests. Expected: pass.
- [ ] **Step 5: Checkpoint.** `feat(jobmarket): add the E4 adapter`

### Task 6: Scenarios S8 and S9, query kinds and H9-H12

**Files:** Modify `experiments/e4_fusion.py`, `experiments/e4_analyze.py`, `mosaic.py`, `tests/test_e4.py`.

**Interfaces - consumes:** Task 5's methods. **Produces:** `--only extra` (S0, S8, S9 and costs); `EXPIRY_LEAD = 420` seconds.

- [ ] **Step 1:** Write tests with a fake adapter, clock and refresh functions:

```python
# S8 raises RuntimeError and records no pool if the refresh ends after the expiry time
# S8 raises if indexed(keys) != len(keys)
# S8 records only after the expiry time, and does not rebuild Gold in between
# an exception inside S8 or S9 still calls restore()
# an adapter without "S8" and "S9" runs neither, and its report says "not applicable"
# a policy returning 6 results, 1 of them stale, has stale 0.1 and size 6
# each of H9-H12 yields "no" on a synthetic pool that violates it
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement, after S7 in every trial. **S8:** choose one of each query's first three hits, expire them at now + `EXPIRY_LEAD`, refresh Gold and the index, check `indexed`, wait until 5 s past expiry, record, restore, refresh both. **S9:** `revoke_groups`, refresh Gold, record, restore, refresh both. Log the changed keys.
- [ ] **Step 4:** Extend the report: S8 and S9 tables; nDCG (label) by `kind` for S0 and S2; for S2, among closed entities whose pair was also an index hit, how often the closed one is absent and the open one is in the top ten; H9-H12 exactly as in ADR 0012 section D. Report H10 per domain.
- [ ] **Step 5:** Run all tests, `check-abstraction`, and Task 1 Step 6 again. Expected: pass; the only `ecommerce` differences are `rrf_narrow`, "not applicable" and the new hypothesis rows.
- [ ] **Step 6: Checkpoint.** `feat(e4): measure expiry by clock and bulk closure`

### Task 7: Measure both domains

- [ ] **Step 1:** Confirm that the stack is healthy and nothing else writes: `python mosaic.py doctor`.
- [ ] **Step 2:** Smoke test: `python mosaic.py e4 --domain jobmarket --trials 1 --quick`, then `python mosaic.py e4 --trials 1 --quick`. Expected: both finish, and afterwards `mismatch_sql` is 0 and a before/after row hash of the changed source tables is equal. If one fails, use superpowers:systematic-debugging; do not touch the queries or hypotheses.
- [ ] **Step 3:** Ask the user to commit first, so that both runs use one recorded version of the code.
- [ ] **Step 4:** Run `python mosaic.py e4 --domain jobmarket`, then `python mosaic.py e4`. Expected: exit 0 and a `finished` event for each.
- [ ] **Step 5:** Check both reports against the ledger: 40 queries, 3 trials, no missing scenario.
- [ ] **Step 6: Checkpoint.** `docs(e4): add results for ecommerce and jobmarket`

### Task 8: Record the outcome

**Files:** Modify `docs/adr/0012-multi-domain-e4.md` (section F and status only), `docs/STATUS.md`, `docs/BUILD-LOG.md`, `docs/CHANGES-FROM-GR1.md`, `docs/RUNBOOK.md`, `docs/PROBLEM.md`, `CLAUDE.md`.

- [ ] **Step 1:** Fill section F with H1-H12 for both domains, refuted ones included, and one paragraph on where the domains disagree. Do not edit section D.
- [ ] **Step 2:** Update STATUS (finding 30, next step 1, M7 and M8), the command lists (`e4 --domain`, `generate --domain`) and the corpus description, in the existing Vietnamese style with English terms.
- [ ] **Step 3:** Check that every number in the docs appears in a report.
- [ ] **Step 4: Checkpoint.** Docs go to `main` after the code is merged: `docs: record the multi-domain E4 results`
