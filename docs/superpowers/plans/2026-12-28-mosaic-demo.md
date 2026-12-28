# MOSAIC Web Demo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `python mosaic.py demo` opens a local page that compares three searches on live data while the viewer changes the source and refreshes Gold and the index.

**Architecture:** A standard-library server on the host serves the page, changes the source through the E4 adapters and runs the existing refresh commands. The `api` container computes all three rankings from one read. Everything a domain needs to say is in `domains/<domain>/demo.json`.

**Tech Stack:** Python standard library, `unittest`, plain JavaScript from the Claude Design export. No new dependency.

**Spec:** [design](../specs/2026-12-28-mosaic-demo-design.md)

## Global Constraints

- `platform/`, `retrieval.yaml` and `experiments/e4_fusion.py:refresh_gold` do not change. `check-abstraction` passes.
- **The user makes every commit.** A checkpoint lists files and a message.
- UI text, code and console output are English and ASCII. Host code uses the standard library only and never imports `uuid`.
- The server binds `127.0.0.1`, port 8500, and holds the source lock while it runs.
- No stage may be shown as knowing a change unless the system confirmed it.

## Review Focus

1. The server is killed while a row is changed: the next start restores it before anything else (Task 3, live check 4 of the spec).
2. The Gold build fails or never agrees with the source: the page shows the error and Gold stays "old" (Task 3 test).
3. A second click while a job runs, or a change during a build: 409, nothing is written (Task 3 test).
4. The `api` container stops mid-demo: the page says "Not connected" and recovers (Task 4 test, browser).
5. Another web page posts to the local server: refused by `Host`, `Origin` and content type (Task 4 test).

## Files

| File | Responsibility |
|---|---|
| `services/api/compare.py` | pure: one `fetch()` result to three columns and the demoted list |
| `services/api/__main__.py` | routes `/compare`, `/datasets`, `/collect` |
| `experiments/source_lock.py` | one process at a time may change the source |
| `domains/*/demo.json` | names, examples, wording, card SQL, event topics |
| `services/demo/engine.py` | demo state, rules, jobs; no I/O of its own |
| `services/demo/stack.py` | the real operations: api, Trino, adapters, refresh commands |
| `services/demo/server.py` | HTTP, start-up and shutdown |
| `services/demo/static/*` | the page; `adapter.js` live, `adapter.sample.js` sample |
| `tests/test_demo.py` | everything above except `stack.py` |

---

### Task 1: Three columns from one read

**Files:** create `services/api/compare.py`; modify `services/api/__main__.py`; test `tests/test_demo.py`.

**Produces:**

```python
TOP = 5
def compare(spec_fusion: dict, data: dict, fusion) -> dict
# {"columns": {"semantic": [row], "rrf": [row], "mosaic": [row]}, "demoted": [row]}
# row: {"key", "rank" (None = removed), "score", "evidence", "ann": {"rank","weight","adds"}, "sql": same or None}
```

`fusion` is the fusion module, passed in so that the host tests can load it by path. `data` is the result of `fetch(spec, text, "freshness_weighted")`.

- [x] Tests: `rrf` and `mosaic` keys equal `e4_analyze.ranking(row, "rrf_narrow" / "fw_narrow")[:5]` on a pool with confirmed, changed and refuted hits; `semantic` equals the index order; a refuted hit is in `demoted` with `rank None`; a changed hit has weight `61/110` and its real rank; every `score` equals the sum of its `adds`; no demoted row is in the MOSAIC top 5.
- [x] Run `python -m unittest tests.test_demo`, expect failure; implement; expect pass.
- [x] Routes: `POST /compare {domain,text}` adds `timings_ms`; `GET /datasets` returns `dataset, domain, kind, role (sql|ann|null), state, sla, last_change_seconds, complete_lag_seconds`; `POST /collect` samples scope `cdc`.

Checkpoint: `feat(api): rank three methods from one read`

### Task 2: One writer at a time

**Files:** create `experiments/source_lock.py`; modify `experiments/e4_fusion.py` (`main`, not for `--analyze`), `domains/jobmarket/demo.py` (`main`).

**Produces:** `hold(name: str, port: int = 47653) -> socket`; raises `SystemExit` naming the problem when another process holds it.

- [x] Test: a second `hold` on the same port exits; after closing the first it succeeds.

Checkpoint: `feat(e4): let only one process change the source`

### Task 3: Demo state and jobs

**Files:** create `domains/ecommerce/demo.json`, `domains/jobmarket/demo.json`, `services/demo/engine.py`, `services/demo/stack.py`.

**Produces:**

```python
class Busy(Exception); class Rejected(ValueError)
class Engine:
    def __init__(self, configs: dict[str, dict], ops)
    def prepare(self) -> None                             # recover, refresh, snapshot the indexed text
    def search(self, domain, text) -> dict                # {"semantic","rrf","mosaic"}: {"results","demoted"}
    def change(self, domain, key, action) -> dict         # action: "sellout" | "content"
    def update(self, domain, stage) -> None               # stage: "gold" | "index"; returns at once
    def reset(self) -> None                               # returns at once
    def state(self) -> dict                               # {"job","error","domains"}
    def close(self) -> None                               # restore the source
class Stack:  # ops
    recover(domain) -> int;  dirty(domain) -> bool;  restore(domain)
    compare(domain, text) -> dict;  datasets() -> list[dict];  collect()
    cards(domain, source, keys=None) -> dict[int, dict]   # source: "live" | "gold"; {id,name,category,description,detail,status,available}
    change(domain, key, action, avoid: set) -> dict       # {"keys": [...], "since": epoch seconds}
    arrived(domain, action, key, since) -> bool           # the event is in Bronze
    build_gold(domain, changed: bool);  build_index(domain);  await_current(domain, refresh)
```

- [x] Tests with a fake `ops`: `wrong` is `soldout` when the source says not available, `content` when the category differs from the indexed one, else `None`; `phase` goes 0, 1, 2, 3; Kafka and Bronze know only after `arrived`; a failed build leaves Gold not knowing and sets `error`; index update before Gold is `Rejected`; a second job or a change during a job is `Busy`; unknown domain, key or action is `Rejected` and writes nothing; `reset` restores and returns to phase 0; both `demo.json` files have the same keys.
- [x] Implement, pass.

Checkpoint: `feat(demo): add demo state, jobs and domain wording`

### Task 4: Server and command

**Files:** create `services/demo/server.py`; modify `mosaic.py` (`demo [--sample] [--port 8500]`).

- [x] Tests over a real loopback socket: static files served, `..` refused; foreign `Host` or `Origin` is 403; non-JSON is 415; `Busy` is 409, `Rejected` 400, unreachable api 502; `/demo/config` lists both domains and the mode.
- [x] Start-up: hold the lock, use the port `mosaic-postgres` is really published on, start `api` with `--no-deps --build`, `prepare()`, listen, print the address. Ctrl+C restores the source.

Checkpoint: `feat(demo): serve the demo with mosaic.py demo`

### Task 5: The page

**Files:** create `services/demo/static/{index.html,app.js,render.js,styles.css,adapter.js,adapter.sample.js,fonts/}`.

- [x] Copy the export. `app.js` takes every domain word from `getConfig()`. Apply section 8 of the spec and the two fixed sentences of section 2. Remove opening states.
- [x] `--sample` in a browser: tour from start to end, both domains, "Why?", no console error.

Checkpoint: `feat(demo): add the web page`

### Task 6: Live verification

- [x] Spec section 9, steps 1 to 5, on both domains. Record times and anything that differs from the expected story.
- [x] RUNBOOK section, STATUS, CLAUDE.md commands.

Checkpoint: `docs(demo): record the live check and how to run it`
