"""Per-connector Bronze proof, separately from business event time (ADR 0008)."""
import json
import os
import re
from urllib.request import urlopen

from mosaic_platform.runtime import db
from .register import DOMAINS_DIR


def topology():
    topics, beats = {}, set()
    for path in sorted(DOMAINS_DIR.glob("*/connectors/*.json")):
        doc = json.loads(path.read_text())
        cfg = doc["config"]
        match = re.search(r"insert\s+into\s+([\w.]+)", cfg.get("heartbeat.action.query", ""), re.I)
        for table in cfg["table.include.list"].split(","):
            topic = cfg["topic.prefix"] + "." + table.strip()
            if topic in topics:
                raise ValueError(f"duplicate topic {topic}")
            topics[topic] = doc["name"]
            if match and table.strip() == match.group(1):
                beats.add(topic)
    return topics, beats


def minimum(values):
    values = list(values)
    return min(values) if values and None not in values else None


def aggregate(rows, topics, beats):
    proof = dict.fromkeys(topics.values())
    events = []
    for topic, ts, change in rows:
        if topic not in topics:
            continue
        name = topics[topic]
        if change:
            stamp = db.parse_ts(change)
            if proof[name] is None or stamp > proof[name]:
                proof[name] = stamp
        if ts and topic not in beats:
            events.append(db.parse_ts(ts))
    return max(events, default=None), proof


def read(ds, topics, beats, anchor=None):
    at = ""
    if anchor:
        at = " FOR TIMESTAMP AS OF from_iso8601_timestamp('" + anchor.isoformat() + "')"
    _, rows = db.trino(f"SELECT topic, max({ds.row_timestamp_column}), "
                       f"max({ds.row_timestamp_column}) FILTER (WHERE op <> 'r') "
                       f"FROM {ds.relation}{at} GROUP BY topic")
    return aggregate(rows, topics, beats)


def offsets(names):
    base = os.environ["MOSAIC_CONNECT_URL"]
    result = {}
    for name in names:
        try:
            with urlopen(f"{base}/connectors/{name}/offsets", timeout=4) as response:
                result[name] = json.load(response)["offsets"]
        except (OSError, KeyError, ValueError) as exc:
            result[name] = {"error": str(exc)}
    return result
