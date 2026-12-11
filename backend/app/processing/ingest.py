"""File ingestion: chunked read -> map -> clean -> upsert (idempotent) -> snapshots. Runs as a background job."""
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pandas as pd
from ..config import settings
from ..db import DB, db_session, in_list, j
from ..enrichment.relevance import keyword_score, load_keywords, text_for_scoring
from . import errorlog
from .cleaning import clean_frame
from .mapping import check_required, detect_mapping, missing_required

CHUNK = 5000
INSERT_BATCH = 500  # rows per multi-row INSERT
# Every writable column of `contents`. first_seen_date and is_relevant are inserted but never overwritten on update.
CONTENT_COLS = [
    "platform", "external_id", "content_type", "is_short_form", "content_url", "account_id", "title", "caption",
    "published_date", "views", "likes", "likes_basis", "likes_hidden", "comments", "shares", "saves", "country_topic",
    "content_category", "language", "data_collected_at", "first_seen_date", "last_updated_date", "dataset_type",
    "source", "ingest_batch_id", "like_rate", "comment_rate", "total_engagement_rate", "keyword_score", "is_relevant",
    "suspect", "suspect_reason", "description", "reactions_total", "duration_sec", "hashtags", "tags", "mentions",
    "transcript", "audio_title", "thumbnail_url", "follower_count", "is_collab", "is_paid_partnership"]
_KEEP_ON_UPDATE = {"platform", "external_id", "first_seen_date", "is_relevant"}
_DEFAULTS = {"caption": "", "likes_basis": "likes", "likes_hidden": 0, "is_short_form": 1, "content_type": "reel",
             "views": 0, "keyword_score": 0, "suspect": 0}
_UPSERT_SQL = (
    f"INSERT INTO contents ({', '.join(CONTENT_COLS)}) VALUES ({', '.join(['%s'] * len(CONTENT_COLS))}) "
    "ON DUPLICATE KEY UPDATE " + ", ".join(f"{c}=VALUES({c})" for c in CONTENT_COLS if c not in _KEEP_ON_UPDATE))


def iter_frames(path: str, chunksize: int = CHUNK) -> Iterator[pd.DataFrame]:
    p = Path(path)
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        for _, sheet in pd.read_excel(p, sheet_name=None, dtype=str, keep_default_na=False).items():
            for i in range(0, max(len(sheet), 1), chunksize):
                yield sheet.iloc[i:i + chunksize].reset_index(drop=True)
    else:
        yield from pd.read_csv(p, dtype=str, keep_default_na=False, chunksize=chunksize, encoding="utf-8-sig")


def preview(path: str, override: dict[str, str] | None = None, sample: int = 20000) -> dict:
    """Validate without saving."""
    out: dict = {"mapping": {}, "missing": [], "columns": [], "rows_checked": 0, "rows_ok": 0, "rows_rejected": 0,
                 "duplicates": 0, "platforms": {}, "content_types": {}, "reject_sample": [], "ok": True}
    seen = 0
    for df in iter_frames(path):
        if not len(df.columns):
            continue
        mapping = detect_mapping(list(df.columns), override)
        out["mapping"], out["columns"] = mapping, list(df.columns)
        out["missing"] = missing_required(mapping)
        if out["missing"]:
            out["ok"] = False
            break
        res = clean_frame(df, mapping, seen)
        seen += len(df)
        out["rows_checked"] += len(df)
        out["rows_ok"] += len(res.rows)
        out["rows_rejected"] += len(res.rejects)
        out["duplicates"] += res.duplicates
        for r in res.rows:
            out["platforms"][r["platform"]] = out["platforms"].get(r["platform"], 0) + 1
            out["content_types"][r["content_type"]] = out["content_types"].get(r["content_type"], 0) + 1
        out["reject_sample"] += [{"row_number": r["row_number"], "reason": r["reason"]} for r in res.rejects][:20]
        if seen >= sample:
            break
    out["reject_sample"] = out["reject_sample"][:20]
    return out


def upsert_contents(db: DB, records: list[dict]) -> None:
    """INSERT ... ON DUPLICATE KEY UPDATE on (platform, external_id). Never touches first_seen_date."""
    if not records:
        return
    rows = []
    for r in records:
        rows.append(tuple(_fit(c, _b(r.get(c, _DEFAULTS.get(c)))) for c in CONTENT_COLS))
    db.many(_UPSERT_SQL, rows, chunk=INSERT_BATCH)


# VARCHAR sizes in 0001_init.sql. Over-long text is trimmed instead of failing the whole batch (MySQL strict mode, error 1406).
_MAX_LEN = {"platform": 20, "external_id": 100, "content_type": 20, "title": 500, "likes_basis": 15, "country_topic": 80,
            "content_category": 80, "language": 40, "dataset_type": 30, "source": 30, "suspect_reason": 200, "audio_title": 255}


def _fit(col: str, v):
    n = _MAX_LEN.get(col)
    return v[:n] if n and isinstance(v, str) and len(v) > n else v


def _b(v):
    return int(v) if isinstance(v, bool) else v


def _accounts_for(db: DB, rows: list[dict]) -> dict[tuple[str, str], int]:
    keys = {(r["platform"], r["creator"]) for r in rows}
    db.many("INSERT IGNORE INTO accounts (platform, creator, is_tracked, bio) VALUES (%s,%s,0,'')", sorted(keys))
    existing: dict[tuple[str, str], int] = {}
    for plat in {k[0] for k in keys}:
        names = [k[1] for k in keys if k[0] == plat]
        ph, v = in_list(names)
        for a in db.all(f"SELECT id, platform, creator FROM accounts WHERE platform=%s AND creator IN ({ph})", [plat, *v]):
            existing[(a["platform"], a["creator"].lower())] = a["id"]
    latest: dict[tuple[str, str], dict] = {}
    for r in rows:
        if r.get("follower_count") is not None:
            k = (r["platform"], r["creator"])
            if k not in latest or r["data_collected_at"] >= latest[k]["data_collected_at"]:
                latest[k] = r
    if latest:
        db.many("UPDATE accounts SET followers=%s WHERE id=%s",
                [(r["follower_count"], existing[k]) for k, r in latest.items()])
        db.many("INSERT IGNORE INTO account_snapshots (account_id, captured_at, followers) VALUES (%s,%s,%s)",
                [(existing[k], r["data_collected_at"], r["follower_count"]) for k, r in latest.items()])
    return existing


def _ids_for(db: DB, by_plat: dict[str, list[dict]], cols: str) -> list[dict]:
    out: list[dict] = []
    for plat, rs in by_plat.items():
        ph, v = in_list([r["external_id"] for r in rs])
        out += db.all(f"SELECT {cols} FROM contents WHERE platform=%s AND external_id IN ({ph})", [plat, *v])
    return out


def _load_chunk(db: DB, rows: list[dict], batch: dict, kws, threshold: float) -> int:
    acc_ids = _accounts_for(db, rows)
    by_plat: dict[str, list[dict]] = {}
    for r in rows:
        by_plat.setdefault(r["platform"], []).append(r)
    # keep only rows that are not older than what we already hold (later data_collected_at wins)
    existing = {(o["platform"], o["external_id"]): o["data_collected_at"]
                for o in _ids_for(db, by_plat, "platform, external_id, data_collected_at")}
    records: list[dict] = []
    for r in rows:
        prev = existing.get((r["platform"], r["external_id"]))
        if prev is not None and r["data_collected_at"] < prev:
            continue
        rec = {k: v for k, v in r.items() if not k.startswith("_") and k != "creator"}
        score = keyword_score(text_for_scoring(r), kws)
        rec.update(account_id=acc_ids[(r["platform"], r["creator"])], dataset_type=batch["dataset_type"],
                   source=batch["source"], ingest_batch_id=batch["id"], keyword_score=score,
                   is_relevant=score >= threshold, first_seen_date=r["data_collected_at"],
                   last_updated_date=r["data_collected_at"])
        records.append(rec)
    upsert_contents(db, records)

    ids = {(o["platform"], o["external_id"]): o["id"] for o in _ids_for(db, by_plat, "id, platform, external_id")}
    snaps = [(ids[(r["platform"], r["external_id"])], r["data_collected_at"], r["views"], r["likes"], r["comments"])
             for r in rows if (r["platform"], r["external_id"]) in ids]
    db.many("INSERT IGNORE INTO content_metrics_snapshots (content_id, captured_at, views, likes, comments) "
            "VALUES (%s,%s,%s,%s,%s)", snaps)
    db.many("INSERT INTO contents_raw (batch_id, payload) VALUES (%s,%s)", [(batch["id"], j(r["_raw"])) for r in rows])
    return len(records)


def run_batch(batch_id: int, path: str, override: dict[str, str] | None = None) -> None:
    """Background job. Uses its own connection; marks the batch done/failed; optionally chains enrichment."""
    t0 = time.time()
    db = DB()
    try:
        batch = db.one("SELECT id, dataset_type, source FROM ingest_batches WHERE id=%s", (batch_id,))
        assert batch is not None
        db.run("UPDATE ingest_batches SET status='running' WHERE id=%s", (batch_id,))
        db.commit()
        log_errors = errorlog.enabled(db)   # per-item error detail is only stored while the log is switched on
        kws = load_keywords(db)
        from ..enrichment.relevance_config import relevance_threshold
        threshold = relevance_threshold()
        total = loaded = rejected = dups = 0
        newest: datetime | None = None
        per_plat: dict[str, dict[str, int]] = {}
        mapping_cache: dict[tuple, dict[str, str]] = {}
        offset = 0
        for df in iter_frames(path):
            if not len(df.columns):
                continue
            key = tuple(df.columns)
            if key not in mapping_cache:
                m = detect_mapping(list(df.columns), override)
                check_required(m)  # whole batch is rejected with a clear message
                mapping_cache[key] = m
            res = clean_frame(df, mapping_cache[key], offset)
            offset += len(df)
            total += len(df)
            rejected += len(res.rejects)
            dups += res.duplicates
            if log_errors:
                errorlog.record(db, batch_id, res.rejects, "row")
            for r in res.rows:
                st = per_plat.setdefault(r["platform"], {"loaded": 0})
                st["loaded"] += 1
                newest = r["data_collected_at"] if newest is None or r["data_collected_at"] > newest else newest
            loaded += len(res.rows)
            if res.rows:
                _load_chunk(db, res.rows, batch, kws, threshold)
            db.commit()
        db.run("UPDATE ingest_batches SET rows_total=%s, rows_loaded=%s, rows_rejected=%s, rows_duplicate=%s, "
               "data_collected_at=%s, status='done', stats=%s WHERE id=%s",
               (total, loaded, rejected, dups, newest, j({"per_platform": per_plat, "duration_sec": round(time.time() - t0, 2)}),
                batch_id))
        db.commit()
    except Exception as e:  # fail loudly, never silently
        db.rollback()
        db.run("UPDATE ingest_batches SET status='failed', message=%s WHERE id=%s", (str(e)[:2000], batch_id))
        db.commit()
        return
    finally:
        db.close()
    if settings.auto_enrich_after_ingest:
        from ..enrichment.job import enrich_pending
        enrich_pending(limit=5000)


__all__ = ["run_batch", "preview", "iter_frames", "upsert_contents", "db_session"]
