"""Stage A relevance: weighted keyword/hashtag score against ref_keywords."""
import re
from functools import lru_cache

from ..db import DB


@lru_cache(maxsize=8)
def _compile(items: tuple[tuple[str, float], ...]) -> list[tuple[re.Pattern, float]]:
    out = []
    for kw, w in items:
        esc = re.escape(kw.lower().strip())
        pat = esc if not re.match(r"\w", kw) else rf"(?<![A-Za-z0-9]){esc}(?![A-Za-z0-9])"
        out.append((re.compile(pat), w))
    return out


def load_keywords(db: DB) -> tuple[tuple[str, float], ...]:
    return tuple((k["keyword"], float(k["weight"])) for k in db.all("SELECT keyword, weight FROM ref_keywords"))


def keyword_score(text: str, keywords: tuple[tuple[str, float], ...]) -> float:
    t = (text or "").lower().replace("#", " ")
    return round(sum(w for pat, w in _compile(keywords) if pat.search(t)), 2)


def text_for_scoring(row: dict) -> str:
    return " ".join(str(row.get(k) or "") for k in ("caption", "title", "hashtags", "tags", "transcript"))
