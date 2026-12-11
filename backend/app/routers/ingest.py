import json
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from openpyxl import load_workbook
from pydantic import BaseModel
from ..config import settings
from ..db import DB, db_session, get_db, iso, unj
from ..processing import errorlog
from ..processing.ingest import preview as do_preview, run_batch
from ..processing.mapping import detect_mapping, missing_required
from ..security import current_user

router = APIRouter(prefix="/api/ingest", tags=["ingest"], dependencies=[Depends(current_user)])
EXT = {".csv", ".xlsx", ".xlsm"}


def _headers(path: Path) -> list[list[str]]:
    if path.suffix.lower() == ".csv":
        import pandas as pd
        return [list(pd.read_csv(path, nrows=0, encoding="utf-8-sig").columns)]
    wb = load_workbook(path, read_only=True)
    out = []
    for ws in wb.worksheets:
        first = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
        if first:
            out.append([str(c) for c in first if c is not None])
    return out


async def _save(file: UploadFile) -> Path:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in EXT:
        raise HTTPException(400, "Upload a .csv or .xlsx file")
    d = Path(settings.upload_dir) / "ingest"
    d.mkdir(parents=True, exist_ok=True)
    dest = d / f"{uuid.uuid4().hex[:10]}{ext}"
    size, limit = 0, settings.max_upload_mb * 1024 * 1024
    with dest.open("wb") as f:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                f.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB")
            f.write(chunk)
    return dest


def _override(mapping: str) -> dict[str, str] | None:
    try:
        return json.loads(mapping) if mapping else None
    except ValueError:
        raise HTTPException(400, "mapping must be a JSON object") from None


@router.post("/preview")
async def preview(file: UploadFile = File(...), mapping: str = Form(""), s: DB = Depends(get_db)):
    path = await _save(file)
    try:
        return do_preview(str(path), _override(mapping))
    finally:
        path.unlink(missing_ok=True)


@router.post("/file")
async def ingest_file(bg: BackgroundTasks, file: UploadFile = File(...), dataset_type: str = Form("viral_discovery"),
                      mapping: str = Form(""), s: DB = Depends(get_db)):
    if dataset_type not in ("viral_discovery", "competitor_monitoring"):
        raise HTTPException(400, "dataset_type must be viral_discovery or competitor_monitoring")
    path = await _save(file)
    override = _override(mapping)
    for cols in _headers(path):  # reject the whole batch up front if a required column is missing
        miss = missing_required(detect_mapping(cols, override))
        if miss:
            msg = "Missing required column(s): " + ", ".join(miss)
            bid = s.insert("INSERT INTO ingest_batches (source, filename, dataset_type, status, message) VALUES ('file',%s,%s,'failed',%s)",
                           (file.filename or "", dataset_type, msg))
            s.commit()
            path.unlink(missing_ok=True)
            raise HTTPException(422, {"message": msg, "missing": miss, "batch_id": bid})
    bid = s.insert("INSERT INTO ingest_batches (source, filename, dataset_type, status, message) VALUES ('file',%s,%s,'queued','')",
                   (file.filename or "", dataset_type))
    s.commit()
    bg.add_task(run_batch, bid, str(path), override)
    return {"batch_id": bid, "status": "queued"}


def _batch(b: dict) -> dict:
    return {**{k: iso(v) for k, v in b.items()}, "stats": unj(b.get("stats"))}


@router.get("/batches")
def batches(s: DB = Depends(get_db)):
    return [_batch(b) for b in s.all("SELECT * FROM ingest_batches ORDER BY id DESC LIMIT 50")]


@router.get("/batches/{batch_id}")
def batch(batch_id: int, s: DB = Depends(get_db)):
    b = s.one("SELECT * FROM ingest_batches WHERE id=%s", (batch_id,))
    if not b:
        raise HTTPException(404, "Batch not found")
    return _batch(b)


@router.get("/batches/{batch_id}/items")
def batch_items(batch_id: int, limit: int = 100, s: DB = Depends(get_db)):
    """The raw rows a batch loaded (newest published first), for the 'collected data' view."""
    limit = max(1, min(limit, 5000))
    rows = s.all("SELECT c.id, c.platform, c.content_type, c.content_url AS url, a.creator, c.published_date, c.views, c.likes, "
                 "c.likes_hidden, c.comments, c.data_collected_at FROM contents c LEFT JOIN accounts a ON a.id = c.account_id "
                 "WHERE c.ingest_batch_id=%s ORDER BY c.published_date DESC, c.id LIMIT %s", (batch_id, limit))
    total = s.val("SELECT COUNT(*) FROM contents WHERE ingest_batch_id=%s", (batch_id,), default=0)
    return {"total": total, "items": [{**r, "published_date": iso(r["published_date"]), "data_collected_at": iso(r["data_collected_at"]), "likes_hidden": bool(r["likes_hidden"])} for r in rows]}


@router.get("/batches/{batch_id}/rejects")
def rejects(batch_id: int, limit: int = 500, s: DB = Depends(get_db)):
    limit = max(1, min(limit, 5000))
    rows = s.all("SELECT row_num AS `row_number`, reason, raw_row FROM content_rejects WHERE batch_id=%s ORDER BY row_num LIMIT %s",
                 (batch_id, limit))
    return [{"row_number": r["row_number"], "reason": r["reason"], "raw_row": unj(r["raw_row"])} for r in rows]


@router.get("/error-log")
def error_log_setting(s: DB = Depends(get_db)):
    return {"enabled": errorlog.enabled(s)}


class ErrorLogSetting(BaseModel):
    enabled: bool


@router.put("/error-log")
def set_error_log_setting(body: ErrorLogSetting, s: DB = Depends(get_db)):
    errorlog.set_enabled(s, body.enabled)
    return {"enabled": body.enabled}


@router.get("/batches/{batch_id}/error-log")
def batch_error_log(batch_id: int, limit: int = 2000, s: DB = Depends(get_db)):
    """Every item of this batch that could not be used: provider error items and rows that failed validation."""
    if not s.val("SELECT id FROM ingest_batches WHERE id=%s", (batch_id,)):
        raise HTTPException(404, "Batch not found")
    limit = max(1, min(limit, 5000))
    total = s.val("SELECT COUNT(*) FROM content_rejects WHERE batch_id=%s", (batch_id,), default=0)
    rows = s.all("SELECT id, row_num AS `row_number`, source, reason, raw_row, created_at FROM content_rejects WHERE batch_id=%s "
                 "ORDER BY source, row_num LIMIT %s", (batch_id, limit))
    return {"enabled": errorlog.enabled(s), "total": total,
            "items": [{"id": r["id"], "row_number": r["row_number"], "source": r["source"], "reason": r["reason"],
                       "raw_row": unj(r["raw_row"]), "logged_at": iso(r["created_at"])} for r in rows]}


@router.post("/youtube")
def ingest_youtube(body: dict, bg: BackgroundTasks, s: DB = Depends(get_db)):
    """Pull recent uploads for channels via the YouTube Data API (needs YOUTUBE_API_KEY)."""
    if not settings.youtube_api_key:
        raise HTTPException(400, "YOUTUBE_API_KEY is not configured")
    creators = [c for c in body.get("creators", []) if c]
    if not creators:
        raise HTTPException(400, "Provide a list of channels in `creators`")
    ds = body.get("dataset_type", "competitor_monitoring")
    if ds not in ("viral_discovery", "competitor_monitoring"):
        raise HTTPException(400, "dataset_type must be viral_discovery or competitor_monitoring")
    bid = s.insert("INSERT INTO ingest_batches (source, filename, dataset_type, status, message) "
                   "VALUES ('youtube_api','youtube_api',%s,'queued','')", (ds,))
    s.commit()
    bg.add_task(_youtube_job, bid, creators, int(body.get("since_days", 30)))
    return {"batch_id": bid, "status": "queued"}


def _youtube_job(batch_id: int, creators: list[str], since_days: int) -> None:
    from datetime import timedelta
    from ..connectors.base import to_frame
    from ..connectors.youtube import YouTubeDataAPIConnector
    conn = YouTubeDataAPIConnector()
    now = datetime.utcnow()
    items = []
    err = ""
    for c in creators:
        try:
            items += conn.fetch_account_content("youtube", c, now - timedelta(days=since_days))
        except Exception as e:
            err += f"{c}: {e}; "
    d = Path(settings.upload_dir) / "ingest"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"yt_{uuid.uuid4().hex[:8]}.csv"
    to_frame(items, now).to_csv(path, index=False)
    run_batch(batch_id, str(path))
    with db_session() as db:
        db.run("UPDATE ingest_batches SET message=%s WHERE id=%s", ((err + f"quota used: {conn.quota_used}")[:2000], batch_id))
