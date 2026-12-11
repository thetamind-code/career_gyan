"""APScheduler jobs (no Celery/Redis): periodic enrichment of new items + snapshot retention."""
import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from .db import db_session
from .enrichment.job import enrich_pending

log = logging.getLogger("instaveda.scheduler")


def retention() -> int:
    """Keep daily snapshots for 30 days, then weekly (Mondays). One set-based DELETE."""
    cutoff = datetime.utcnow() - timedelta(days=30)
    with db_session() as db:
        return db.run("DELETE FROM content_metrics_snapshots WHERE captured_at < %s AND WEEKDAY(captured_at) <> 0", (cutoff,))


def _safe(fn):
    def run():
        try:
            log.info("job %s -> %s", fn.__name__, fn())
        except Exception:
            log.exception("scheduled job %s FAILED", fn.__name__)  # fail loudly
    return run


def start() -> BackgroundScheduler:
    sch = BackgroundScheduler(timezone="UTC")
    sch.add_job(_safe(enrich_pending), "interval", hours=6, id="enrich")
    sch.add_job(_safe(retention), "cron", hour=3, id="retention")
    sch.start()
    return sch
