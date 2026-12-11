"""Background enrichment job: stage B relevance + classification, cached by content_id + prompt_version."""
import threading
from datetime import datetime

from ..db import DB, in_list
from .llm import PROMPT_VERSION, Ctx, ItemIn, ItemOut, get_client
from .relevance import load_keywords
from .relevance_config import relevance_threshold
from ..config import settings

STATUS: dict = {"running": False, "done": 0, "total": 0, "error": None, "model": None, "finished_at": None}
_lock = threading.Lock()


def build_ctx(db: DB) -> Ctx:
    countries: dict[str, list[str]] = {}
    for r in db.all("SELECT country, alias FROM ref_countries"):
        countries.setdefault(r["country"], []).append(r["alias"])
    themes = {t["theme"]: t["audience"] for t in db.all("SELECT theme, audience FROM ref_audience_themes")}
    return Ctx(countries=countries, themes=themes, keywords=load_keywords(db))


_ENR_SQL = """INSERT INTO content_enrichment (content_id, prompt_version, is_relevant, relevance_score, relevance_reason,
 country_auto, category_auto, language_auto, audience, hook_type, hook_text, storytelling_format, cta_type, sentiment, model, created_at)
 VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
 ON DUPLICATE KEY UPDATE prompt_version=VALUES(prompt_version), is_relevant=VALUES(is_relevant),
 relevance_score=VALUES(relevance_score), relevance_reason=VALUES(relevance_reason), country_auto=VALUES(country_auto),
 category_auto=VALUES(category_auto), language_auto=VALUES(language_auto), audience=VALUES(audience),
 hook_type=VALUES(hook_type), hook_text=VALUES(hook_text), storytelling_format=VALUES(storytelling_format),
 cta_type=VALUES(cta_type), sentiment=VALUES(sentiment), model=VALUES(model), created_at=VALUES(created_at)"""


def _save_many(db: DB, outs: list[tuple[int, ItemOut]], model: str) -> None:
    """Write a whole batch of results with a handful of statements (not one round-trip per item)."""
    if not outs:
        return
    now = datetime.utcnow()
    ids = [cid for cid, _ in outs]
    db.many(_ENR_SQL, [(cid, PROMPT_VERSION, int(o.is_relevant), o.relevance_score, o.relevance_reason[:400], o.country,
                        o.category, o.language, o.audience if o.audience in ("student", "parent", "both") else "student",
                        o.hook_type, (o.hook_text or "")[:400], o.storytelling_format, o.cta_type, o.sentiment, model, now)
                       for cid, o in outs])
    ph, v = in_list(ids)
    db.run(f"DELETE FROM content_topics WHERE content_id IN ({ph})", v)
    db.run(f"DELETE FROM content_themes WHERE content_id IN ({ph})", v)
    db.many("INSERT IGNORE INTO content_topics (content_id, topic) VALUES (%s,%s)",
            [(cid, t) for cid, o in outs for t in dict.fromkeys(x.strip()[:80] for x in o.topics if x.strip())])
    db.many("INSERT IGNORE INTO content_themes (content_id, theme, confidence) VALUES (%s,%s,1)",
            [(cid, t[:80]) for cid, o in outs for t in dict.fromkeys(o.themes)])
    db.many("UPDATE contents SET is_relevant=%s WHERE id=%s", [(int(o.is_relevant), cid) for cid, o in outs])


def enrich_ids(db: DB, ids: list[int]) -> int:
    """Classify exactly these items (used by Data Processing for reels that the keyword gate skipped). Caller commits."""
    if not ids:
        return 0
    client, ctx = get_client(), build_ctx(db)
    ph, v = in_list(ids)
    rows = db.all("SELECT c.id, c.platform, c.caption, c.title, c.hashtags, c.transcript, c.keyword_score "
                  f"FROM contents c WHERE c.id IN ({ph})", v)
    size, n = max(1, settings.llm_batch_size), 0
    for i in range(0, len(rows), size):
        part = rows[i:i + size]
        items = [ItemIn(id=c["id"], platform=c["platform"], text=(c["caption"] or c["title"] or "")[:1500], hashtags=c["hashtags"] or "",
                        transcript=(c["transcript"] or "")[:1000], keyword_score=c["keyword_score"]) for c in part]
        by_id = {o.id: o for o in client.classify(items, ctx)}
        _save_many(db, [(c["id"], by_id[c["id"]]) for c in part if c["id"] in by_id], client.name)
        n += len(by_id)
    return n


def enrich_pending(limit: int = 2000, force: bool = False) -> dict:
    """Classify new or changed items. Only items passing Stage A go to the model (competitor items are all classified)."""
    if not _lock.acquire(blocking=False):
        return dict(STATUS)
    db = DB()
    try:
        client = get_client()
        ctx = build_ctx(db)
        thr = relevance_threshold()
        where = "(c.keyword_score >= %s OR c.dataset_type = 'competitor_monitoring')"
        if not force:
            where += " AND (e.content_id IS NULL OR e.prompt_version <> %s)"
        args = [thr] + ([] if force else [PROMPT_VERSION]) + [limit]
        rows = db.all("SELECT c.id, c.platform, c.caption, c.title, c.hashtags, c.transcript, c.keyword_score "
                      "FROM contents c LEFT JOIN content_enrichment e ON e.content_id = c.id "
                      f"WHERE {where} LIMIT %s", args)
        STATUS.update(running=True, done=0, total=len(rows), error=None, model=client.name)
        size = max(1, settings.llm_batch_size)
        for i in range(0, len(rows), size):
            part = rows[i:i + size]
            items = [ItemIn(id=c["id"], platform=c["platform"], text=(c["caption"] or c["title"] or "")[:1500],
                            hashtags=c["hashtags"] or "", transcript=(c["transcript"] or "")[:1000],
                            keyword_score=c["keyword_score"]) for c in part]
            by_id = {o.id: o for o in client.classify(items, ctx)}
            _save_many(db, [(c["id"], by_id[c["id"]]) for c in part if c["id"] in by_id], client.name)
            db.commit()
            STATUS["done"] = min(len(rows), i + size)
        STATUS.update(running=False, finished_at=datetime.utcnow().isoformat())
    except Exception as e:
        db.rollback()
        STATUS.update(running=False, error=str(e)[:500])
    finally:
        db.close()
        _lock.release()
    return dict(STATUS)
