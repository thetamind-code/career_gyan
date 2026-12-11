
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from .. import analysis as an
from ..cache import cached
from ..db import DB, get_db, iso, j, unj
from ..enrichment.llm import get_client
from ..filters import Filters, filters_dep, resolve
from ..security import current_user

router = APIRouter(prefix="/api", tags=["analysis"], dependencies=[Depends(current_user)])

_FN = {"A": an.exercise_a, "B": an.exercise_b, "C": an.exercise_c, "D": an.exercise_d}


def _cached(s: DB, name: str, f: Filters, fn):
    return cached(s, name, f.model_dump(mode="json"), lambda: fn(s, f))


@router.get("/analysis/hooks")
def a_hooks(f: Filters = Depends(filters_dep), s: DB = Depends(get_db)):
    r = _cached(s, "A", f, an.exercise_a)
    return {"hooks": r["hooks"], "formats": r["formats"], "as_of": r["as_of"], "caveat": r["caveat"], "items": r["items"]}


@router.get("/analysis/audience")
def a_audience(f: Filters = Depends(filters_dep), s: DB = Depends(get_db)):
    return _cached(s, "C", f, an.exercise_c)


@router.get("/analysis/gaps")
def a_gaps(f: Filters = Depends(filters_dep), s: DB = Depends(get_db)):
    return _cached(s, "GAPS", f, an.gaps)


@router.get("/analysis/platforms")
def a_platforms(f: Filters = Depends(filters_dep), s: DB = Depends(get_db)):
    return _cached(s, "D", f, an.exercise_d)


def _save_run(s: DB, ex: str, f: Filters, result: dict, llm: dict | None) -> tuple[int, datetime]:
    now = datetime.utcnow()
    rid = s.insert("INSERT INTO analysis_runs (exercise, params, data_as_of, result, llm_output, created_at) VALUES (%s,%s,%s,%s,%s,%s)",
                   (ex, j(f.model_dump(mode="json")), resolve(s, f).as_of, j(result), j(llm), now))
    s.commit()
    return rid, now


@router.post("/exercises/{ex}/run")
def run_exercise(ex: str, f: Filters = Depends(filters_dep), s: DB = Depends(get_db)):
    ex = ex.upper()
    if ex not in _FN:
        raise HTTPException(404, "Exercise must be A, B, C or D")
    result = _FN[ex](s, f)
    if ex == "B":  # keep the stored blob small
        result = {k: v for k, v in result.items() if k != "accounts"}
    client = get_client()
    try:
        hl = list(result.get("highlights", []))
        if ex == "B":  # gap opportunities lead the interpretation
            hl = result.get("gaps", {}).get("highlights", []) + hl
        llm = {**client.interpret(ex, {"highlights": hl, "caveat": result.get("caveat")}), "model": client.name}
    except Exception as e:
        llm = {"summary": "", "bullets": [], "error": str(e)[:300], "model": client.name}
    rid, at = _save_run(s, ex, f, result, llm)
    return {"run_id": rid, "created_at": at.isoformat(), "result": result, "llm": llm}


@router.get("/exercises/{ex}/latest")
def latest(ex: str, s: DB = Depends(get_db)):
    run = s.one("SELECT * FROM analysis_runs WHERE exercise=%s ORDER BY id DESC LIMIT 1", (ex.upper(),))
    if not run:
        return {"run_id": None}
    return {"run_id": run["id"], "created_at": iso(run["created_at"]), "data_as_of": iso(run["data_as_of"]),
            "params": unj(run["params"]), "result": unj(run["result"]), "llm": unj(run["llm_output"])}


_CONCEPT_FIELDS = ("title", "platform", "format", "hook", "visual_cue", "outline", "cta", "target_country", "audience",
                   "rationale", "status", "repurpose_on")


def _concept(c: dict) -> dict:
    return {**c, "created_at": iso(c["created_at"])}


@router.post("/concepts/generate")
def generate(f: Filters = Depends(filters_dep), n: int = 10, s: DB = Depends(get_db)):
    f = f.model_copy(update={"dataset_type": "viral_discovery"})
    fi = an.findings(s, f)
    client = get_client()
    concepts = client.generate_concepts(fi, n)
    run_id, _ = _save_run(s, "concepts", f, {"findings": fi}, {"model": client.name})
    cols = [k for k in _CONCEPT_FIELDS if k != "status"]
    s.many(f"INSERT INTO concept_ideas ({', '.join(cols)}, analysis_run_id) VALUES ({', '.join(['%s'] * (len(cols) + 1))})",
           [tuple(c.model_dump()[k] for k in cols) + (run_id,) for c in concepts])
    s.commit()
    out = s.all("SELECT * FROM concept_ideas WHERE analysis_run_id=%s ORDER BY id", (run_id,))
    return {"run_id": run_id, "model": client.name, "concepts": [_concept(c) for c in out]}


@router.get("/concepts")
def concepts(all: bool = False, s: DB = Depends(get_db)):
    last = s.val("SELECT analysis_run_id FROM concept_ideas ORDER BY id DESC LIMIT 1")
    if all:
        rows = s.all("SELECT * FROM concept_ideas ORDER BY id DESC")
    elif last is not None:
        rows = s.all("SELECT * FROM concept_ideas WHERE analysis_run_id=%s ORDER BY id", (last,))
    else:
        rows = s.all("SELECT * FROM concept_ideas ORDER BY id")
    return [_concept(c) for c in rows]


@router.put("/concepts/{cid}")
def edit_concept(cid: int, body: dict, s: DB = Depends(get_db)):
    if not s.val("SELECT 1 FROM concept_ideas WHERE id=%s", (cid,)):
        raise HTTPException(404, "Concept not found")
    sets = [k for k in _CONCEPT_FIELDS if k in body]  # column names come from this whitelist only
    if sets:
        s.run(f"UPDATE concept_ideas SET {', '.join(k + '=%s' for k in sets)} WHERE id=%s", [str(body[k]) for k in sets] + [cid])
        s.commit()
    return _concept(s.one("SELECT * FROM concept_ideas WHERE id=%s", (cid,)))
