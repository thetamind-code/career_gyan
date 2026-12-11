"""Tiny TTL cache. Keys include the latest batch id + enrichment count, so a new ingest invalidates automatically."""
import json
import time
from collections.abc import Callable
from typing import Any

from .db import DB
from .filters import latest_batch_id

_store: dict[str, tuple[float, Any]] = {}
_epoch = 0
TTL = 300


def bump() -> None:
    global _epoch
    _epoch += 1
    _store.clear()


def cached(db: DB, name: str, params: dict, fn: Callable[[], Any]) -> Any:
    ver = (latest_batch_id(db), db.val("SELECT COUNT(*) FROM content_enrichment"), _epoch)
    key = f"{name}|{json.dumps(params, sort_keys=True, default=str)}|{ver}"
    hit = _store.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    val = fn()
    _store[key] = (time.time(), val)
    return val
