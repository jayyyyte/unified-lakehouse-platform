"""Local demo API. Bind only to loopback on the host."""
import datetime as dt
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from mosaic_platform.runtime import db
from mosaic_platform.freshness.__main__ import collect, report
from mosaic_platform.freshness.register import DOMAINS_DIR
from mosaic_platform.retrieval.__main__ import fetch, rank
from mosaic_platform.retrieval import fusion
from mosaic_platform.retrieval.fusion import POLICIES
from mosaic_platform.spec.retrieval_spec import load

from .compare import compare


def query_input(body):
    """(domain, text) of a search request."""
    domain, text = body.get("domain", "ecommerce"), body["text"]
    if not isinstance(domain, str) or not domain.isidentifier():
        raise ValueError("invalid domain")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text required")
    return domain, text


def datasets(conn):
    """The registry's state of every dataset, with its domain and the search channel it feeds."""
    known = {name: (domain, kind) for name, domain, kind in
             conn.execute("SELECT dataset_id, domain, kind FROM platform.datasets")}
    roles = {}
    for domain in {d for d, _ in known.values() if d}:
        spec = load(DOMAINS_DIR, domain)
        roles[spec.channels["sql"]["dataset"]] = "sql"
        roles[spec.index(spec.channels["ann"]["index"]).target.id] = "ann"
    return [dict(dataset=r["dataset"], domain=known[r["dataset"]][0], kind=known[r["dataset"]][1],
                 role=roles.get(r["dataset"]), state=r["state"], sla=r["sla"],
                 complete_lag_seconds=r["complete_lag_seconds"],
                 last_change_seconds=(dt.datetime.now(dt.timezone.utc) - r["watermark_ts"]).total_seconds()
                 if r["watermark_ts"] else None)
            for r in report(conn)]


class Handler(BaseHTTPRequestHandler):
    def send(self, status, data, mime="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            return self.send(200, Path(__file__).with_name("index.html").read_bytes(), "text/html")
        if path == "/datasets":
            with db.pg(db.PLATFORM_DB) as conn:
                return self.send(200, datasets(conn))
        if path in ("/watermarks", "/freshness"):
            with db.pg(db.PLATFORM_DB) as conn:
                rows = report(conn)
            if path == "/freshness":
                for row in rows:
                    row.pop("detail")
            return self.send(200, rows)
        self.send(404, {"error": "unknown endpoint"})

    def do_POST(self):
        path = urlparse(self.path).path
        if self.headers.get_content_type() != "application/json":
            return self.send(415, {"error": "JSON required"})
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).hostname not in ("127.0.0.1", "localhost"):
            return self.send(403, {"error": "local requests only"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                raise ValueError("invalid body length")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("expected object")
            if path == "/query":
                domain, text = query_input(body)
                policy = body.get("policy", "freshness_weighted")
                if policy not in POLICIES:
                    raise ValueError(f"invalid policy: {policy}")
                spec = load(DOMAINS_DIR, domain)
                data = fetch(spec, text, policy)
                return self.send(200, {"ages": data["ages"], "timings_ms": data["timings"],
                                       "hits": rank(spec, data, policy)})
            if path == "/compare":
                domain, text = query_input(body)
                spec = load(DOMAINS_DIR, domain)
                data = fetch(spec, text, "freshness_weighted")
                return self.send(200, dict(compare(spec.fusion, data, fusion), timings_ms=data["timings"]))
            if path == "/collect":
                with db.pg(db.PLATFORM_DB) as conn:
                    collect(conn, "cdc")
                return self.send(200, {"collected": "cdc"})
            if path == "/stockout":
                if self.headers.get("X-Mosaic-Demo") != "stockout":
                    return self.send(403, {"error": "requires X-Mosaic-Demo header"})
                raw_id = body["product_id"]
                if isinstance(raw_id, bool):
                    raise ValueError("invalid product_id")
                key = int(raw_id)
                with db.pg("ecommerce_md") as conn:
                    row = conn.execute("SELECT stock_qty FROM inventory WHERE product_id=%s "
                                       "FOR UPDATE", (key,)).fetchone()
                    if not row:
                        return self.send(404, {"error": "unknown key"})
                    conn.execute("UPDATE inventory SET stock_qty=0, updated_at=now() "
                                 "WHERE product_id=%s", (key,))
                return self.send(200, {"product_id": key, "previous_qty": row[0]})
            self.send(404, {"error": "unknown endpoint"})
        except (TypeError, ValueError, KeyError) as exc:
            self.send(400, {"error": str(exc)})
        except Exception as exc:
            self.log_error("%s", exc)
            self.send(500, {"error": "query failed, check service logs"})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
