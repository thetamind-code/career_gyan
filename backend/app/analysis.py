"""All numbers are computed here with SQL + pandas. The LLM only interprets the tables (see enrichment.llm)."""

import numpy as np
import pandas as pd
from .db import DB, in_list
from .filters import (CATEGORY_EFF, COUNTRY_EFF, FROM_SQL, LANGUAGE_EFF, PLATFORMS, Filters, Resolved,
                      get_platform_settings, resolve, where)

CAVEAT = ("Views are not defined identically across platforms; cross-platform comparisons use within-platform "
          "percentiles, never raw views.")


def _py(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return None if pd.isna(v) else round(float(v), 6)
    if isinstance(v, (pd.Timestamp,)):
        return v.isoformat()
    if isinstance(v, dict):
        return {str(k): _py(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_py(x) for x in v]
    if v is pd.NaT or (not isinstance(v, (str, list, dict)) and pd.isna(v) if not isinstance(v, (list, dict, str)) else False):
        return None
    return v


def records(df: pd.DataFrame) -> list[dict]:
    return [_py(r) for r in df.to_dict("records")]


def pct_rank(s: pd.Series) -> pd.Series:
    """Percentile 0-100 of each value among non-null values (ties averaged)."""
    n = s.notna().sum()
    if n <= 1:
        return s.where(s.isna(), 100.0 if n == 1 else np.nan)
    return (s.rank(method="average") - 1) / (n - 1) * 100


def load_frame(s: DB, f: Filters, r: Resolved | None = None) -> pd.DataFrame:
    r = r or resolve(s, f)
    w, params = where(f, r)
    rows = s.all(f"""SELECT c.id, c.platform, c.content_type, c.content_url, c.account_id, c.published_date, c.views, c.likes,
        c.comments, c.shares, c.like_rate, c.comment_rate, c.is_relevant, c.first_seen_date, c.title, c.thumbnail_url, c.caption,
        a.creator, a.entity_id, a.is_own, a.followers, a.is_tracked,
        {COUNTRY_EFF} AS country, {CATEGORY_EFF} AS category, {LANGUAGE_EFF} AS language,
        e.audience, e.hook_type, e.hook_text, e.storytelling_format, e.cta_type, e.sentiment
        FROM {FROM_SQL} WHERE {w}""", params)
    cols = ["id", "platform", "content_type", "content_url", "account_id", "published_date", "views", "likes", "comments",
            "shares", "like_rate", "comment_rate", "is_relevant", "first_seen_date", "title", "thumbnail_url", "caption",
            "creator", "entity_id", "is_own", "followers", "is_tracked", "country", "category", "language", "audience",
            "hook_type", "hook_text", "storytelling_format", "cta_type", "sentiment"]
    df = pd.DataFrame(rows, columns=cols)
    for c in ("views", "likes", "comments", "shares", "like_rate", "comment_rate", "followers"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    if df.empty:
        for c in ("view_pct", "like_pct", "comment_pct", "score_pct", "themes"):
            df[c] = pd.Series(dtype=object)
        return df
    df["published_date"] = pd.to_datetime(df["published_date"])
    g = df.groupby("platform")
    df["view_pct"] = g["views"].transform(pct_rank)
    df["like_pct"] = g["like_rate"].transform(pct_rank)
    df["comment_pct"] = g["comment_rate"].transform(pct_rank)
    df["score_pct"] = df[["view_pct", "like_pct", "comment_pct"]].mean(axis=1)
    themes: dict[int, list[str]] = {}
    ids = df["id"].tolist()
    for i in range(0, len(ids), 2000):
        ph, v = in_list(ids[i:i + 2000])
        for t_ in s.all(f"SELECT content_id, theme FROM content_themes WHERE content_id IN ({ph})", v):
            themes.setdefault(t_["content_id"], []).append(t_["theme"])
    df["themes"] = df["id"].map(lambda i: themes.get(i, []))
    return df


def group_stats(df: pd.DataFrame, col: str, min_n: int = 1) -> dict:
    """Per-group stats combined and per platform."""
    d = df[df[col].notna()]

    def agg(x: pd.DataFrame) -> list[dict]:
        if x.empty:
            return []
        t = x.groupby(col).agg(items=("id", "count"), total_views=("views", "sum"), total_likes=("likes", "sum"),
                               avg_like_rate=("like_rate", "mean"), avg_comment_rate=("comment_rate", "mean"),
                               avg_view_pct=("view_pct", "mean"), avg_score_pct=("score_pct", "mean")).reset_index()
        t = t[t["items"] >= min_n].rename(columns={col: "name"}).sort_values(["total_likes", "items"], ascending=False)
        return records(t)
    return {"combined": agg(d), "per_platform": {p: agg(d[d["platform"] == p]) for p in PLATFORMS if (d["platform"] == p).any()}}


def _topn(rows: list[dict], key: str, n: int = 3) -> list[dict]:
    return sorted([r for r in rows if r.get(key) is not None], key=lambda r: -r[key])[:n]


def top_items(df: pd.DataFrame, n: int = 20) -> dict:
    out = {}
    for p in PLATFORMS:
        x = df[df["platform"] == p]
        if x.empty:
            continue
        x = x.assign(_h=x["likes"].isna().astype(int)).sort_values(["_h", "likes", "views"], ascending=[True, False, False]).head(n)
        out[p] = records(x[["id", "creator", "content_url", "views", "likes", "comments", "like_rate", "comment_rate",
                            "hook_type", "category", "country", "audience", "thumbnail_url"]])
    return out


def exercise_a(s: DB, f: Filters) -> dict:
    f = f.model_copy(update={"dataset_type": "viral_discovery"})
    r = resolve(s, f)
    df = load_frame(s, f, r)
    res = {"as_of": r.as_of.isoformat(), "window": [r.date_from.isoformat(), r.date_to.isoformat()], "tier": r.tier,
           "items": int(len(df)), "caveat": CAVEAT, "top20": top_items(df),
           "categories": group_stats(df, "category"), "countries": group_stats(df, "country"),
           "hooks": group_stats(df, "hook_type"), "formats": group_stats(df, "storytelling_format")}
    hl: list[str] = []
    if len(df) == 0:
        hl.append("No qualifying items yet: upload a viral-discovery file or relax the filters.")
    else:
        def best(key: str, what: str, metric: str = "total_likes"):
            rows = res[key]["combined"]
            if rows:
                b = max(rows, key=lambda x: x[metric] or 0)
                hl.append(f"{what}: {b['name']} ({b['items']} items, {int(b['total_likes'] or 0):,} likes).")
        best("categories", "Most-liked category")
        best("countries", "Most-attention destination")
        rows = [h for h in res["hooks"]["combined"] if h["items"] >= 3]
        if rows:
            b = max(rows, key=lambda x: x["avg_like_rate"] or 0)
            hl.append(f"Best like-rate hook (3+ items): {b['name']} at {b['avg_like_rate']*100:.2f}% on average.")
        rows = [h for h in res["formats"]["combined"] if h["items"] >= 3]
        if rows:
            b = max(rows, key=lambda x: x["avg_like_rate"] or 0)
            hl.append(f"Best like-rate storytelling format (3+ items): {b['name']}.")
    res["highlights"] = hl
    return res


def exercise_c(s: DB, f: Filters) -> dict:
    f = f.model_copy(update={"dataset_type": "viral_discovery", "audience": None})
    r = resolve(s, f)
    df = load_frame(s, f, r)
    df = df[df["audience"].notna()]
    groups = {"student": df[df["audience"].isin(["student", "both"])], "parent": df[df["audience"].isin(["parent", "both"])]}

    def summ(x: pd.DataFrame) -> dict:
        return {"items": int(len(x)), "median_views": _py(x["views"].median()) if len(x) else None,
                "avg_likes": _py(x["likes"].mean()) if len(x) else None,
                "avg_like_rate": _py(x["like_rate"].mean()) if len(x) else None,
                "avg_comment_rate": _py(x["comment_rate"].mean()) if len(x) else None}
    per = {a: {"combined": summ(x), **{p: summ(x[x["platform"] == p]) for p in PLATFORMS if (x["platform"] == p).any()}}
           for a, x in groups.items()}
    themes = {}
    for a, x in groups.items():
        e = x.explode("themes").dropna(subset=["themes"])
        themes[a] = records(e.groupby("themes").agg(items=("id", "count"), avg_like_rate=("like_rate", "mean"),
                                                    avg_view_pct=("view_pct", "mean")).reset_index().rename(columns={"themes": "name"})
                            .sort_values("items", ascending=False).head(10)) if not e.empty else []
    topics = {a: group_stats(x, "category")["combined"][:8] for a, x in groups.items()}
    hl = []
    if all(per[a]["combined"]["items"] for a in per):
        s_, p_ = per["student"]["combined"], per["parent"]["combined"]
        hl.append(f"Student-targeted items: {s_['items']}, avg like rate {(s_['avg_like_rate'] or 0)*100:.2f}%. "
                  f"Parent-targeted items: {p_['items']}, avg like rate {(p_['avg_like_rate'] or 0)*100:.2f}%.")
        for a in ("student", "parent"):
            if themes[a]:
                hl.append(f"Top {a} theme: {themes[a][0]['name']} ({themes[a][0]['items']} items).")
    else:
        hl.append("Not enough classified items for both audiences yet. Run enrichment after uploading data.")
    return {"as_of": r.as_of.isoformat(), "summary": per, "themes": themes, "topics": topics, "caveat": CAVEAT,
            "note": "Items aimed at both audiences count in each group.", "highlights": hl}


def _combo(df: pd.DataFrame, by: str, min_n: int = 3) -> list[dict]:
    d = df[df[by].notna()]
    if d.empty:
        return []
    t = d.groupby(["platform", by]).agg(items=("id", "count"), view_pct=("view_pct", "mean"), like_pct=("like_pct", "mean"),
                                       comment_pct=("comment_pct", "mean"), score_pct=("score_pct", "mean")).reset_index()
    t["low_n"] = t["items"] < min_n
    return records(t.rename(columns={by: "name"}))


def exercise_d(s: DB, f: Filters) -> dict:
    f = f.model_copy(update={"dataset_type": "viral_discovery", "platform": []})
    r = resolve(s, f)
    df = load_frame(s, f, r)
    by_country, by_cat = _combo(df, "country"), _combo(df, "category")
    hooks, formats = _combo(df, "hook_type"), _combo(df, "storytelling_format")
    repurpose: list[dict] = []
    if not df.empty:
        tot = df.groupby("platform")["id"].count()
        for topic_col in ("category", "country"):
            t = df[df[topic_col].notna()].groupby(["platform", topic_col]).agg(items=("id", "count"), score=("score_pct", "mean")).reset_index()
            for _, row in t[(t["items"] >= 3) & (t["score"] >= 55)].iterrows():
                share_strong = row["items"] / tot[row["platform"]]
                for other in PLATFORMS:
                    if other == row["platform"] or other not in tot.index:
                        continue
                    o = t[(t["platform"] == other) & (t[topic_col] == row[topic_col])]
                    share_other = float(o["items"].iloc[0] / tot[other]) if len(o) else 0.0
                    if share_other < share_strong * 0.5:
                        repurpose.append({"topic": row[topic_col], "kind": topic_col, "strong_on": row["platform"],
                                          "thin_on": other, "strong_score_pct": _py(row["score"]),
                                          "share_strong": round(share_strong, 4), "share_thin": round(share_other, 4)})
    brands: list[dict] = []
    if not df.empty:
        ent = {e["id"]: e["name"] for e in s.all("SELECT id, name FROM brand_entities")}
        d = df.assign(brand=df["entity_id"].map(ent).fillna(df["creator"]))
        t = d.groupby(["brand", "platform"]).agg(items=("id", "count"), score=("score_pct", "mean")).reset_index()
        for b, g in t[t["items"] >= 3].groupby("brand"):
            if len(g) >= 2:
                hi, lo = g.loc[g["score"].idxmax()], g.loc[g["score"].idxmin()]
                if hi["score"] - lo["score"] >= 20:
                    brands.append({"brand": b, "strong_on": hi["platform"], "weak_on": lo["platform"],
                                   "strong_score_pct": _py(hi["score"]), "weak_score_pct": _py(lo["score"])})
    hl = []
    for rr in sorted(repurpose, key=lambda x: -x["strong_score_pct"])[:3]:
        hl.append(f"{rr['topic']} is strong on {rr['strong_on']} (score {rr['strong_score_pct']:.0f}th pct) but thin on {rr['thin_on']}: repurpose.")
    for p in PLATFORMS:
        x = [h for h in hooks if h["platform"] == p and not h["low_n"]]
        if x:
            b = max(x, key=lambda h: h["score_pct"])
            hl.append(f"On {p}, the strongest hook type is {b['name']}.")
    return {"as_of": r.as_of.isoformat(), "items": int(len(df)), "caveat": CAVEAT, "by_country": by_country,
            "by_category": by_cat, "hooks": hooks, "formats": formats, "repurposing": repurpose[:20],
            "brand_gaps": brands, "highlights": hl or ["Not enough data across platforms yet."]}


def gaps(s: DB, f: Filters) -> dict:
    """Country x category demand (viral views) vs supply (competitor vs own item counts)."""
    fv = f.model_copy(update={"dataset_type": "viral_discovery"})
    fc = f.model_copy(update={"dataset_type": "competitor_monitoring", "days": max(f.days or 0, 28), "relevant_only": False,
                              "include_long_form": False})
    rv = resolve(s, fv)
    dem = load_frame(s, fv, rv)
    sup = load_frame(s, fc)
    dem = dem[dem["country"].notna() & dem["category"].notna()]
    sup = sup[sup["country"].notna() & sup["category"].notna()]
    d = dem.groupby(["country", "category"]).agg(demand_views=("views", "sum"), demand_items=("id", "count")).reset_index()
    c = sup[~sup["is_own"].fillna(False).astype(bool)].groupby(["country", "category"]).agg(competitor_items=("id", "count")).reset_index()
    o = sup[sup["is_own"].fillna(False).astype(bool)].groupby(["country", "category"]).agg(own_items=("id", "count")).reset_index()
    m = d.merge(c, how="outer", on=["country", "category"]).merge(o, how="outer", on=["country", "category"]).fillna(0)
    if m.empty:
        return {"matrix": [], "top_gaps": [], "countries": [], "categories": [], "caveat": CAVEAT,
                "highlights": ["No classified demand data yet."], "warnings": []}
    m["demand_share"] = m["demand_views"] / max(m["demand_views"].sum(), 1)
    tot_sup = m["competitor_items"].sum() + m["own_items"].sum()
    m["supply_share"] = (m["competitor_items"] + m["own_items"]) / tot_sup if tot_sup else 0.0
    m["gap_score"] = (m["demand_share"] - m["supply_share"]) * 100
    m = m.sort_values("gap_score", ascending=False)
    warn = []
    if sup.empty:
        warn.append("No competitor-monitoring data in this window, so supply is zero everywhere. Upload a competitor file for a real gap view.")
    if not sup[sup["is_own"].fillna(False).astype(bool)].shape[0]:
        warn.append("No Career Gyan (is_own) content found, so own supply is zero.")
    top = m[m["demand_items"] > 0].head(15)
    hl = [f"{r_.country} / {r_.category}: demand share {r_.demand_share*100:.1f}% vs supply share {r_.supply_share*100:.1f}% "
          f"(own items: {int(r_.own_items)})." for r_ in top.head(5).itertuples()]
    return {"matrix": records(m), "top_gaps": records(top), "countries": sorted(m["country"].unique().tolist()),
            "categories": sorted(m["category"].unique().tolist()), "caveat": CAVEAT, "warnings": warn, "highlights": hl}


def exercise_b(s: DB, f: Filters) -> dict:
    f = f.model_copy(update={"dataset_type": "competitor_monitoring", "relevant_only": False, "include_long_form": False,
                             "days": max(f.days or 0, 56)})
    r = resolve(s, f)
    df = load_frame(s, f, r)
    ps = get_platform_settings(s)
    thr = {p: (ps[p]["min_views"] if p in ps else 500_000) for p in PLATFORMS}
    ents = {e["id"]: e["name"] for e in s.all("SELECT id, name FROM brand_entities")}
    rows = []
    for (p, cr), g in df.groupby(["platform", "creator"]):
        n = len(g)
        mean = g["views"].mean()
        cv = float(g["views"].std(ddof=0) / mean) if n > 1 and mean else None
        above = float((g["views"] >= thr[p]).mean())
        eid = g["entity_id"].dropna()
        score = None
        if n >= 5 and cv is not None:
            score = 100 * (0.5 * above + 0.35 * (1 - min(cv, 2.0) / 2.0) + 0.15 * min(n / 12, 1))
        mid = r.date_to - (r.date_to - r.date_from) / 2
        a, b = g[g["published_date"] >= mid]["views"], g[g["published_date"] < mid]["views"]
        growth = (float(a.median() / b.median() - 1) if len(a) >= 3 and len(b) >= 3 and b.median() else None)
        rows.append({"platform": p, "creator": cr, "brand": ents.get(int(eid.iloc[0])) if len(eid) else cr, "items": n,
                     "median_views": _py(g["views"].median()), "share_above_threshold": round(above, 3),
                     "cv": _py(cv), "consistency_score": _py(score), "ranked": score is not None,
                     "reach_growth": _py(growth), "recent_items": int(len(a)), "previous_items": int(len(b)),
                     "is_own": bool(g["is_own"].iloc[0])})
    board = pd.DataFrame(rows)
    leaderboard: dict = {}
    brand_rollup: list[dict] = []
    if not board.empty:
        rk = board[board["ranked"]]
        for p in PLATFORMS:
            leaderboard[p] = records(rk[rk["platform"] == p].sort_values("consistency_score", ascending=False).head(10))
        if not rk.empty:
            rk2 = rk.assign(w=rk["items"])
            for b, g in rk2.groupby("brand"):
                brand_rollup.append({"brand": b, "platforms": sorted(g["platform"].unique().tolist()),
                                     "consistency_score": _py((g["consistency_score"] * g["w"]).sum() / g["w"].sum()),
                                     "items": int(g["items"].sum())})
            brand_rollup.sort(key=lambda x: -(x["consistency_score"] or 0))
    # follower growth from snapshots
    snaps = pd.DataFrame(
        s.all("SELECT a.id, a.platform, a.creator, sn.captured_at AS at, sn.followers FROM accounts a "
              "JOIN account_snapshots sn ON sn.account_id = a.id WHERE a.is_tracked=1"),
        columns=["id", "platform", "creator", "at", "followers"])
    snaps["at"] = pd.to_datetime(snaps["at"])
    snaps["followers"] = pd.to_numeric(snaps["followers"], errors="coerce")
    dates = snaps["at"].dt.date.nunique() if not snaps.empty else 0
    span = (snaps["at"].max() - snaps["at"].min()).days if not snaps.empty else 0
    history_ok = dates >= 3 and span >= 14
    follower_growth: list[dict] = []
    if history_ok:
        for (p, cr), g in snaps.sort_values("at").groupby(["platform", "creator"]):
            if len(g) >= 2 and g["followers"].iloc[0]:
                follower_growth.append({"platform": p, "creator": cr, "followers": _py(g["followers"].iloc[-1]),
                                        "growth": _py(g["followers"].iloc[-1] / g["followers"].iloc[0] - 1)})
    growing = sorted([x for x in rows if x["reach_growth"] is not None], key=lambda x: -x["reach_growth"])[:10]
    repeated: dict = {}
    for p in PLATFORMS:
        x = df[df["platform"] == p]
        for col in ("category", "country"):
            t = x[x[col].notna()].groupby(col).agg(items=("id", "count"), accounts=("creator", "nunique")).reset_index()
            t = t[t["items"] >= 2].sort_values("items", ascending=False).head(10)
            repeated.setdefault(p, {})[col] = records(t.rename(columns={col: "name"}))
    gp = gaps(s, f.model_copy(update={"days": None}))
    hl = []
    for p in PLATFORMS:
        if leaderboard.get(p):
            t = leaderboard[p][0]
            hl.append(f"Most consistent on {p}: {t['creator']} (score {t['consistency_score']:.0f}, median views {int(t['median_views'] or 0):,}).")
    if not history_ok:
        hl.append("Not enough history yet for follower growth: about 3-4 weekly ingestions are needed.")
    return {"as_of": r.as_of.isoformat(), "window": [r.date_from.isoformat(), r.date_to.isoformat()], "accounts": records(board) if not board.empty else [],
            "leaderboard": leaderboard, "brand_rollup": brand_rollup[:15], "growing": growing, "follower_growth": follower_growth,
            "history_ok": history_ok, "history_note": None if history_ok else "Not enough history yet: about 3-4 weekly ingestions are needed before follower growth is shown.",
            "repeated_topics": repeated, "gaps": gp, "min_items_to_rank": 5, "caveat": CAVEAT, "highlights": hl}


def findings(s: DB, f: Filters) -> dict:
    a, c, g, d = exercise_a(s, f), exercise_c(s, f), gaps(s, f), exercise_d(s, f)
    best: dict = {}
    for p in PLATFORMS:
        h = [x for x in d["hooks"] if x["platform"] == p and not x["low_n"]]
        fm = [x for x in d["formats"] if x["platform"] == p and not x["low_n"]]
        best[p] = {"hook": max(h, key=lambda x: x["score_pct"])["name"] if h else None,
                   "format": max(fm, key=lambda x: x["score_pct"])["name"] if fm else None}
    return {"as_of": a["as_of"], "top_countries": [{"country": x["name"], "views": x["total_views"]} for x in a["countries"]["combined"][:5]],
            "top_categories": [{"category": x["name"], "likes": x["total_likes"]} for x in a["categories"]["combined"][:5]],
            "top_hooks": a["hooks"]["combined"][:5], "top_formats": a["formats"]["combined"][:5],
            "gaps": g["top_gaps"][:8], "audience": {"student_themes": c["themes"].get("student", [])[:5], "parent_themes": c["themes"].get("parent", [])[:5]},
            "repurposing": d["repurposing"][:5], "best_by_platform": best}
