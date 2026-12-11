"""Validated, non-secret settings for each API connector, plus the editable defaults shown in the UI."""
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ..processing.mapping import CANONICAL

ACTOR_RE = re.compile(r"^[A-Za-z0-9_.-]+([/~][A-Za-z0-9_.-]+)?$")
VERSION_RE = re.compile(r"^v\d{1,2}\.\d$")
ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")

APIFY_DEFAULT_ACTORS = {"instagram": "apify/instagram-reel-scraper", "facebook": "apify/facebook-posts-scraper"}
# {{targets}} -> list of names, {{target_urls}} -> [{"url": ...}], {{limit}} -> results_limit, {{since}} -> YYYY-MM-DD
APIFY_DEFAULT_INPUT = {
    "instagram": {"username": "{{targets}}", "resultsLimit": "{{limit}}"},
    "facebook": {"startUrls": "{{target_urls}}", "resultsLimit": "{{limit}}"},
}


def _clean_list(v: list[str], pattern: re.Pattern | None, what: str, cap: int = 200) -> list[str]:
    out: list[str] = []
    for x in v:
        x = str(x).strip()
        if not x:
            continue
        if pattern and not pattern.match(x):
            raise ValueError(f"{what}: '{x[:40]}' is not a valid id")
        if x not in out:
            out.append(x)
    if len(out) > cap:
        raise ValueError(f"At most {cap} {what}")
    return out


class ApifyConfig(BaseModel):
    actor_id: str = APIFY_DEFAULT_ACTORS["instagram"]
    platform: Literal["instagram", "facebook"] = "instagram"
    targets: list[str] = []
    hashtags: list[str] = []                     # optional; used where the actor input contains {{hashtags}}
    input: dict | None = None                    # None -> the default template for the platform
    field_map: dict[str, str] = {}               # actor output field -> canonical field (overrides the built-in map)
    results_limit: int = Field(default=50, ge=1, le=1000)
    since_days: int = Field(default=7, ge=1, le=365)
    max_wait_sec: int = Field(default=600, ge=30, le=3600)
    dataset_type: Literal["viral_discovery", "competitor_monitoring"] = "viral_discovery"

    @field_validator("actor_id")
    @classmethod
    def _actor(cls, v: str) -> str:
        v = v.strip()
        if not ACTOR_RE.match(v):
            raise ValueError("Actor ID looks like 'username/actor-name' or 'username~actor-name'")
        return v

    @field_validator("targets")
    @classmethod
    def _targets(cls, v: list[str]) -> list[str]:
        out = _clean_list(v, None, "targets")
        if any(len(x) > 300 for x in out):
            raise ValueError("A target is too long")
        return out

    @field_validator("hashtags")
    @classmethod
    def _tags(cls, v: list[str]) -> list[str]:
        out = _clean_list([x.strip().lstrip("#") for x in v], re.compile(r"^[\w]{1,100}$"), "hashtags", 50)
        return out

    @field_validator("field_map")
    @classmethod
    def _map(cls, v: dict[str, str]) -> dict[str, str]:
        bad = sorted({c for c in v.values() if c not in CANONICAL})
        if bad:
            raise ValueError("Unknown canonical field(s): " + ", ".join(bad))
        return {str(k).strip(): c for k, c in v.items() if str(k).strip()}


class MetaConfig(BaseModel):
    api_version: str = "v25.0"
    fb_page_ids: list[str] = []
    ig_user_ids: list[str] = []                  # Instagram business/creator account ids (not usernames)
    fb_edges: list[Literal["videos", "video_reels"]] = ["videos", "video_reels"]
    fetch_views: bool = True                     # one extra call per video (IG insights `views`, FB `total_video_views`)
    max_items_per_target: int = Field(default=100, ge=1, le=500)
    since_days: int = Field(default=7, ge=1, le=365)
    dataset_type: Literal["viral_discovery", "competitor_monitoring"] = "competitor_monitoring"

    @field_validator("api_version")
    @classmethod
    def _ver(cls, v: str) -> str:
        v = v.strip()
        if not VERSION_RE.match(v):
            raise ValueError("API version looks like v25.0")
        return v

    @field_validator("fb_page_ids")
    @classmethod
    def _pages(cls, v: list[str]) -> list[str]:
        return _clean_list(v, ID_RE, "Facebook Page ids", 50)

    @field_validator("ig_user_ids")
    @classmethod
    def _igs(cls, v: list[str]) -> list[str]:
        return _clean_list(v, ID_RE, "Instagram account ids", 50)


MODELS = {"apify": ApifyConfig, "meta_api": MetaConfig}
LABELS = {"apify": "Apify", "meta_api": "Facebook Graph API"}
