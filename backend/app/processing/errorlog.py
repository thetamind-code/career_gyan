"""The error log: every item a collection or upload could not use, with the reason and the raw data.

Two sources share one table (content_rejects):
  * "dataset" - items the provider (Apify) returned as errors, skipped before loading
  * "row"     - rows that failed cleaning/validation during ingest
Logging can be switched off; the counts on the batch are kept either way, only the per-item detail is not stored.
"""
import json

from ..db import DB, j

KEY = "error_log_enabled"
MAX_PER_BATCH = 5000
MAX_RAW = 20000   # characters of raw JSON kept per item


def enabled(db: DB) -> bool:
    return db.val("SELECT v FROM app_settings WHERE k=%s", (KEY,)) != "0"   # on unless explicitly switched off


def set_enabled(db: DB, on: bool) -> None:
    db.run("INSERT INTO app_settings (k, v) VALUES (%s,%s) ON DUPLICATE KEY UPDATE v=VALUES(v)", (KEY, "1" if on else "0"))
    db.commit()


def _raw(value) -> str | None:
    if value is None:
        return None
    text = j(value)
    if len(text) > MAX_RAW:   # keep it valid JSON: store a note and the start of the data
        return json.dumps({"truncated": True, "preview": text[:MAX_RAW]})
    return text


def record(db: DB, batch_id: int, entries: list[dict], source: str) -> int:
    """Store entries ({row_number, reason, raw_row}) for a batch. Returns how many were stored."""
    entries = entries[:MAX_PER_BATCH]
    if not entries:
        return 0
    db.many("INSERT INTO content_rejects (batch_id, row_num, raw_row, reason, source, created_at) VALUES (%s,%s,%s,%s,%s,NOW())",
            [(batch_id, e["row_number"], _raw(e.get("raw_row")), str(e["reason"])[:300], source) for e in entries])
    return len(entries)
