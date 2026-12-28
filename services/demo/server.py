"""The demo's web server. Run through `python mosaic.py demo`.

Standard library only, loopback only. The browser can name an entity and one of two actions; no text
it sends reaches a write or a command line.
"""
import json
import os
import re
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .engine import Busy, Engine, Rejected, Unreachable

ROOT = Path(__file__).resolve().parents[2]
STATIC = Path(__file__).with_name("static")
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".woff2": "font/woff2"}
NEEDED = ("kafka", "kafka-connect", "minio", "mysql", "postgres", "spark", "trino")
PRIVATE = ("cards", "events", "silver")         # what the page does not need


def load_configs():
    return {p.parent.name: json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((ROOT / "domains").glob("*/demo.json"))}


def public(configs, mode):
    return dict(mode=mode, domains=[dict(id=name, **{k: v for k, v in c.items() if k not in PRIVATE})
                                    for name, c in configs.items()])


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"       # on Windows it would let a second server share the port

    def __init__(self, port, config, engine=None):
        super().__init__(("127.0.0.1", port), Handler)
        self.config, self.engine = config, engine


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, status, data, mime="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        """Refuse other pages and names that merely resolve to this machine."""
        allowed = {f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost")}
        origin = self.headers.get("Origin")
        if self.headers.get("Host") in allowed and (origin is None or urlparse(origin).netloc in allowed):
            return True
        self.answer(403, {"error": "local requests only"})
        return False

    def do_GET(self):
        if not self.local():
            return
        path = urlparse(self.path).path
        if path == "/demo/config":
            return self.answer(200, self.server.config)
        if path == "/demo/state" and self.server.engine:
            return self.guarded(self.server.engine.state)
        file = (STATIC / (path.lstrip("/") or "index.html")).resolve()
        if file.is_relative_to(STATIC.resolve()) and file.is_file() and file.suffix in MIME:
            return self.answer(200, file.read_bytes(), MIME[file.suffix])
        self.answer(404, {"error": "not found"})

    def do_POST(self):
        if not self.local():
            return
        if self.headers.get_content_type() != "application/json":
            return self.answer(415, {"error": "JSON required"})
        engine = self.server.engine
        calls = {} if engine is None else {
            "/demo/search": lambda b: engine.search(b.get("domain"), b.get("text")),
            "/demo/change": lambda b: engine.change(b.get("domain"), b.get("id"), b.get("action")),
            "/demo/update": lambda b: engine.update(b.get("domain"), b.get("stage")),
            "/demo/reset": lambda b: engine.reset()}
        call = calls.get(urlparse(self.path).path)
        if call is None:
            return self.answer(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                raise ValueError
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self.answer(400, {"error": "a small JSON object is required"})
        self.guarded(lambda: call(body))

    def guarded(self, call):
        try:
            status, data = 200, call()
        except Busy as exc:
            status, data = 409, {"error": str(exc)}
        except Rejected as exc:
            status, data = 400, {"error": str(exc)}
        except Unreachable:
            status, data = 502, {"error": "offline"}
        except Exception as exc:
            print(f"  {self.path}: {type(exc).__name__}: {exc}", flush=True)
            status, data = 500, {"error": "the request failed; see the console"}
        self.answer(status, {} if data is None else data)


def start_services():
    """Check the stack and start the search service without touching any other container."""
    import mosaic
    states = mosaic._service_states()
    down = [s for s in NEEDED if states.get(s, ("missing",))[0] != "healthy"]
    if down:
        raise SystemExit(f"not healthy: {', '.join(down)}. Run `python mosaic.py up` first.")
    # Compose would recreate PostgreSQL if this shell lacks the port override that `up` was given.
    published = subprocess.run([mosaic.docker_bin(), "port", "mosaic-postgres", "5432"], capture_output=True,
                               text=True, env=mosaic.docker_env()).stdout
    port = re.search(r":(\d+)\s*$", published, re.M)
    if port and int(port.group(1)) != mosaic.host_port("POSTGRES_PORT"):
        os.environ["POSTGRES_PORT"] = mosaic.docker_env()["POSTGRES_PORT"] = port.group(1)
    if mosaic.compose("up", "-d", "--no-deps", "--build", "--wait", "api", profiles=["console"]):
        raise SystemExit("the search service did not start; see `python mosaic.py logs api`")


def main(port=8500, sample=False):
    configs = load_configs()
    if sample:
        return serve(Server(port, public(configs, "sample")), "sample data, no stack needed")

    from experiments import source_lock
    source_lock.hold("demo")
    start_services()
    from .stack import Stack, sample_bronze
    stack = Stack(configs)
    engine, stop = Engine(configs, stack), threading.Event()
    server = Server(port, public(configs, "live"), engine)       # fail now if the port is taken
    try:
        engine.prepare()
        for name, config in configs.items():                          # load the model before the first visitor
            stack.compare(name, config["examples"][0])
        threading.Thread(target=sample_bronze, args=(stack, stop), daemon=True).start()
        return serve(server, "live data")
    finally:
        stop.set()
        changed = [name for name in configs if stack.dirty(name)]
        engine.close()
        if changed:
            print(f"  source restored: {', '.join(changed)}. Gold and the index follow at the next start.", flush=True)


def serve(server, note):
    print(f"\n  MOSAIC demo ({note}): http://127.0.0.1:{server.server_port}\n  Stop with Ctrl+C.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  stopping", flush=True)
    finally:
        server.server_close()
    return 0
