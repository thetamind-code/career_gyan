import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from .. import analysis as an
from ..cache import bump, cached
from ..db import DB, get_db
from ..filters import FROM_SQL, LIST_COLS, PLATFORMS, Filters, filters_dep, row_dict
from ..security import current_user
from ..seed import import_accounts

router = APIRouter(prefix="/api", tags=["accounts"], dependencies=[Depends(current_user)])

_ACC_SQL = ("SELECT a.id, a.platform, a.creator, a.entity_id, b.name AS brand, a.followers, a.account_type, a.home_country, "
            "a.is_tracked, a.is_own, (SELECT COUNT(*) FROM contents c WHERE c.account_id = a.id) AS items "
            "FROM accounts a LEFT JOIN brand_entities b ON b.id = a.entity_id")


class AccountIn(BaseModel):
    platform: str
    creator: str
    brand: str | None = None
    account_type: str = "other"
    home_country: str = ""
    is_tracked: bool = True
    is_own: bool = False
    followers: int | None = None


class BrandIn(BaseModel):
    name: str


def _acc(a: dict) -> dict:
    return {**a, "is_tracked": bool(a["is_tracked"]), "is_own": bool(a["is_own"])}


def _get_acc(s: DB, aid: int) -> dict | None:
    a = s.one(_ACC_SQL + " WHERE a.id=%s", (aid,))
    return _acc(a) if a else None


@router.get("/accounts")
def list_accounts(platform: str | None = None, tracked: bool | None = None, s: DB = Depends(get_db)):
    w, params = [], []
    if platform:
        w.append("a.platform=%s")
        params.append(platform)
    if tracked is not None:
        w.append("a.is_tracked=%s")
        params.append(int(tracked))
    sql = _ACC_SQL + (" WHERE " + " AND ".join(w) if w else "") + " ORDER BY a.platform, a.creator"
    return [_acc(a) for a in s.all(sql, params)]


def _entity(s: DB, name: str | None) -> int | None:
    if not name or not name.strip():
        return None
    s.run("INSERT IGNORE INTO brand_entities (name) VALUES (%s)", (name.strip(),))
    return s.val("SELECT id FROM brand_entities WHERE name=%s", (name.strip(),))


@router.post("/accounts", status_code=201)
def create_account(b: AccountIn, s: DB = Depends(get_db)):
    if b.platform not in PLATFORMS:
        raise HTTPException(400, "platform must be instagram, facebook or youtube")
    cr = b.creator.strip().lstrip("@").lower()
    if s.val("SELECT id FROM accounts WHERE platform=%s AND creator=%s", (b.platform, cr)):
        raise HTTPException(409, "Account already exists")
    aid = s.insert("INSERT INTO accounts (platform, creator, account_type, home_country, is_tracked, is_own, followers, entity_id, bio) "
                   "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'')",
                   (b.platform, cr, b.account_type, b.home_country, int(b.is_tracked), int(b.is_own), b.followers, _entity(s, b.brand)))
    s.commit()
    return _get_acc(s, aid)


@router.put("/accounts/{aid}")
def update_account(aid: int, b: AccountIn, s: DB = Depends(get_db)):
    if not s.val("SELECT 1 FROM accounts WHERE id=%s", (aid,)):
        raise HTTPException(404, "Account not found")
    s.run("UPDATE accounts SET account_type=%s, home_country=%s, is_tracked=%s, is_own=%s, entity_id=%s, "
          "followers=COALESCE(%s, followers) WHERE id=%s",
          (b.account_type, b.home_country, int(b.is_tracked), int(b.is_own), _entity(s, b.brand), b.followers, aid))
    s.commit()
    bump()
    return _get_acc(s, aid)


@router.delete("/accounts/{aid}")
def delete_account(aid: int, s: DB = Depends(get_db)):
    if not s.val("SELECT 1 FROM accounts WHERE id=%s", (aid,)):
        raise HTTPException(404, "Account not found")
    if s.val("SELECT COUNT(*) FROM contents WHERE account_id=%s", (aid,)):
        s.run("UPDATE accounts SET is_tracked=0 WHERE id=%s", (aid,))  # keep history; just stop tracking
        s.commit()
        return {"ok": True, "archived": True}
    s.run("DELETE FROM accounts WHERE id=%s", (aid,))
    s.commit()
    return {"ok": True}


@router.post("/accounts/import")
async def import_csv(file: UploadFile = File(...), s: DB = Depends(get_db)):
    text = (await file.read()).decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO("\n".join(ln for ln in text.splitlines() if not ln.startswith("#")))))
    if rows and "platform" not in rows[0]:
        raise HTTPException(422, "The CSV needs a `platform` column (platform, creator, account_type, home_country, brand, is_tracked, is_own)")
    bump()
    return import_accounts(s, rows)


@router.get("/brand-entities")
def brands(s: DB = Depends(get_db)):
    accs: dict[int, list] = {}
    for a in s.all("SELECT id, entity_id, platform, creator FROM accounts WHERE entity_id IS NOT NULL ORDER BY id"):
        accs.setdefault(a["entity_id"], []).append({"id": a["id"], "platform": a["platform"], "creator": a["creator"]})
    return [{"id": e["id"], "name": e["name"], "accounts": accs.get(e["id"], [])}
            for e in s.all("SELECT id, name FROM brand_entities ORDER BY name")]


@router.post("/brand-entities", status_code=201)
def create_brand(b: BrandIn, s: DB = Depends(get_db)):
    eid = _entity(s, b.name)
    s.commit()
    return {"id": eid, "name": b.name.strip()}


@router.put("/brand-entities/{eid}")
def rename_brand(eid: int, b: BrandIn, s: DB = Depends(get_db)):
    if not s.val("SELECT 1 FROM brand_entities WHERE id=%s", (eid,)):
        raise HTTPException(404, "Brand not found")
    try:
        s.run("UPDATE brand_entities SET name=%s WHERE id=%s", (b.name.strip(), eid))
    except Exception:
        raise HTTPException(409, "A brand with that name already exists") from None
    s.commit()
    return {"id": eid, "name": b.name.strip()}


@router.delete("/brand-entities/{eid}")
def delete_brand(eid: int, s: DB = Depends(get_db)):
    s.run("UPDATE accounts SET entity_id=NULL WHERE entity_id=%s", (eid,))
    s.run("DELETE FROM brand_entities WHERE id=%s", (eid,))
    s.commit()
    return {"ok": True}


@router.get("/accounts/leaderboard")
def leaderboard(f: Filters = Depends(filters_dep), s: DB = Depends(get_db)):
    r = cached(s, "B", f.model_dump(mode="json"), lambda: an.exercise_b(s, f))
    return {k: r[k] for k in ("as_of", "window", "leaderboard", "brand_rollup", "growing", "follower_growth", "history_ok",
                              "history_note", "repeated_topics", "min_items_to_rank", "caveat", "highlights")}


@router.get("/accounts/{aid}/contents")
def account_contents(aid: int, limit: int = 50, s: DB = Depends(get_db)):
    rows = s.all(f"SELECT {LIST_COLS} FROM {FROM_SQL} WHERE c.account_id=%s ORDER BY c.published_date DESC LIMIT %s",
                 (aid, max(1, min(limit, 500))))
    return [row_dict(x) for x in rows]
