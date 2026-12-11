"""Data Processing pipeline: collected rows -> last N days -> views threshold -> de-duplicate -> categorise -> dashboard numbers.

All filtering happens in SQL with parameters (no user text in SQL). The same result feeds the on-screen progress view
and the Excel export, so what you see is what you download."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import mean
from urllib.parse import urlsplit

from ..db import DB, iso
from ..enrichment import job as enrich_job
from ..filters import CATEGORY_EFF, COUNTRY_EFF, FROM_SQL, LANGUAGE_EFF, PLATFORMS

DATASETS = ("all", "viral_discovery", "competitor_monitoring")
ANCHORS = ("data", "today")
MAX_ROWS = 20000
MAX_CLASSIFY = 500   # unclassified reels classified per run (keeps a paid model call bounded)
UNSET = "Unclassified"

_COLS = f"""c.id, c.platform, c.content_type, c.content_url, c.published_date, c.views, c.likes, c.likes_hidden, c.comments,
 c.dataset_type, c.data_collected_at, c.duration_sec, c.hashtags, c.caption, c.title, a.creator, a.is_own,
 {LANGUAGE_EFF} AS language, {COUNTRY_EFF} AS country, {CATEGORY_EFF} AS topic, e.audience, e.hook_type, e.hook_text,
 e.storytelling_format"""


def _norm_url(u: str) -> str:
    p = urlsplit((u or "").strip())
    return f"{p.netloc.lower().removeprefix('www.')}{p.path.rstrip('/')}"


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return round(mean(xs)) if xs else None


def _group(rows, key, others_after=None):
    """-> [{name, reels, share, avg_views, avg_likes}] sorted by reels desc. Optionally fold the tail into 'Others'."""
    g = defaultdict(list)
    for r in rows:
        g[r[key] or UNSET].append(r)
    out = [{"name": k, "reels": len(v), "share": len(v) / len(rows) if rows else 0,
            "avg_views": _avg([x["views"] for x in v]), "avg_likes": _avg([x["likes"] for x in v if not x["likes_hidden"]])}
           for k, v in g.items()]
    out.sort(key=lambda x: (-x["reels"], x["name"]))
    if others_after and len(out) > others_after:
        head, tail = out[:others_after], out[others_after:]
        n = sum(t["reels"] for t in tail)
        head.append({"name": "Others", "reels": n, "share": n / len(rows), "avg_views": None, "avg_likes": None})
        return head
    return out


def _mode(xs):
    xs = [x for x in xs if x]
    return Counter(xs).most_common(1)[0][0] if xs else None


def run(db: DB, *, days: int = 7, min_views: int = 500_000, platform: str = "all", dataset: str = "all", anchor: str = "data", classify: bool = True) -> dict:
    days = max(1, min(days, 730))
    min_views = max(0, min_views)
    where, args = ["c.is_short_form=1"], []
    if platform in PLATFORMS:
        where.append("c.platform=%s"); args.append(platform)
    if dataset in DATASETS and dataset != "all":
        where.append("c.dataset_type=%s"); args.append(dataset)
    scope = " AND ".join(where)

    collected = db.val(f"SELECT COUNT(*) FROM contents c WHERE {scope}", args, default=0)
    if anchor == "today":
        as_of = datetime.utcnow()
    else:
        as_of = db.val(f"SELECT MAX(c.data_collected_at) FROM contents c WHERE {scope}", args) or datetime.utcnow()
    start = as_of - timedelta(days=days)
    in_window = db.val(f"SELECT COUNT(*) FROM contents c WHERE {scope} AND c.published_date>=%s", [*args, start], default=0)
    sql = (f"SELECT {_COLS} FROM {FROM_SQL} WHERE {scope} AND c.published_date>=%s AND c.views>%s "
           f"ORDER BY c.views DESC, c.id LIMIT {MAX_ROWS + 1}")
    rows = db.all(sql, [*args, start, min_views])
    # Enrichment normally skips reels with a low keyword score, so many viral reels arrive with no country/topic/audience.
    # The Categorise step classifies exactly those (once; results are saved and reused).
    # Only when asked: opening a page or downloading a file never starts classification on its own.
    pending = [r["id"] for r in rows if not r["audience"]][:MAX_CLASSIFY] if classify else []
    classified_now = 0
    if pending:
        classified_now = enrich_job.enrich_ids(db, pending)
        db.commit()
        rows = db.all(sql, [*args, start, min_views])
    truncated = len(rows) > MAX_ROWS
    rows = rows[:MAX_ROWS]
    over_views = len(rows)

    seen, uniq = set(), []
    for r in rows:                                   # best-performing copy wins
        k = _norm_url(r["content_url"]) or f"id{r['id']}"
        if k not in seen:
            seen.add(k); uniq.append(r)
    dup_removed = over_views - len(uniq)
    ingest_dupes = int(db.val("SELECT COALESCE(SUM(rows_duplicate),0) FROM ingest_batches", default=0) or 0)

    for r in uniq:
        r["likes"] = None if r["likes_hidden"] else r["likes"]
    for r in uniq:
        r["has_text"] = bool((r.get("caption") or "").strip() or (r.get("title") or "").strip())
    n = len(uniq)
    no_text = sum(1 for r in uniq if not r["has_text"])
    not_enriched = sum(1 for r in uniq if not r["audience"])
    has = lambda k: sum(1 for r in uniq if r[k])  # noqa: E731
    countries = _group(uniq, "country")
    topics = _group(uniq, "topic")
    audiences = _group(uniq, "audience")

    comp = defaultdict(list)
    for r in uniq:
        comp[(r["creator"] or UNSET, r["platform"])].append(r)
    competitors = sorted(({"account": k[0], "platform": k[1], "reels": len(v), "total_views": sum(x["views"] for x in v),
                           "avg_views": _avg([x["views"] for x in v]), "avg_likes": _avg([x["likes"] for x in v]),
                           "top_views": max(x["views"] for x in v), "top_topic": _mode([x["topic"] for x in v]),
                           "top_country": _mode([x["country"] for x in v])} for k, v in comp.items()),
                         key=lambda x: -x["total_views"])

    combo = defaultdict(list)
    for r in uniq:
        if r["hook_type"]:
            combo[(r["topic"] or UNSET, r["hook_type"], r["storytelling_format"] or "Short reel")].append(r)
    ideas = []
    for (topic, hook, fmt), v in combo.items():
        best = max(v, key=lambda x: x["views"])
        country = _mode([x["country"] for x in v]) or "your target country"
        ideas.append({"topic": topic, "hook_type": hook, "format": fmt, "country": country, "reels": len(v),
                      "avg_views": _avg([x["views"] for x in v]), "example_hook": best["hook_text"] or "", "example_url": best["content_url"],
                      "idea": f"{fmt} reel on {topic} for {country}, opening with a {hook} hook"})
    ideas.sort(key=lambda x: (-(x["avg_views"] or 0), -x["reels"]))
    ideas = ideas[:15]

    def step(key, label, detail, n_in, n_out, **kw):
        return {"key": key, "label": label, "detail": detail, "in": n_in, "out": n_out, **kw}
    cat_done = sum(1 for r in uniq if r["country"] and r["topic"] and r["audience"])
    steps = [
        step("collect", "Collect", "Short-form posts already ingested", collected, collected),
        step("window", f"Keep only last {days} days", f"Published on or after {start:%d %b %Y}", collected, in_window),
        step("views", f"Views > {min_views:,}", "Viral threshold", in_window, over_views),
        step("dedupe", "Remove duplicates", f"Same reel URL kept once · {ingest_dupes:,} more dropped at ingest", over_views, n, removed=dup_removed),
        step("categorise", "Categorise", "Country · Topic · Audience", n, n, done=cat_done, classified_now=classified_now, no_text=no_text, pending=not_enriched),
        step("export", "Dashboard & export", "Excel / CSV of the processed data", n, n),
    ]
    top_country = next((c["name"] for c in countries if c["name"] != UNSET), None)
    return {
        "params": {"days": days, "min_views": min_views, "platform": platform, "dataset": dataset, "anchor": anchor},
        "as_of": iso(as_of), "window_from": iso(start), "truncated": truncated, "steps": steps,
        "kpis": {"reels": n, "avg_views": _avg([r["views"] for r in uniq]), "avg_likes": _avg([r["likes"] for r in uniq]),
                 "top_country": top_country, "categorised": {"country": has("country"), "topic": has("topic"), "audience": has("audience")}},
        "by_country": countries, "by_topic": topics, "by_audience": audiences,
        "competitors": competitors, "ideas": ideas, "rows": uniq,
    }


def to_json(res: dict, top: int = 100) -> dict:
    out = {k: v for k, v in res.items() if k != "rows"}
    heavy = ("caption", "title", "hashtags", "hook_text", "data_collected_at")   # kept for the exports, not needed on screen
    out["reels"] = [{**{k: v for k, v in r.items() if k not in heavy}, "url": r["content_url"], "published_date": iso(r["published_date"]),
                     "likes_hidden": bool(r["likes_hidden"])} for r in res["rows"][:top]]
    out["competitors"] = res["competitors"][:50]
    return out
