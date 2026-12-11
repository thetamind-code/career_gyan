"""Pure, testable cleaning functions. Bad rows are returned as rejects, never silently dropped."""
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pandas as pd

PLATFORM_TYPES = {
    "instagram": {"reel", "post"},
    "facebook": {"reel", "video", "live", "post"},
    "youtube": {"short", "video", "live"},
}
TYPE_ALIASES = {
    "reels": "reel", "clips": "reel", "video": "video", "videos": "video", "shorts": "short", "short": "short",
    "reel": "reel", "post": "post", "posts": "post", "image": "post", "photo": "post", "sidecar": "post",
    "carousel": "post", "live": "live", "livestream": "live", "clip": "reel",
}
SHORT_FORM = {"reel", "short"}
NULLISH = {"", "n/a", "na", "none", "null", "nan", "hidden", "-", "--", "—"}
_MULT = {"k": 1e3, "m": 1e6, "mn": 1e6, "b": 1e9, "l": 1e5, "lac": 1e5, "lakh": 1e5, "lakhs": 1e5, "cr": 1e7, "crore": 1e7}


class RowError(ValueError):
    pass


def is_blank(v: object) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    if v is pd.NaT:
        return True
    return isinstance(v, str) and v.strip().lower() in NULLISH


def parse_count(v: object) -> int | None:
    """`1.2M`, `540K`, `12,300`, `1,23,456`, `1.5 lakh`, `-1` -> int. Blank/hidden markers -> None."""
    if is_blank(v):
        return None
    if isinstance(v, bool):
        raise RowError(f"not a number: {v!r}")
    if isinstance(v, (int, float)):
        return int(round(float(v)))
    s = str(v).strip().lower().replace(",", "").replace("_", "").replace(" ", "")
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)([a-z]*)", s)
    if not m or (m.group(2) and m.group(2) not in _MULT):
        raise RowError(f"not a number: {v!r}")
    return int(round(float(m.group(1)) * _MULT.get(m.group(2), 1)))


_REL = re.compile(r"^(\d+)\s*(mo|min|m|h|hr|d|w|y)[a-z]*\s*ago$")
_REL_UNITS = {"m": "minutes", "min": "minutes", "h": "hours", "hr": "hours", "d": "days", "w": "weeks"}


def parse_datetime(v: object, ref: datetime | None = None) -> datetime:
    """-> naive UTC datetime. Supports ISO, epoch s/ms, pandas/datetime objects and `3d ago`."""
    if is_blank(v):
        raise RowError("missing date")
    ref = ref or datetime.utcnow()
    if isinstance(v, (datetime, pd.Timestamp)):
        ts = pd.Timestamp(v)
        return (ts.tz_convert("UTC").tz_localize(None) if ts.tzinfo else ts).to_pydatetime()
    if isinstance(v, (int, float)):
        x = float(v)
        if x > 1e11:
            x /= 1000.0
        return datetime.fromtimestamp(x, tz=timezone.utc).replace(tzinfo=None)
    s = str(v).strip().lower()
    if re.fullmatch(r"\d{9,13}(\.\d+)?", s):
        return parse_datetime(float(s))
    if s in ("today", "just now", "now"):
        return ref
    if s == "yesterday":
        return ref - timedelta(days=1)
    m = _REL.match(s)
    if m:
        n, u = int(m.group(1)), m.group(2)
        if u == "mo":
            return ref - timedelta(days=30 * n)
        if u == "y":
            return ref - timedelta(days=365 * n)
        return ref - timedelta(**{_REL_UNITS[u]: n})
    try:
        ts = pd.Timestamp(str(v).strip())
    except Exception as e:
        raise RowError(f"unparseable date: {v!r}") from e
    if ts is pd.NaT:
        raise RowError(f"unparseable date: {v!r}")
    return (ts.tz_convert("UTC").tz_localize(None) if ts.tzinfo else ts).to_pydatetime()


_ISO_DUR = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?$")


def parse_duration(v: object) -> int | None:
    """ISO 8601 (`PT1M2S`), `m:ss`, `h:mm:ss` or plain seconds -> seconds."""
    if is_blank(v):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).strip().upper()
    m = _ISO_DUR.match(s)
    if m and any(m.groups()):
        d, h, mi, sec = (float(x) if x else 0 for x in m.groups())
        return int(d * 86400 + h * 3600 + mi * 60 + sec)
    if ":" in s:
        parts = [int(float(p)) for p in s.split(":")]
        out = 0
        for p in parts:
            out = out * 60 + p
        return out
    try:
        return int(float(s))
    except ValueError:
        return None


def infer_platform(url: str) -> str | None:
    host = (urlparse(url if "//" in url else "//" + url).hostname or "").lower()
    if host.endswith("instagram.com") or host == "instagr.am":
        return "instagram"
    if host.endswith("facebook.com") or host.endswith("fb.watch") or host.endswith("fb.com"):
        return "facebook"
    if host.endswith("youtube.com") or host.endswith("youtu.be"):
        return "youtube"
    return None


def extract_external_id(platform: str, url: str) -> str | None:
    u = urlparse(url if "//" in url else "//" + url)
    path = u.path.rstrip("/")
    q = parse_qs(u.query)
    if platform == "instagram":
        m = re.search(r"/(?:reel|reels|p|tv)/([A-Za-z0-9_-]+)", path)
        return m.group(1) if m else None
    if platform == "youtube":
        if (u.hostname or "").endswith("youtu.be"):
            return path.lstrip("/").split("/")[0] or None
        if "v" in q:
            return q["v"][0]
        m = re.search(r"/(?:shorts|live|embed)/([A-Za-z0-9_-]{6,})", path)
        return m.group(1) if m else None
    if platform == "facebook":
        if (u.hostname or "").endswith("fb.watch"):
            return path.lstrip("/").split("/")[0] or None
        if "v" in q:
            return q["v"][0]
        m = re.search(r"/(?:reel|videos|posts|share/[rvp])/(?:[^/]+/)?(\d+|[A-Za-z0-9_-]{6,})$", path)
        if m:
            return m.group(1)
        m = re.search(r"/(\d{6,})", path)
        return m.group(1) if m else None
    return None


def infer_content_type(platform: str, url: str, col_value: object, duration: int | None) -> str | None:
    p = urlparse(url if "//" in url else "//" + url).path.lower()
    if "/reel/" in p or "/reels/" in p:
        return "reel"
    if "/shorts/" in p:
        return "short"
    if "/live/" in p:
        return "live"
    if not is_blank(col_value):
        t = TYPE_ALIASES.get(str(col_value).strip().lower())
        if t == "video" and platform == "instagram":
            t = "reel"
        if t == "short" and platform != "youtube":
            t = "reel"
        if t == "reel" and platform == "youtube":
            t = "short"
        return t
    if platform == "instagram":
        return "post" if "/p/" in p else "reel"
    if platform == "youtube":
        # Shorts can be up to 3 minutes. Without a /shorts/ URL or a type column we use duration as a hint.
        return "short" if duration is not None and duration <= 180 and "watch" not in p else "video"
    return "video"


def clean_handle(v: object) -> str:
    s = str(v).strip()
    s = re.sub(r"^https?://(www\.)?(instagram|facebook|youtube)\.com/", "", s, flags=re.I)
    return s.lstrip("@").strip("/").lower()


def _clean_text(v: object) -> str | None:
    return None if is_blank(v) else re.sub(r"[ \t]+", " ", str(v)).strip()


def _bool(v: object) -> bool | None:
    if is_blank(v):
        return None
    return str(v).strip().lower() in ("1", "true", "yes", "y", "t")


@dataclass
class CleanResult:
    rows: list[dict] = field(default_factory=list)
    rejects: list[dict] = field(default_factory=list)  # {row_number, raw_row, reason}
    duplicates: int = 0


def _jsonable(d: dict) -> dict:
    return {str(k): (None if is_blank(v) and not isinstance(v, str) else (v if isinstance(v, (int, float, str, bool)) else str(v)))
            for k, v in d.items()}


def clean_frame(df: pd.DataFrame, mapping: dict[str, str], row_offset: int = 0,
                default_platform: str | None = None) -> CleanResult:
    """Normalise one chunk. `mapping` is canonical -> source column. row_number is the 1-based spreadsheet row."""
    res = CleanResult()
    inv = {v: k for k, v in mapping.items()}
    best: dict[tuple[str, str], dict] = {}
    likes_src_is_reactions = "reaction" in re.sub(r"[^a-z]", "", mapping.get("likes", "").lower())

    for i, raw in enumerate(df.to_dict("records")):
        rownum = row_offset + i + 2
        r = {inv[k]: v for k, v in raw.items() if k in inv}
        try:
            row = _clean_row(r, likes_src_is_reactions, default_platform)
        except RowError as e:
            res.rejects.append({"row_number": rownum, "raw_row": _jsonable(raw), "reason": str(e)})
            continue
        row["_row_number"] = rownum
        row["_raw"] = _jsonable(raw)
        key = (row["platform"], row["external_id"])
        prev = best.get(key)
        if prev is None:
            best[key] = row
        else:
            res.duplicates += 1
            if row["data_collected_at"] >= prev["data_collected_at"]:
                best[key] = row
    res.rows = list(best.values())
    return res


def _clean_row(r: dict, likes_src_is_reactions: bool, default_platform: str | None) -> dict:
    url = _clean_text(r.get("content_url"))
    if not url:
        raise RowError("missing content_url")
    platform = None if is_blank(r.get("platform")) else str(r["platform"]).strip().lower()
    if platform not in PLATFORM_TYPES:
        platform = infer_platform(url) or default_platform
    if platform not in PLATFORM_TYPES:
        raise RowError("cannot infer platform from content_url")
    ext = extract_external_id(platform, url)
    if not ext:
        raise RowError(f"cannot parse {platform} id from content_url")

    creator = None if is_blank(r.get("creator")) else clean_handle(r["creator"])
    if not creator:
        raise RowError("missing creator")

    collected = parse_datetime(r.get("data_collected_at")) if not is_blank(r.get("data_collected_at")) else None
    if collected is None:
        raise RowError("missing data_collected_at")
    published = parse_datetime(r.get("published_date"), ref=collected)

    views = parse_count(r.get("views"))
    if views is None:
        raise RowError("missing views")
    if views < 0:
        raise RowError("negative views")
    likes = parse_count(r.get("likes"))
    likes_hidden = likes is None or likes < 0
    if likes_hidden:
        likes = None
    comments = parse_count(r.get("comments"))
    if comments is not None and comments < 0:
        comments = None
    shares = parse_count(r.get("shares"))
    if shares is not None and shares < 0:
        shares = None
    saves = parse_count(r.get("saves"))
    reactions_total = parse_count(r.get("reactions_total"))
    likes_basis = "likes"
    if platform == "facebook" and (likes_src_is_reactions or (likes is None and reactions_total is not None)):
        likes_basis = "reactions"
        if likes is None and reactions_total is not None:
            likes, likes_hidden = reactions_total, False

    duration = parse_duration(r.get("duration_sec"))
    ctype = infer_content_type(platform, url, r.get("content_type"), duration)
    if ctype not in PLATFORM_TYPES[platform]:
        raise RowError(f"content type {ctype!r} is not valid for {platform}")

    title = _clean_text(r.get("title"))
    desc = _clean_text(r.get("description"))
    caption = _clean_text(r.get("caption"))
    if platform == "youtube" and (title or desc):
        caption = "\n".join(x for x in (title, desc) if x) if not caption else caption
    caption = caption or ""

    suspect: list[str] = []
    if published > collected + timedelta(days=1):
        suspect.append("future published_date")
    if likes is not None and views < likes:
        suspect.append("views < likes")

    like_rate = likes / views if likes is not None and views > 0 else None
    comment_rate = comments / views if comments is not None and views > 0 else None
    total_eng = ((likes or 0) + (comments or 0) + shares) / views if (
        shares is not None and likes is not None and views > 0) else None

    return {
        "platform": platform, "external_id": ext, "content_type": ctype, "is_short_form": ctype in SHORT_FORM,
        "content_url": url[:500], "creator": creator, "title": title[:500] if title else None, "caption": caption,
        "published_date": published, "views": views, "likes": likes, "likes_basis": likes_basis,
        "likes_hidden": likes_hidden, "comments": comments, "shares": shares, "saves": saves,
        "country_topic": _clean_text(r.get("country_topic")), "content_category": _clean_text(r.get("content_category")),
        "language": _clean_text(r.get("language")), "data_collected_at": collected,
        "like_rate": like_rate, "comment_rate": comment_rate, "total_engagement_rate": total_eng,
        "suspect": bool(suspect), "suspect_reason": ", ".join(suspect) or None,
        "description": desc, "reactions_total": reactions_total, "duration_sec": duration,
        "hashtags": _clean_text(r.get("hashtags")), "tags": _clean_text(r.get("tags")),
        "mentions": _clean_text(r.get("mentions")), "transcript": _clean_text(r.get("transcript")),
        "audio_title": _clean_text(r.get("audio_title")), "thumbnail_url": _clean_text(r.get("thumbnail_url")),
        "follower_count": parse_count(r.get("follower_count")), "is_collab": _bool(r.get("is_collab")),
        "is_paid_partnership": _bool(r.get("is_paid_partnership")),
    }
