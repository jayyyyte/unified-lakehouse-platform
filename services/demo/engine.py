"""State and rules of the demo. No I/O of its own: `ops` (stack.py, or a fake in the tests) does it.

A stage is shown as knowing a change only after `ops` confirmed it: the event was found in Bronze,
Gold was compared with the source, the index was rebuilt from that Gold.
"""
import threading
import time

STEPS = {
    "gold": ["Waiting for the change to arrive in Bronze", "Building Silver and Gold, then comparing them with the source"],
    "index": ["Building a new index from Gold: checking for private data, turning text into vectors",
              "Reading back the text that was indexed"],
    "reset": ["Putting the source back", "Building Silver and Gold, then comparing them with the source",
              "Building a new index from Gold"],
}
ARRIVAL_TIMEOUT = 120
LAYERS = {"bronze": "Bronze", "silver": "Silver", "gold": "Gold", "vector": "Semantic index"}


class Busy(RuntimeError):
    """A job is running, so nothing else may start."""


class Rejected(ValueError):
    """The request makes no sense in the current state."""


class Unreachable(RuntimeError):
    """The search service or the lakehouse did not answer."""


class _Domain:
    def __init__(self, config):
        self.config = config
        self.indexed = {}               # key -> card, as Gold had it when the index was built
        self.clear()

    def clear(self):
        self.change, self.touched = None, set()
        self.bronze = self.gold = self.index = True


class Engine:
    def __init__(self, configs, ops, poll=2.0, arrival_timeout=ARRIVAL_TIMEOUT):
        self.ops, self.poll, self.arrival_timeout = ops, poll, arrival_timeout
        self.domains = {name: _Domain(config) for name, config in configs.items()}
        self.job, self.error = None, None
        self._gate = threading.Lock()               # guards job and every change
        self._registry, self._read_at = [], 0.0

    # ------------------------------------------------------------------ life cycle
    def prepare(self, say=print):
        for name, d in self.domains.items():
            say(f"  {name}: refreshing Gold and the index")
            recovered = self.ops.recover(name)
            if recovered:
                say(f"  {name}: put back {recovered} changes that an interrupted run had left")
            self.ops.await_current(name, changed=bool(recovered))
            d.indexed = self.ops.cards(name, "gold")

    def close(self):
        for name in self.domains:
            if self.ops.dirty(name):
                self.ops.restore(name)

    # --------------------------------------------------------------------- reading
    def _domain(self, name):
        if name not in self.domains:
            raise Rejected("unknown domain")
        return self.domains[name]

    def search(self, name, text):
        d = self._domain(name)
        if not isinstance(text, str) or not text.strip() or len(text) > 500:
            raise Rejected("type something to search, at most 500 characters")
        indexed = d.indexed                         # one index refresh may finish while we read
        found = self.ops.compare(name, text.strip())
        keys = sorted({r["key"] for rows in (*found["columns"].values(), found["demoted"]) for r in rows})
        live, gold = self.ops.cards(name, "live", keys), self.ops.cards(name, "gold", keys)

        def view(r):
            key = r["key"]
            at_index = indexed.get(key) or gold[key]
            ann, sql = r["ann"] or {}, r["sql"] or {}
            return dict(id=key, live=live[key], gold=gold.get(key) or at_index, index=at_index, evidence=r["evidence"],
                        wrong=wrong(live[key], at_index), rank=r["rank"], score=r["score"],
                        annRank=ann.get("rank"), annW=ann.get("weight", 0), annAdd=ann.get("adds", 0),
                        sqlRank=sql.get("rank"), sqlW=sql.get("weight", 0), sqlAdd=sql.get("adds", 0))
        out = {name: dict(results=[view(r) for r in rows], demoted=[]) for name, rows in found["columns"].items()}
        out["mosaic"]["demoted"] = [view(r) for r in found["demoted"]]
        return out

    def state(self):
        if time.monotonic() - self._read_at > 3:
            self._registry, self._read_at = self.ops.datasets(), time.monotonic()
        job = self.job
        return dict(job=job and dict(job, elapsed=time.monotonic() - job["started"]), error=self.error,
                    domains={name: self._view(name, d) for name, d in self.domains.items()})

    def _view(self, name, d):
        rows = [r for r in self._registry if r["domain"] in (name, None)]
        lag = {r["role"] or r["kind"]: r["complete_lag_seconds"] for r in rows if r["role"] or r["kind"] == "bronze"}
        silver = next((r["complete_lag_seconds"] for r in rows if r["dataset"] == d.config["silver"]), None)
        stages = [("source", 0, True), ("kafka", lag.get("bronze"), d.bronze), ("bronze", lag.get("bronze"), d.bronze),
                  ("silver", silver, d.gold), ("gold", lag.get("sql"), d.gold), ("index", lag.get("ann"), d.index)]
        phase = 0 if d.change is None else 1 if not d.gold else 2 if not d.index else 3
        order = list(LAYERS)
        return dict(phase=phase, change=d.change, travelling=not d.bronze,
                    stages=[dict(id=i, age=age, knows=knows) for i, age, knows in stages],
                    datasets=[dict(name=r["dataset"].removeprefix("iceberg.").removeprefix("postgres."), layer=LAYERS[r["kind"]],
                                   state=r["state"], last=r["last_change_seconds"], through=r["complete_lag_seconds"], sla=r["sla"])
                              for r in sorted(rows, key=lambda r: (order.index(r["kind"]), r["dataset"]))])

    # -------------------------------------------------------------------- changing
    def change(self, name, key, action):
        d = self._domain(name)
        if action not in ("sellout", "content"):
            raise Rejected("unknown action")
        if isinstance(key, bool) or not isinstance(key, int) or key not in d.indexed:
            raise Rejected(f"unknown {d.config['thing']}")
        if not self._gate.acquire(blocking=False):
            raise Busy("wait for the running step to finish")
        try:
            before = self.ops.cards(name, "live", [key])[key]
            if not before["available"]:
                raise Rejected(d.config["sellout"]["already"])
            if (key, action) in d.touched:
                raise Rejected("this content has already changed")
            avoid = {k for k, _ in d.touched}
            done = self.ops.change(name, key, action, avoid)
            after = self.ops.cards(name, "live", done["keys"])
            other = next((k for k in done["keys"] if k != key), None)
            d.touched |= {(k, action) for k in done["keys"]}
            d.change = dict(id=key, action=action, name=after[key]["name"], oldName=before["name"], live=after[key],
                            category=after[key]["category"], oldCategory=before["category"], oldStatus=before["status"],
                            swappedWith=d.indexed.get(other, {}).get("name"))
            d.bronze = d.gold = d.index = False
            self.error = None
            change = d.change
        finally:
            self._gate.release()
        threading.Thread(target=self._watch, args=(name, d, change, done["since"]), daemon=True).start()
        return change

    def _watch(self, name, d, change, since):
        """Tell when the change is really in Bronze."""
        end = time.monotonic() + self.arrival_timeout
        while d.change is change and time.monotonic() < end:
            try:
                if self.ops.arrived(name, change["action"], change["id"], since):
                    if d.change is change:
                        d.bronze = True
                    return
            except Exception as exc:                # one failed read is not an answer; ask again
                print(f"  reading Bronze failed: {exc}", flush=True)
            time.sleep(self.poll)

    def update(self, name, stage):
        d = self._domain(name)
        if stage == "gold":
            if d.change is None or d.gold:
                raise Rejected("Gold already has the latest change")
            self._start("gold", name, lambda: self._gold(name, d))
        elif stage == "index":
            if not d.gold:
                raise Rejected("update Gold first: the index reads from Gold")
            if d.index:
                raise Rejected("the index already matches Gold")
            self._start("index", name, lambda: self._index(name, d))
        else:
            raise Rejected("unknown stage")

    def reset(self):
        self._start("reset", None, self._reset)

    def _start(self, stage, name, work):
        if not self._gate.acquire(blocking=False):
            raise Busy("wait for the running step to finish")
        self.error = None
        self.job = dict(stage=stage, domain=name, steps=STEPS[stage], step=0, started=time.monotonic())

        def run():
            try:
                work()
            except Exception as exc:
                print(f"  {stage} failed: {exc}", flush=True)
                self.error = dict(stage=stage, message=str(exc)[:300])
            finally:
                self.job, self._read_at = None, 0.0
                self._gate.release()
        threading.Thread(target=run, daemon=True).start()

    def _step(self, number):
        self.job = dict(self.job, step=number)

    def _gold(self, name, d):
        end = time.monotonic() + self.arrival_timeout
        while not d.bronze:
            if time.monotonic() > end:
                raise RuntimeError("the change did not arrive in Bronze; check `python mosaic.py bronze`")
            time.sleep(self.poll / 4)
        self._step(1)
        self.ops.build_gold(name, changed=False)    # it retries until Gold agrees with the source
        d.gold = True

    def _index(self, name, d):
        self.ops.build_index(name)
        self._step(1)
        d.indexed = self.ops.cards(name, "gold")
        d.index = True

    def _reset(self):
        for name, d in self.domains.items():
            if d.change is None and not self.ops.dirty(name):
                continue
            self._step(0)
            self.ops.restore(name)
            d.bronze = d.gold = d.index = False
            self._step(1)
            self.ops.build_gold(name, changed=True)
            self._step(2)
            self.ops.build_index(name)
            d.indexed = self.ops.cards(name, "gold")
            d.clear()


def wrong(live, indexed):
    """Judged against the source, never against MOSAIC."""
    if not live["available"]:
        return "soldout"
    return "content" if live["category"] != indexed["category"] else None
