"""Background run of an API connector: fetch -> CSV -> the same ingest pipeline as file uploads."""
import logging
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from ..config import settings
from ..db import db_session
from ..processing import errorlog
from ..processing.ingest import run_batch
from . import store
from .base import ConnectorError, to_ingest_frame

log = logging.getLogger("instaveda.connectors")


def _set(batch_id: int, status: str | None = None, message: str | None = None) -> None:
    with db_session() as db:
        if status:
            db.run("UPDATE ingest_batches SET status=%s, message=%s WHERE id=%s", (status, (message or "")[:2000], batch_id))
        else:
            db.run("UPDATE ingest_batches SET message=%s WHERE id=%s", ((message or "")[:2000], batch_id))


def run_connector(batch_id: int, kind: str, since_days: int | None = None) -> None:
    """Never raises: every failure ends as a failed batch with a readable message (tokens are never included)."""
    now = datetime.utcnow()
    try:
        with db_session() as db:
            cfg, token, _ = store.load(db, kind)
        if not token:
            raise ConnectorError("No API token is saved for this connector")
        since = now - timedelta(days=since_days or cfg.since_days)
        _set(batch_id, "running", "Contacting the API…")
        if kind == "apify":
            from .apify import ApifyConnector
            conn = ApifyConnector(token, cfg)
            items = conn.run(cfg.targets, since, on_status=lambda s: _set(batch_id, "running", s))
        else:
            from .meta import MetaGraphAPIConnector
            conn = MetaGraphAPIConnector(token, cfg)
            items = conn.fetch_all(since, on_status=lambda s: _set(batch_id, "running", s))
        warnings = "; ".join(conn.warnings)
        if not items:
            raise ConnectorError("The API returned no items. " + warnings)
        d = Path(settings.upload_dir) / "ingest"
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{kind}_{uuid.uuid4().hex[:8]}.csv"
        to_ingest_frame(items, now).to_csv(path, index=False)
        _set(batch_id, None, "")   # drop progress text; run_batch reports the outcome
        run_batch(batch_id, str(path))
        item_errors = getattr(conn, "item_errors", [])
        if item_errors:   # items the provider returned as errors; stored only while the error log is on
            with db_session() as db:
                if errorlog.enabled(db):
                    errorlog.record(db, batch_id, item_errors, "dataset")
        if warnings:
            with db_session() as db:  # keep run_batch's failure message if it failed, else show the warnings
                db.run("UPDATE ingest_batches SET message=%s WHERE id=%s AND status='done'", (warnings[:2000], batch_id))
    except ConnectorError as e:
        _set(batch_id, "failed", str(e))
    except Exception as e:  # noqa: BLE001
        log.exception("connector %s failed", kind)
        _set(batch_id, "failed", f"Unexpected error: {type(e).__name__}")
