from fastapi import APIRouter, Depends, HTTPException

from ..cache import bump
from ..config import settings
from ..db import DB, get_db
from ..enrichment.relevance_config import platform_defaults
from ..processing import mapping as mp
from ..security import current_user

router = APIRouter(prefix="/api/config", tags=["config"], dependencies=[Depends(current_user)])


@router.get("/platform-settings")
def get_ps(s: DB = Depends(get_db)):
    return [{**p, "include_long_form": bool(p["include_long_form"])}
            for p in s.all("SELECT platform, min_views, window_days, include_long_form FROM platform_settings ORDER BY platform")]


@router.put("/platform-settings")
def put_ps(body: list[dict], s: DB = Depends(get_db)):
    cur = {p["platform"]: p for p in get_ps(s)}
    for b in body:
        p = cur.get(b.get("platform"))
        if not p:
            raise HTTPException(400, f"Unknown platform {b.get('platform')}")
        s.run("UPDATE platform_settings SET min_views=%s, window_days=%s, include_long_form=%s WHERE platform=%s",
              (max(0, int(b.get("min_views", p["min_views"]))), max(1, int(b.get("window_days", p["window_days"]))),
               int(bool(b.get("include_long_form", p["include_long_form"]))), p["platform"]))
    s.commit()
    bump()
    return get_ps(s)


@router.get("/filters")
def get_filters(s: DB = Depends(get_db)):
    return {"presets": s.all("SELECT name, min_views, window_days FROM filter_presets"),
            "fallback_min_items": platform_defaults().get("fallback_min_items", 20), "notes": platform_defaults().get("notes", {})}


@router.get("/filters/presets")
def get_presets(s: DB = Depends(get_db)):
    return get_filters(s)["presets"]


@router.put("/filters/presets")
def put_presets(body: list[dict], s: DB = Depends(get_db)):
    for b in body:
        s.run("UPDATE filter_presets SET min_views=%s, window_days=%s WHERE name=%s",
              (int(b["min_views"]), int(b["window_days"]), b.get("name")))
    s.commit()
    bump()
    return get_presets(s)


@router.put("/filters")
def put_filters(body: dict, s: DB = Depends(get_db)):
    return put_presets(body.get("presets", []), s)


@router.get("/column-mapping")
def get_mapping():
    return {"aliases": mp.load_aliases(), "required": mp.REQUIRED, "canonical": mp.CANONICAL}


@router.put("/column-mapping")
def put_mapping(body: dict):
    try:
        mp.save_aliases({k: [str(a) for a in v] for k, v in body.get("aliases", {}).items()})
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return get_mapping()


@router.get("/keywords")
def get_kw(s: DB = Depends(get_db)):
    return s.all("SELECT keyword, weight FROM ref_keywords ORDER BY keyword")


@router.put("/keywords")
def put_kw(body: list[dict], s: DB = Depends(get_db)):
    s.run("DELETE FROM ref_keywords")
    rows = {x["keyword"].strip().lower(): float(x.get("weight", 1)) for x in body if str(x.get("keyword", "")).strip()}
    s.many("INSERT INTO ref_keywords (keyword, weight) VALUES (%s,%s)", list(rows.items()))
    s.commit()
    bump()
    return get_kw(s)


@router.get("/countries")
def get_countries(s: DB = Depends(get_db)):
    return s.all("SELECT country, alias FROM ref_countries ORDER BY country, alias")


@router.put("/countries")
def put_countries(body: list[dict], s: DB = Depends(get_db)):
    s.run("DELETE FROM ref_countries")
    rows = {x["alias"].strip().lower(): x["country"].strip() for x in body if str(x.get("alias", "")).strip()}
    s.many("INSERT INTO ref_countries (country, alias) VALUES (%s,%s)", [(c, a) for a, c in rows.items()])
    s.commit()
    return get_countries(s)


@router.get("/audience-themes")
def get_themes(s: DB = Depends(get_db)):
    return s.all("SELECT theme, audience FROM ref_audience_themes ORDER BY audience, theme")


@router.put("/audience-themes")
def put_themes(body: list[dict], s: DB = Depends(get_db)):
    s.run("DELETE FROM ref_audience_themes")
    rows = {x["theme"].strip().lower(): x["audience"] for x in body
            if str(x.get("theme", "")).strip() and x.get("audience") in ("student", "parent")}
    s.many("INSERT INTO ref_audience_themes (theme, audience) VALUES (%s,%s)", list(rows.items()))
    s.commit()
    bump()
    return get_themes(s)


@router.get("/llm")
def llm_status():
    live = settings.llm_provider == "claude" and bool(settings.anthropic_api_key)
    return {"provider": "claude" if live else "heuristic (offline)", "live": live, "bulk_model": settings.llm_bulk_model,
            "analysis_model": settings.llm_analysis_model, "youtube_api": bool(settings.youtube_api_key)}
