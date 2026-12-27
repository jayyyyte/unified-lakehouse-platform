"""The demo's real operations: the api container, Trino, the E4 adapters and the refresh commands."""
import json
import random
import threading
import urllib.error
import urllib.request

from experiments import e4_adapter, e4_fusion
from mosaic import host_port
from tools.trino import query_with_columns, scalar

from .engine import Unreachable


class Stack:
    def __init__(self, configs):
        self.configs = configs
        self.adapters = {name: e4_adapter.load_adapter(name) for name in configs}
        self.api = f"http://127.0.0.1:{host_port('API_PORT')}"
        self._rng = random.Random()

    # --------------------------------------------------------------------- reading
    def _call(self, path, body=None, timeout=60):
        request = urllib.request.Request(self.api + path, json.dumps(body).encode() if body is not None else None,
                                         {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"the search service answered {exc.code}") from exc
        except OSError as exc:
            raise Unreachable("the search service does not answer") from exc

    def compare(self, domain, text):
        return self._call("/compare", dict(domain=domain, text=text))

    def datasets(self):
        return self._call("/datasets")

    def collect(self):
        self._call("/collect", {})

    def cards(self, domain, source, keys=None):
        where = "" if keys is None else f" WHERE id IN ({','.join(str(int(k)) for k in keys) or 'NULL'})"
        try:
            names, rows = query_with_columns(f"SELECT * FROM ({self.configs[domain]['cards'][source]}) c{where}", timeout=60)
        except OSError as exc:
            raise Unreachable("Trino does not answer") from exc
        return {row[0]: dict(zip(names, row)) for row in rows}

    def arrived(self, domain, action, key, since):
        event = self.configs[domain]["events"][action]
        return bool(scalar(
            f"SELECT count(*) FROM iceberg.bronze.cdc_events WHERE topic = '{event['topic']}' AND op = 'u' "
            f"AND _src_ts >= from_unixtime({since - 1:.3f}) "           # events carry milliseconds only
            f"AND json_extract_scalar(record_key, '$.{event['key']}') = '{int(key)}'", timeout=60))

    # -------------------------------------------------------------------- changing
    def change(self, domain, key, action, avoid):
        adapter = self.adapters[domain]
        since = float(adapter.pg.scalar("SELECT extract(epoch FROM now())"))
        if action == "sellout":
            adapter.invalidate([key])
            return dict(keys=[key], since=since)
        labels = adapter.labels()
        while True:             # the partner follows from the seed, so it can be looked at before anything is written
            seed = self._rng.random()
            partner = e4_adapter.exchange([key], labels, random.Random(seed))
            if not avoid & (partner.keys() - {key}):
                break
        adapter.rewrite([key], random.Random(seed))
        return dict(keys=[key, partner[key]], since=since)

    def recover(self, domain):
        return self.adapters[domain].recover()

    def dirty(self, domain):
        return self.adapters[domain].dirty

    def restore(self, domain):
        self.adapters[domain].restore()

    def build_gold(self, domain, changed):
        e4_fusion.refresh_gold(self.adapters[domain], changed=changed)

    def build_index(self, domain):
        e4_fusion.refresh_index(domain)

    def await_current(self, domain, changed):
        pending = [changed]

        def refresh():
            self.build_gold(domain, changed=pending[0])
            pending[0] = False
            self.build_index(domain)
        e4_fusion.await_watermarks(domain, refresh, lambda **kw: None)


def sample_bronze(stack, stop: threading.Event, every=30):
    """The registry only advances when a collector runs, so sample Bronze while the demo is open."""
    while not stop.wait(every):
        try:
            stack.collect()
        except RuntimeError as exc:
            print(f"  sampling Bronze failed: {exc}", flush=True)
