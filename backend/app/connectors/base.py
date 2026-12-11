"""Connector layer: every source returns RawContent / RawAccount mapped to the canonical section-3 fields."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

import pandas as pd


@dataclass
class RawContent:
    platform: str
    data: dict            # canonical field -> value (content_url, creator, caption, published_date, views, ...)
    raw: dict = field(default_factory=dict)


@dataclass
class RawAccount:
    platform: str
    creator: str
    followers: int | None = None
    following: int | None = None
    posts_count: int | None = None
    bio: str = ""
    is_verified: bool = False


class ConnectorError(RuntimeError):
    """A readable failure from an external API. Never contains tokens."""


def dig(item: dict, path: str):
    """Value at a dotted path ('reactions.summary.total_count'), or None."""
    cur = item
    for k in path.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


class BaseIngestionConnector(Protocol):
    source: str

    def fetch_account_content(self, platform: str, creator: str, since: datetime) -> list[RawContent]: ...
    def fetch_search_content(self, platform: str, query_or_tag: str, since: datetime) -> list[RawContent]: ...
    def fetch_account_profile(self, platform: str, creator: str) -> RawAccount: ...


REGISTRY: dict[tuple[str, str], type] = {}


def register(source: str, *platforms: str):
    def deco(cls):
        for p in platforms:
            REGISTRY[(source, p)] = cls
        return cls
    return deco


def to_frame(items: list[RawContent], collected_at: datetime) -> pd.DataFrame:
    rows = [{**i.data, "platform": i.platform, "data_collected_at": collected_at.isoformat()} for i in items]
    return pd.DataFrame(rows)


REQUIRED_COLUMNS = ["content_url", "creator", "caption", "published_date", "views", "likes", "comments", "data_collected_at"]


def to_ingest_frame(items: list[RawContent], collected_at: datetime) -> pd.DataFrame:
    """Frame for run_batch: always carries every required column so the file-ingest mapping check passes."""
    df = to_frame(items, collected_at)
    for c in REQUIRED_COLUMNS:
        if c not in df:
            df[c] = None
    return df
