"""Column-alias mapping: detect which file column feeds which canonical field."""
import re
from pathlib import Path

import yaml

from ..config import settings

REQUIRED = ["content_url", "creator", "caption", "published_date", "views", "likes", "comments", "data_collected_at"]
CANONICAL = ["platform", "content_url", "creator", "caption", "published_date", "views", "likes", "comments",
             "data_collected_at", "country_topic", "content_category", "language", "content_type", "title",
             "description", "shares", "saves", "reactions_total", "duration_sec", "hashtags", "tags", "mentions",
             "transcript", "audio_title", "thumbnail_url", "follower_count", "is_collab", "is_paid_partnership"]


class MissingColumnsError(ValueError):
    def __init__(self, missing: list[str]):
        self.missing = missing
        super().__init__("Missing required column(s): " + ", ".join(missing) +
                         ". Add them to the file or map an alias in Settings > Column mapping.")


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def mapping_path() -> Path:
    return Path(settings.config_dir) / "column_mapping.yaml"


def load_aliases() -> dict[str, list[str]]:
    with open(mapping_path(), encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return {k: [str(a) for a in v] for k, v in data.items()}


def save_aliases(data: dict[str, list[str]]) -> None:
    unknown = set(data) - set(CANONICAL)
    if unknown:
        raise ValueError(f"Unknown canonical field(s): {sorted(unknown)}")
    with open(mapping_path(), "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)


def detect_mapping(columns: list[str], override: dict[str, str] | None = None,
                   aliases: dict[str, list[str]] | None = None) -> dict[str, str]:
    """canonical -> source column. Exact canonical names win over aliases; `override` wins over everything."""
    aliases = aliases or load_aliases()
    by_norm: dict[str, str] = {}
    for c in columns:
        by_norm.setdefault(norm(c), c)
    out: dict[str, str] = {}
    for canon in CANONICAL:
        for alias in [canon, *aliases.get(canon, [])]:
            hit = by_norm.get(norm(alias))
            if hit is not None and hit not in out.values():
                out[canon] = hit
                break
    for canon, src in (override or {}).items():
        if canon in CANONICAL and src in columns:
            out[canon] = src
        elif canon in CANONICAL and not src:
            out.pop(canon, None)
    return out


def missing_required(mapping: dict[str, str]) -> list[str]:
    miss = [c for c in REQUIRED if c not in mapping]
    if "caption" in miss and ("title" in mapping or "description" in mapping):
        miss.remove("caption")  # YouTube: caption = title + description
    return miss


def check_required(mapping: dict[str, str]) -> None:
    miss = missing_required(mapping)
    if miss:
        raise MissingColumnsError(miss)
