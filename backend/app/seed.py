"""Reference data + first admin + watchlist. Safe to re-run; never overwrites edited rows."""
import csv
from pathlib import Path

from .config import settings
from .enrichment.relevance_config import platform_defaults
from .db import DB
from .security import hash_password

COUNTRIES = {
    "USA": ["usa", "us", "u.s.", "america", "united states", "f-1", "f1 visa", "opt", "new york", "california"],
    "UK": ["uk", "united kingdom", "britain", "england", "london", "graduate route"],
    "Canada": ["canada", "toronto", "vancouver", "study permit", "pgwp", "ontario"],
    "Australia": ["australia", "sydney", "melbourne", "subclass 500"],
    "Germany": ["germany", "german", "berlin", "daad", "munich", "blocked account"],
    "Ireland": ["ireland", "dublin"], "France": ["france", "paris"], "Netherlands": ["netherlands", "holland", "amsterdam"],
    "New Zealand": ["new zealand", "nz", "auckland"], "Singapore": ["singapore"], "UAE": ["uae", "dubai", "abu dhabi"],
    "Italy": ["italy", "milan"], "Sweden": ["sweden", "stockholm"], "Finland": ["finland", "helsinki"],
    "Japan": ["japan", "tokyo"], "Poland": ["poland", "warsaw"], "Spain": ["spain", "madrid"],
}
KEYWORDS = {
    "study abroad": 3, "overseas education": 3, "indian students": 3, "student visa": 3, "study permit": 3,
    "post study work": 3, "study in": 2, "ielts": 2, "toefl": 2, "gre": 2, "gmat": 2, "pte": 2, "duolingo": 1.5,
    "visa": 2, "f-1": 2, "ms in": 2, "mba": 1, "masters": 1, "sop": 2, "pr": 1, "permanent residency": 2,
    "part-time jobs": 2, "part time": 1.5, "scholarship": 2, "scholarships": 2, "intake": 1.5, "admission": 1,
    "university": 1, "universities": 1, "abroad": 1.5, "₹": 1, "inr": 1, "lakh": 1, "blocked account": 2, "gic": 1.5,
    "germany": 1, "canada": 1, "usa": 1, "uk": 1, "australia": 1, "ireland": 1, "daad": 2, "student life": 1,
}
THEMES = {
    "scholarships": "student", "part-time jobs": "student", "university selection": "student",
    "career opportunities": "student", "student safety": "student",
    "financial security": "parent", "tuition and living expenses": "parent", "campus life": "parent",
    "university credibility": "parent", "return on investment": "parent",
}


def _empty(db: DB, table: str) -> bool:
    return db.one(f"SELECT 1 FROM {table} LIMIT 1") is None  # table names here are literals in this file


def seed_reference(db: DB) -> None:
    d = platform_defaults()
    if _empty(db, "platform_settings"):
        db.many("INSERT INTO platform_settings (platform, min_views, window_days, include_long_form) VALUES (%s,%s,%s,%s)",
                [(p, v["min_views"], v["window_days"], int(v.get("include_long_form", False))) for p, v in d["platforms"].items()])
    if _empty(db, "filter_presets"):
        db.many("INSERT INTO filter_presets (name, min_views, window_days) VALUES (%s,%s,%s)",
                [(n, v["min_views"], v["window_days"]) for n, v in d["presets"].items()])
    if _empty(db, "ref_countries"):
        db.many("INSERT IGNORE INTO ref_countries (country, alias) VALUES (%s,%s)",
                [(c, a) for c, aliases in COUNTRIES.items() for a in dict.fromkeys([c.lower(), *aliases])])
    if _empty(db, "ref_keywords"):
        db.many("INSERT INTO ref_keywords (keyword, weight) VALUES (%s,%s)", list(KEYWORDS.items()))
    if _empty(db, "ref_audience_themes"):
        db.many("INSERT INTO ref_audience_themes (theme, audience) VALUES (%s,%s)", list(THEMES.items()))
    db.commit()


def seed_admin(db: DB) -> None:
    email = settings.admin_email.lower()
    if not db.val("SELECT id FROM admin_users WHERE email=%s", (email,)):
        first, _, last = settings.admin_name.strip().partition(" ")
        db.run("INSERT INTO admin_users (email, name, first_name, last_name, password_hash) VALUES (%s,%s,%s,%s,%s)",
               (email, settings.admin_name, first, last.strip(), hash_password(settings.admin_password)))
        db.commit()


def _flag(v, default=False) -> int:
    return int(str(v if v not in (None, "") else default).strip().lower() in ("1", "true", "yes", "y"))


def import_accounts(db: DB, rows: list[dict]) -> dict:
    """Rows: platform, creator, account_type, home_country, brand, is_tracked, is_own. Upserts accounts + brand entities."""
    added = updated = 0
    for r in rows:
        plat = (r.get("platform") or "").strip().lower()
        cr = (r.get("creator") or "").strip().lstrip("@").lower()
        if plat not in ("instagram", "facebook", "youtube") or not cr:
            continue
        brand = (r.get("brand") or "").strip()
        ent = None
        if brand:
            db.run("INSERT IGNORE INTO brand_entities (name) VALUES (%s)", (brand,))
            ent = db.val("SELECT id FROM brand_entities WHERE name=%s", (brand,))
        a = db.one("SELECT id, account_type, home_country FROM accounts WHERE platform=%s AND creator=%s", (plat, cr))
        atype = (r.get("account_type") or (a and a["account_type"]) or "other").strip()
        home = (r.get("home_country") or (a and a["home_country"]) or "").strip()
        tracked, own = _flag(r.get("is_tracked"), True), _flag(r.get("is_own"))
        if a:
            updated += 1
            db.run("UPDATE accounts SET account_type=%s, home_country=%s, is_tracked=%s, is_own=%s, "
                   "entity_id=COALESCE(%s, entity_id) WHERE id=%s", (atype, home, tracked, own, ent, a["id"]))
        else:
            added += 1
            db.run("INSERT INTO accounts (platform, creator, account_type, home_country, is_tracked, is_own, entity_id, bio) "
                   "VALUES (%s,%s,%s,%s,%s,%s,%s,'')", (plat, cr, atype, home, tracked, own, ent))
    db.commit()
    return {"added": added, "updated": updated}


def seed_watchlist(db: DB) -> None:
    if not _empty(db, "accounts"):
        return
    p = Path(settings.config_dir) / "seed_accounts.csv"
    if p.exists():
        lines = [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
        import_accounts(db, list(csv.DictReader(lines)))


def seed_all(db: DB) -> None:
    seed_reference(db)
    seed_admin(db)
    seed_watchlist(db)
