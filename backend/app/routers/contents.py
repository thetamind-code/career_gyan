from fastapi import BackgroundTasks
from fastapi import APIRouter, Depends
from ..analysis import load_frame, records, pct_rank, _py
from ..cache import cached
from ..db import DB, get_db, in_list
from ..enrichment import job
from ..filters import (CATEGORY_EFF, COUNTRY_EFF, FROM_SQL, LANGUAGE_EFF, LIST_COLS, PLATFORMS, Filters, data_as_of,
                       filters_dep, order_sql, resolve, row_dict, where)
from ..security import current_user

router = APIRouter(prefix="/api", tags=["contents"], dependencies=[Depends(current_user)])


def _count(s: DB, f: Filters, r) -> int:
    w, params = where(f, r)
    return s.val(f"SELECT COUNT(*) FROM {FROM_SQL} WHERE {w}", params, default=0)


def _list(s: DB, f: Filters, limit: int | None = None, offset: int | None = None):
    r = resolve(s, f)
    w, params = where(f, r)
    total = _count(s, f, r)
    rows = s.all(f"SELECT {LIST_COLS} FROM {FROM_SQL} WHERE {w} {order_sql(f)} LIMIT %s OFFSET %s",
                 [*params, limit if limit is not None else f.limit, offset if offset is not None else f.offset])
    return r, total, [row_dict(x) for x in rows]


@router.get("/contents/top")
def top(n: int = 20, f: Filters = Depends(filters_dep), s: DB = Depends(get_db)):
    def compute():
        r = resolve(s, f)
        relaxed = resolve(s, f.model_copy(update={"tier": "relaxed"}))
        per: dict = {}
        for p in r.platforms:
            fp = f.model_copy(update={"platform": [p], "limit": n, "offset": 0})
            _, total, items = _list(s, fp)
            info = {"qualifying": total, "items": items, "notice": None, "relaxed_available": False, "relaxed_count": None}
            if f.dataset_type == "viral_discovery" and total < r.fallback_min_items and f.tier == "strict":
                fr = f.model_copy(update={"platform": [p], "tier": "relaxed"})
                rr = resolve(s, fr)
                cnt = _count(s, fr, rr)
                info.update(relaxed_available=True, relaxed_count=cnt,
                            notice=f"Only {total} item(s) pass the strict filter on {p} (fewer than {r.fallback_min_items}). "
                                   f"A relaxed tier ({relaxed.min_views[p]:,}+ views, {(relaxed.date_to - relaxed.windows[p]).days} days) would show {cnt}.")
            per[p] = info
        # combined list ranked by within-platform percentile of likes (raw likes shown beside it)
        fa = f.model_copy(update={"limit": 1000})
        df = load_frame(s, fa.model_copy(update={"platform": r.platforms}), r)
        combined = []
        if not df.empty:
            df["likes_pct"] = df.groupby("platform")["likes"].transform(pct_rank)
            d = df.assign(_h=df["likes_pct"].isna().astype(int)).sort_values(["_h", "likes_pct", "views"], ascending=[True, False, False]).head(n)
            combined = records(d[["id", "platform", "creator", "content_url", "views", "likes", "comments", "like_rate",
                                  "comment_rate", "hook_type", "category", "country", "likes_pct", "thumbnail_url"]])
        return {"tier": r.tier, "as_of": r.as_of.isoformat(), "window": [r.date_from.isoformat(), r.date_to.isoformat()],
                "min_views": r.min_views, "per_platform": per, "combined": combined,
                "combined_note": "Ranked by within-platform percentile of likes; raw likes shown beside it. Raw likes are not comparable across platforms.",
                "dataset_type": f.dataset_type}
    return cached(s, "top", {**f.model_dump(mode="json"), "n": n}, compute)


@router.get("/contents/kpis")
def kpis(f: Filters = Depends(filters_dep), s: DB = Depends(get_db)):
    def compute():
        r = resolve(s, f)
        df = load_frame(s, f, r)

        def one(x):
            if x.empty:
                return {"items": 0, "total_views": 0, "avg_like_rate": None, "avg_comment_rate": None, "top_country": None}
            tc = x["country"].dropna().value_counts()
            return {"items": int(len(x)), "total_views": int(x["views"].sum()), "avg_like_rate": _py(x["like_rate"].mean()),
                    "avg_comment_rate": _py(x["comment_rate"].mean()), "top_country": tc.index[0] if len(tc) else None}
        out = {"overall": one(df), "per_platform": {p: one(df[df["platform"] == p]) for p in PLATFORMS},
               "tier": r.tier, "as_of": r.as_of.isoformat(), "window": [r.date_from.isoformat(), r.date_to.isoformat()],
               "min_views": r.min_views}
        if df.empty:   # explain an empty result, so "no data" is never a mystery
            ph, plats = in_list(r.platforms)
            other = "competitor_monitoring" if f.dataset_type == "viral_discovery" else "viral_discovery"
            row = s.one(f"SELECT COUNT(*) n, MAX(published_date) newest, SUM(published_date>=%s AND published_date<=%s) in_window, "
                        f"SUM(is_short_form=1) short_form FROM contents c WHERE c.dataset_type=%s AND c.platform IN ({ph})",
                        (r.date_from, r.date_to, f.dataset_type, *plats)) or {}
            out["diagnosis"] = {"dataset_type": f.dataset_type, "in_dataset": int(row.get("n") or 0),
                                "newest_published": row["newest"].isoformat() if row.get("newest") else None,
                                "in_window": int(row.get("in_window") or 0), "short_form": int(row.get("short_form") or 0),
                                "in_other_dataset": int(s.val("SELECT COUNT(*) FROM contents c WHERE c.dataset_type=%s AND c.platform IN (" + ph + ")",
                                                              (other, *plats), default=0) or 0), "other_dataset": other}
        return out
    return cached(s, "kpis", f.model_dump(mode="json"), compute)


@router.get("/contents/facets")
def facets(s: DB = Depends(get_db)):
    def vals(expr: str) -> list[str]:  # expr is one of the module constants, never user input
        return sorted(s.col(f"SELECT DISTINCT {expr} AS v FROM contents c LEFT JOIN content_enrichment e ON e.content_id = c.id "
                            f"WHERE {expr} IS NOT NULL AND {expr} <> ''"))
    return {"countries": vals(COUNTRY_EFF), "categories": vals(CATEGORY_EFF), "languages": vals(LANGUAGE_EFF),
            "as_of": data_as_of(s).isoformat(), "total_items": s.val("SELECT COUNT(*) FROM contents", default=0)}


@router.post("/contents/enrich")
def enrich(bg: BackgroundTasks, force: bool = False):
    if job.STATUS["running"]:
        return {"started": False, **job.STATUS}
    bg.add_task(job.enrich_pending, 5000, force)
    return {"started": True, **job.STATUS}


@router.get("/contents/enrich/status")
def enrich_status():
    return job.STATUS
