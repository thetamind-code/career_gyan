"""Shared filter engine for both datasets. Builds parameterised WHERE clauses; identifiers come only from whitelists."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from fastapi import Query
from pydantic import BaseModel

from .db import DB, in_list, iso
from .enrichment.relevance_config import platform_defaults

PLATFORMS = ["instagram", "facebook", "youtube"]

# Every list/analysis query reads from this join. Aliases: c=contents, e=content_enrichment, a=accounts.
FROM_SQL = ("contents c LEFT JOIN content_enrichment e ON e.content_id = c.id "
            "LEFT JOIN accounts a ON a.id = c.account_id")
COUNTRY_EFF = "COALESCE(c.country_topic, e.country_auto)"
CATEGORY_EFF = "COALESCE(c.content_category, e.category_auto)"
LANGUAGE_EFF = "COALESCE(c.language, e.language_auto)"

# Columns for list views / exports (flat dict, see row_dict).
LIST_COLS = f"""c.id, c.platform, c.content_type, c.is_short_form, c.content_url, c.title, c.caption, c.published_date,
 c.views, c.likes, c.likes_hidden, c.likes_basis, c.comments, c.shares, c.like_rate, c.comment_rate, c.thumbnail_url,
 c.is_relevant, c.suspect, c.suspect_reason, c.first_seen_date, c.dataset_type,
 a.creator, a.followers, a.is_own,
 {COUNTRY_EFF} AS country, {CATEGORY_EFF} AS category, {LANGUAGE_EFF} AS language,
 e.audience, e.hook_type, e.hook_text, e.storytelling_format, e.relevance_reason"""


class Filters(BaseModel):
    platform: list[str] = []
    content_type: list[str] = []
    include_long_form: bool = False
    date_from: datetime | None = None
    date_to: datetime | None = None
    as_of: datetime | None = None
    days: int | None = None
    min_views: int | None = None
    relevant_only: bool | None = None
    country: str | None = None
    category: str | None = None
    language: str | None = None
    audience: Literal["student", "parent", "both"] | None = None
    creator: str | None = None
    dataset_type: Literal["viral_discovery", "competitor_monitoring"] = "viral_discovery"
    tier: Literal["strict", "relaxed"] = "strict"
    sort: str | None = None
    order: Literal["asc", "desc"] = "desc"
    limit: int = 50
    offset: int = 0


def filters_dep(
    platform: list[str] = Query(default=[]), content_type: list[str] = Query(default=[]),
    include_long_form: bool = False, date_from: datetime | None = None, date_to: datetime | None = None,
    as_of: datetime | None = None, days: int | None = Query(default=None, ge=1, le=730),
    min_views: int | None = Query(default=None, ge=0), relevant_only: bool | None = None,
    country: str | None = None, category: str | None = None, language: str | None = None,
    audience: Literal["student", "parent", "both"] | None = None, creator: str | None = None,
    dataset_type: Literal["viral_discovery", "competitor_monitoring"] = "viral_discovery",
    tier: Literal["strict", "relaxed"] = "strict", sort: str | None = None,
    order: Literal["asc", "desc"] = "desc", limit: int = Query(default=50, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> Filters:
    return Filters(**{k: v for k, v in locals().items()})


@dataclass
class Resolved:
    as_of: datetime
    date_from: datetime
    date_to: datetime
    platforms: list[str]
    min_views: dict[str, int]
    windows: dict[str, datetime]          # per-platform window start
    long_form: dict[str, bool]
    tier: str
    relevant_only: bool
    fallback_min_items: int = 20
    notes: list[str] = field(default_factory=list)


def get_platform_settings(db: DB) -> dict[str, dict]:
    return {r["platform"]: r for r in db.all("SELECT platform, min_views, window_days, include_long_form FROM platform_settings")}


def data_as_of(db: DB, dataset_type: str | None = None) -> datetime:
    if dataset_type:
        v = db.val("SELECT MAX(data_collected_at) FROM contents WHERE dataset_type=%s", (dataset_type,))
    else:
        v = db.val("SELECT MAX(data_collected_at) FROM contents")
    return v or datetime.utcnow()


def resolve(db: DB, f: Filters) -> Resolved:
    ps = get_platform_settings(db)
    defaults = platform_defaults()
    plats = [p for p in f.platform if p in PLATFORMS] or list(PLATFORMS)
    preset = db.one("SELECT min_views, window_days FROM filter_presets WHERE name=%s", (f.tier,))
    as_of = f.as_of or data_as_of(db, f.dataset_type)
    date_to = f.date_to or as_of
    if f.date_to and f.date_to.hour == 0 and f.date_to.minute == 0:
        date_to = f.date_to + timedelta(days=1) - timedelta(seconds=1)  # a plain date means the whole day
    viral = f.dataset_type == "viral_discovery"
    minv: dict[str, int] = {}
    win: dict[str, datetime] = {}
    lf: dict[str, bool] = {}
    for p in plats:
        cfg = ps.get(p)
        base_min = cfg["min_views"] if cfg else defaults["platforms"][p]["min_views"]
        base_days = cfg["window_days"] if cfg else defaults["platforms"][p]["window_days"]
        if f.tier == "relaxed" and preset:
            base_min, base_days = preset["min_views"], preset["window_days"]
        minv[p] = (f.min_views if f.min_views is not None else base_min) if viral else 0
        days = f.days or base_days
        win[p] = f.date_from or (date_to - timedelta(days=days))
        lf[p] = bool(f.include_long_form or (cfg["include_long_form"] if cfg else False))
    return Resolved(as_of=as_of, date_from=min(win.values()), date_to=date_to, platforms=plats, min_views=minv,
                    windows=win, long_form=lf, tier=f.tier,
                    relevant_only=f.relevant_only if f.relevant_only is not None else viral,
                    fallback_min_items=int(defaults.get("fallback_min_items", 20)))


def where(f: Filters, r: Resolved) -> tuple[str, list]:
    """-> ('c.dataset_type=%s AND (...) AND ...', params). Table aliases per FROM_SQL."""
    per_plat, params = [], [f.dataset_type]
    for p in r.platforms:
        c = "c.platform=%s AND c.published_date>=%s AND c.published_date<=%s AND c.views>=%s"
        params += [p, r.windows[p], r.date_to, r.min_views[p]]
        if not r.long_form[p]:
            c += " AND c.is_short_form=1"
        per_plat.append(f"({c})")
    parts = ["c.dataset_type=%s", "(" + " OR ".join(per_plat) + ")"]
    if f.content_type:
        ph, v = in_list(f.content_type)
        parts.append(f"c.content_type IN ({ph})")
        params += v
    if r.relevant_only:
        parts.append("c.is_relevant=1")
    for expr, val in ((COUNTRY_EFF, f.country), (CATEGORY_EFF, f.category), (LANGUAGE_EFF, f.language)):
        if val:
            parts.append(f"{expr}=%s")
            params.append(val)
    if f.audience:
        parts.append("e.audience IN (%s,'both')")
        params.append(f.audience)
    if f.creator:
        parts.append("a.creator=%s")
        params.append(f.creator.lstrip("@").lower())
    return " AND ".join(parts), params


SORTS = {"likes": "c.likes", "views": "c.views", "comments": "c.comments", "published_date": "c.published_date",
         "like_rate": "c.like_rate", "comment_rate": "c.comment_rate", "first_seen_date": "c.first_seen_date"}


def order_sql(f: Filters) -> str:
    """ORDER BY clause. Column and direction come from whitelists only, never from raw input."""
    key = f.sort or ("likes" if f.dataset_type == "viral_discovery" else "published_date")
    col = SORTS.get(key, "c.likes")
    d = "DESC" if f.order == "desc" else "ASC"
    out = f"ORDER BY ({col} IS NULL), {col} {d}"  # hidden/unknown values always sort last
    if key == "likes":
        out += ", c.views DESC"
    return out + ", c.id"


def row_dict(r: dict) -> dict:
    return {
        "id": r["id"], "platform": r["platform"], "content_type": r["content_type"],
        "is_short_form": bool(r["is_short_form"]), "url": r["content_url"], "creator": r["creator"],
        "followers": r["followers"], "is_own": bool(r["is_own"]), "title": r["title"],
        "caption": (r["caption"] or "")[:220], "published_date": iso(r["published_date"]), "views": r["views"],
        "likes": r["likes"], "likes_hidden": bool(r["likes_hidden"]), "likes_basis": r["likes_basis"],
        "comments": r["comments"], "shares": r["shares"], "like_rate": r["like_rate"],
        "comment_rate": r["comment_rate"], "thumbnail_url": r["thumbnail_url"], "country": r["country"],
        "category": r["category"], "language": r["language"], "audience": r["audience"],
        "hook_type": r["hook_type"], "hook_text": r["hook_text"], "storytelling_format": r["storytelling_format"],
        "is_relevant": bool(r["is_relevant"]), "relevance_reason": r["relevance_reason"],
        "suspect": bool(r["suspect"]), "suspect_reason": r["suspect_reason"],
        "first_seen_date": iso(r["first_seen_date"]), "dataset_type": r["dataset_type"],
    }


def latest_batch_id(db: DB) -> int:
    return db.val("SELECT MAX(id) FROM ingest_batches WHERE status='done'", default=0)
