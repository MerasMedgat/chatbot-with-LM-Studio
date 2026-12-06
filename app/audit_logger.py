# Audit log in JSON Lines format (one event per line).
# Every record also stores hash of previous record, so if someone edits
# or deletes a line in the middle, verify_chain() returns False.
#
# Not written to the log: raw user text, passwords/keys/tokens, PII.

import hashlib
import json
import re
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from app.privacy import mask_pii

FIRST_HASH = "0" * 64
REDACTED = "[REDACTED]"


class EventType(str, Enum):
    REQUEST_RECEIVED = "REQUEST_RECEIVED"
    PII_MASKED = "PII_MASKED"
    HUMAN_REVIEW_REQUESTED = "HUMAN_REVIEW_REQUESTED"
    HUMAN_REVIEW_RESOLVED = "HUMAN_REVIEW_RESOLVED"
    AI_RESPONSE_GENERATED = "AI_RESPONSE_GENERATED"
    GOVERNANCE_CONTROL_TRIGGERED = "GOVERNANCE_CONTROL_TRIGGERED"


SECRET_KEYS = re.compile(r"pass(word|wd)?|secret|token|api[_-]?key|authorization|cookie|session",
                         re.IGNORECASE)
SECRET_VALUES = re.compile(r"\b(sk-[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{20,}|Bearer\s+\S+)")


def clean(value):
    # removes secrets and masks PII in everything we are going to log
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            out[k] = REDACTED if SECRET_KEYS.search(str(k)) else clean(v)
        return out
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, str):
        value = SECRET_VALUES.sub(REDACTED, value)
        return mask_pii(value).text
    return value


def make_hash(prev_hash, body):
    s = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256((prev_hash + s).encode("utf-8")).hexdigest()


class AuditLogger:
    def __init__(self, path="logs/audit.jsonl"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.last_hash = FIRST_HASH
        for rec in self.records():  # continue chain if file already exists
            self.last_hash = rec["hash"]

    def log(self, event, request_id=None, **details):
        body = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "event": EventType(event).value,
            "request_id": request_id,
            "details": clean(details),
        }
        record = dict(body)
        record["prev_hash"] = self.last_hash
        record["hash"] = make_hash(self.last_hash, body)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.last_hash = record["hash"]
        return record

    def records(self):
        if not self.path.exists():
            return
        with self.path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)

    def events_for(self, request_id):
        return [r["event"] for r in self.records() if r["request_id"] == request_id]

    def verify_chain(self):
        prev = FIRST_HASH
        for rec in self.records():
            body = {k: rec[k] for k in ("ts", "event", "request_id", "details")}
            if rec["prev_hash"] != prev or rec["hash"] != make_hash(prev, body):
                return False
            prev = rec["hash"]
        return True
