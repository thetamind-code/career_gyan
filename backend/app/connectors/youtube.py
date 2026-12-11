"""YouTube Data API v3 connector. Public stats for any public video/channel, no scraper needed.

Quota (verify current rules in the API docs): default 10,000 units/day. channels.list, playlistItems.list and
videos.list cost 1 unit; search.list costs 100. So we list a channel's uploads playlist instead of keyword search.
"""
import logging
import re
from datetime import datetime

import httpx

from ..config import settings
from ..processing.cleaning import parse_datetime, parse_duration
from .base import RawAccount, RawContent, register

log = logging.getLogger("instaveda.youtube")
API = "https://www.googleapis.com/youtube/v3"
COST = {"channels": 1, "playlistItems": 1, "videos": 1, "search": 100}


class QuotaExceeded(RuntimeError):
    pass


def map_video(item: dict) -> dict:
    """Field mapping (section 9): snippet/statistics/contentDetails -> canonical fields."""
    sn, st, cd = item.get("snippet", {}), item.get("statistics", {}), item.get("contentDetails", {})
    dur = parse_duration(cd.get("duration"))
    vid = item["id"] if isinstance(item["id"], str) else item["id"].get("videoId")
    is_short = dur is not None and dur <= 60
    return {
        "content_url": f"https://www.youtube.com/{'shorts/' if is_short else 'watch?v='}{vid}",
        "creator": sn.get("channelTitle", ""),
        "title": sn.get("title", ""), "description": sn.get("description", ""),
        "caption": (sn.get("title", "") + "\n" + sn.get("description", "")).strip(),
        "published_date": sn.get("publishedAt"),
        "views": st.get("viewCount"), "likes": st.get("likeCount"),  # likeCount absent when hidden -> hidden likes
        "comments": st.get("commentCount"), "duration_sec": dur, "tags": ",".join(sn.get("tags", [])),
        "thumbnail_url": (sn.get("thumbnails", {}).get("high") or {}).get("url"),
        "language": sn.get("defaultAudioLanguage") or sn.get("defaultLanguage"),
    }


@register("youtube_api", "youtube")
class YouTubeDataAPIConnector:
    source = "youtube_api"

    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None):
        self.key = api_key or settings.youtube_api_key
        self.http = client or httpx.Client(timeout=30)
        self.quota_used = 0

    def _get(self, endpoint: str, **params) -> dict:
        cost = COST.get(endpoint, 1)
        if self.quota_used + cost > settings.youtube_daily_quota:
            raise QuotaExceeded(f"YouTube quota guard: {self.quota_used}+{cost} > {settings.youtube_daily_quota}")
        r = self.http.get(f"{API}/{endpoint}", params={**params, "key": self.key})
        r.raise_for_status()
        self.quota_used += cost
        log.info("youtube %s cost=%s used=%s/%s", endpoint, cost, self.quota_used, settings.youtube_daily_quota)
        return r.json()

    def _channel(self, creator: str) -> dict:
        p = {"part": "snippet,statistics,contentDetails"}
        p.update({"id": creator} if re.fullmatch(r"UC[\w-]{20,}", creator) else {"forHandle": "@" + creator.lstrip("@")})
        items = self._get("channels", **p).get("items", [])
        if not items:
            raise LookupError(f"YouTube channel not found: {creator}")
        return items[0]

    def fetch_account_profile(self, platform: str, creator: str) -> RawAccount:
        ch = self._channel(creator)
        st = ch.get("statistics", {})
        return RawAccount(platform="youtube", creator=creator.lstrip("@").lower(),
                          followers=int(st["subscriberCount"]) if "subscriberCount" in st else None,
                          posts_count=int(st.get("videoCount", 0)), bio=ch["snippet"].get("description", ""))

    def fetch_account_content(self, platform: str, creator: str, since: datetime) -> list[RawContent]:
        ch = self._channel(creator)
        subs = ch.get("statistics", {}).get("subscriberCount")
        playlist = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        ids: list[str] = []
        token = None
        while True:
            page = self._get("playlistItems", part="contentDetails", playlistId=playlist, maxResults=50,
                             **({"pageToken": token} if token else {}))
            stop = False
            for it in page.get("items", []):
                if parse_datetime(it["contentDetails"].get("videoPublishedAt")) < since:
                    stop = True
                    continue
                ids.append(it["contentDetails"]["videoId"])
            token = page.get("nextPageToken")
            if stop or not token:
                break
        out: list[RawContent] = []
        for i in range(0, len(ids), 50):
            vids = self._get("videos", part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]))
            for v in vids.get("items", []):
                d = map_video(v)
                d["follower_count"] = subs
                out.append(RawContent(platform="youtube", data=d, raw=v))
        return out

    def fetch_search_content(self, platform: str, query_or_tag: str, since: datetime) -> list[RawContent]:
        res = self._get("search", part="id", q=query_or_tag, type="video", maxResults=50,
                        publishedAfter=since.strftime("%Y-%m-%dT%H:%M:%SZ"), videoDuration="short")
        ids = [i["id"]["videoId"] for i in res.get("items", [])]
        out: list[RawContent] = []
        for i in range(0, len(ids), 50):
            for v in self._get("videos", part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50])).get("items", []):
                out.append(RawContent(platform="youtube", data=map_video(v), raw=v))
        return out
