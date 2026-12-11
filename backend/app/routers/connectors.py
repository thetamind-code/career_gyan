"""API connector settings, connection test and manual run. Tokens are write-only."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, ValidationError

from ..connectors import store
from ..connectors.base import ConnectorError
from ..connectors.config_models import MODELS
from ..connectors.jobs import run_connector
from ..db import DB, get_db
from ..security import current_user

router = APIRouter(prefix="/api/connectors", tags=["connectors"], dependencies=[Depends(current_user)])


class SaveBody(BaseModel):
    enabled: bool = True
    config: dict = {}
    secret: str | None = None          # omit / empty keeps the stored token
    clear_secret: bool = False


class RunBody(BaseModel):
    since_days: int | None = None


def _kind(kind: str) -> str:
    if kind not in MODELS:
        raise HTTPException(404, "Unknown connector")
    return kind


@router.get("")
def list_connectors(db: DB = Depends(get_db)):
    return [store.public(db, k) for k in store.KINDS]


@router.put("/{kind}")
def save_connector(kind: str, body: SaveBody, db: DB = Depends(get_db)):
    kind = _kind(kind)
    try:
        cfg = MODELS[kind](**body.config)
    except ValidationError as e:
        msgs = [f"{'.'.join(str(p) for p in err['loc'])}: {err['msg'].removeprefix('Value error, ')}" for err in e.errors()]
        raise HTTPException(422, {"message": "; ".join(msgs)}) from None
    if kind == "apify" and cfg.input is not None and not isinstance(cfg.input, dict):
        raise HTTPException(422, {"message": "input must be a JSON object"})
    store.save(db, kind, cfg, body.enabled, body.secret, body.clear_secret)
    return store.public(db, kind)


@router.delete("/{kind}")
def reset_connector(kind: str, db: DB = Depends(get_db)):
    kind = _kind(kind)
    db.run("DELETE FROM connector_configs WHERE kind=%s", (kind,))
    db.commit()
    return store.public(db, kind)


@router.post("/{kind}/test")
def test_connector(kind: str, db: DB = Depends(get_db)):
    kind = _kind(kind)
    cfg, token, _ = store.load(db, kind)
    if not token:
        raise HTTPException(400, "Save an API token first")
    try:
        if kind == "apify":
            from ..connectors.apify import ApifyConnector
            detail = ApifyConnector(token, cfg).test()
            msg = f"Connected as {detail.get('account')}. Actor: {detail.get('actor')}."
            ok = True
        else:
            from ..connectors.meta import MetaGraphAPIConnector
            detail = MetaGraphAPIConnector(token, cfg).test()
            bad = detail["failed_targets"]
            ok = bad == 0
            msg = f"Token is valid ({detail['token_owner']})." + (f" {bad} target(s) could not be read." if bad else "")
    except ConnectorError as e:
        detail, msg, ok = None, str(e), False
    store.record_test(db, kind, ok, msg, detail)
    return store.public(db, kind)


@router.post("/{kind}/run", status_code=202)
def run(kind: str, body: RunBody, bg: BackgroundTasks, db: DB = Depends(get_db)):
    kind = _kind(kind)
    cfg, token, row = store.load(db, kind)
    if not token:
        raise HTTPException(400, "Save an API token first")
    if not store._has_targets(kind, cfg):
        raise HTTPException(400, "Add at least one target (account, page or URL) first")
    if row and not row["enabled"]:
        raise HTTPException(400, "This connector is disabled")
    # a batch older than 2 hours is treated as dead (server restart mid-run) and no longer blocks new runs
    if db.val("SELECT 1 FROM ingest_batches WHERE source=%s AND status IN ('queued','running') "
              "AND created_at > (NOW() - INTERVAL 2 HOUR) LIMIT 1", (kind,)):
        raise HTTPException(409, "A run for this connector is already in progress")
    days = body.since_days
    if days is not None and not 1 <= days <= 365:
        raise HTTPException(422, {"message": "since_days must be between 1 and 365"})
    bid = db.insert("INSERT INTO ingest_batches (source, filename, dataset_type, status, message) VALUES (%s,%s,%s,'queued','Queued')",
                    (kind, f"{kind} API run", cfg.dataset_type))
    store.record_run(db, kind, bid)
    db.commit()
    bg.add_task(run_connector, bid, kind, days)
    return {"batch_id": bid, "status": "queued"}
