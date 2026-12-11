"""Meta Graph API connector (Facebook Pages + Instagram professional accounts).

Verified against Meta's docs (Dec 2026): Instagram media insights return `views` (`plays` and `impressions` are
deprecated); Facebook Page video views come from `/{video-id}/video_insights?metric=total_video_views`.
Limits that matter: the official APIs only return data for accounts you own or manage with the right permissions
(Facebook: pages_show_list, pages_read_engagement, read_insights with a Page access token; Instagram:
instagram_basic and instagram_manage_insights). Competitor accounts generally need a third-party provider (Apify).
The token travels in an Authorization header, never in the URL (so `paging.next` URLs are not followed; the
`after` cursor is passed explicitly).
"""
from collections.abc import Callable
from datetime import datetime

import httpx

from ..processing.cleaning import parse_datetime
from .base import ConnectorError, RawAccount, RawContent, dig, register
from .config_models import MetaConfig
from .http import new_client

HOST = "https://graph.facebook.com"
INSTAGRAM_MAP = {"permalink": "content_url", "username": "creator", "timestamp": "published_date", "caption": "caption",
                 "like_count": "likes", "comments_count": "comments", "media_product_type": "content_type",
                 "thumbnail_url": "thumbnail_url", "views": "views"}
FACEBOOK_MAP = {"permalink_url": "content_url", "message": "caption", "created_time": "published_date",
                "total_video_views": "views", "reactions.summary.total_count": "reactions_total",
                "comments.summary.total_count": "comments", "shares.count": "shares", "length": "duration_sec"}
IG_FIELDS = "id,permalink,caption,timestamp,like_count,comments_count,media_product_type,media_type,thumbnail_url,username"
FB_FIELDS = ("id,permalink_url,description,title,created_time,length,"
             "reactions.summary(true).limit(0),comments.summary(true).limit(0)")
MAX_PAGES = 20


def map_item(platform: str, item: dict) -> dict:
    m = INSTAGRAM_MAP if platform == "instagram" else FACEBOOK_MAP
    return {canon: dig(item, src) for src, canon in m.items() if dig(item, src) is not None}


@register("meta_api", "instagram", "facebook")
class MetaGraphAPIConnector:
    source = "meta_api"

    def __init__(self, token: str, cfg: MetaConfig, client: httpx.Client | None = None):
        self.token, self.cfg = token, cfg
        self.http = client or new_client()
        self.warnings: list[str] = []

    def _get(self, path: str, **params) -> dict:
        try:
            r = self.http.get(f"{HOST}/{self.cfg.api_version}/{path.lstrip('/')}", params=params,
                              headers={"Authorization": f"Bearer {self.token}"})
        except httpx.HTTPError as e:
            raise ConnectorError(f"Could not reach the Graph API ({type(e).__name__})") from None
        if r.status_code >= 400:
            try:
                err = r.json().get("error", {})
                msg = f"{err.get('message', r.text[:200])} (code {err.get('code')})"
            except Exception:
                msg = r.text[:200]
            raise ConnectorError(f"Graph API {r.status_code}: {msg}")
        return r.json()

    def _paged(self, path: str, since: datetime, ts_field: str, limit: int, **params):
        """Yield items newest-first; stop at `since`, `limit` items or MAX_PAGES. Uses the `after` cursor, not `paging.next`."""
        after, n = None, 0
        for _ in range(MAX_PAGES):
            page = self._get(path, **params, limit=50, **({"after": after} if after else {}))
            for it in page.get("data", []):
                ts = it.get(ts_field)
                if ts and parse_datetime(ts) < since:
                    return
                yield it
                n += 1
                if n >= limit:
                    return
            after = (page.get("paging", {}).get("cursors", {}) or {}).get("after")
            if not after or not page.get("paging", {}).get("next"):
                return

    # -- connection test -------------------------------------------------------------------------------------------
    def test(self) -> dict:
        me = self._get("me", fields="id,name")
        detail: dict = {"token_owner": me.get("name") or me.get("id"), "api_version": self.cfg.api_version, "targets": []}
        for pid in self.cfg.fb_page_ids[:10]:
            detail["targets"].append(self._probe("facebook", pid, "id,name"))
        for iid in self.cfg.ig_user_ids[:10]:
            detail["targets"].append(self._probe("instagram", iid, "id,username"))
        bad = [t for t in detail["targets"] if not t["ok"]]
        detail["failed_targets"] = len(bad)
        return detail

    def _probe(self, platform: str, target: str, fields: str) -> dict:
        try:
            d = self._get(target, fields=fields)
            return {"platform": platform, "target": target, "ok": True, "name": d.get("name") or d.get("username")}
        except ConnectorError as e:
            return {"platform": platform, "target": target, "ok": False, "error": str(e)[:240]}

    # -- Instagram --------------------------------------------------------------------------------------------------
    def fetch_instagram(self, ig_id: str, since: datetime) -> list[RawContent]:
        prof = self._get(ig_id, fields="username,followers_count")
        out: list[RawContent] = []
        for m in self._paged(f"{ig_id}/media", since, "timestamp", self.cfg.max_items_per_target, fields=IG_FIELDS):
            if m.get("media_type") != "VIDEO" and m.get("media_product_type") not in ("REELS",):
                continue  # study scope is video / reels
            d = map_item("instagram", m)
            d["creator"] = m.get("username") or prof.get("username") or ig_id
            d["follower_count"] = prof.get("followers_count")
            d["content_type"] = "reel" if m.get("media_product_type") == "REELS" else "video"
            if self.cfg.fetch_views:
                d["views"] = self._ig_views(m["id"])
            out.append(RawContent(platform="instagram", data=d, raw=m))
        return out

    def _ig_views(self, media_id: str) -> int | None:
        try:
            res = self._get(f"{media_id}/insights", metric="views")
            row = (res.get("data") or [{}])[0]
            v = (row.get("values") or [{}])[0].get("value")
            return v if v is not None else (row.get("total_value") or {}).get("value")
        except ConnectorError as e:
            self.warnings.append(f"views for IG media {media_id}: {str(e)[:120]}")
            return None

    # -- Facebook ---------------------------------------------------------------------------------------------------
    def fetch_facebook(self, page_id: str, since: datetime) -> list[RawContent]:
        page = self._get(page_id, fields="name,username,followers_count,fan_count")
        creator = page.get("username") or page.get("name") or page_id
        followers = page.get("followers_count") or page.get("fan_count")
        seen: set[str] = set()
        out: list[RawContent] = []
        for edge in self.cfg.fb_edges:
            try:
                for v in self._paged(f"{page_id}/{edge}", since, "created_time", self.cfg.max_items_per_target, fields=FB_FIELDS):
                    if v["id"] in seen:
                        continue
                    seen.add(v["id"])
                    d = map_item("facebook", {**v, "message": v.get("description") or v.get("title")})
                    link = v.get("permalink_url") or f"/{page_id}/videos/{v['id']}/"
                    d["content_url"] = link if link.startswith("http") else "https://www.facebook.com" + link
                    d.update(creator=creator, follower_count=followers, title=v.get("title"),
                             content_type="reel" if edge == "video_reels" else "video")
                    if self.cfg.fetch_views:
                        d["views"] = self._fb_views(v["id"])
                    out.append(RawContent(platform="facebook", data=d, raw=v))
            except ConnectorError as e:
                self.warnings.append(f"{page_id}/{edge}: {str(e)[:160]}")
        return out

    def _fb_views(self, video_id: str) -> int | None:
        try:
            res = self._get(f"{video_id}/video_insights", metric="total_video_views", period="lifetime")
            row = (res.get("data") or [{}])[0]
            return (row.get("values") or [{}])[0].get("value")
        except ConnectorError as e:
            self.warnings.append(f"views for FB video {video_id}: {str(e)[:120]}")
            return None

    # -- BaseIngestionConnector ------------------------------------------------------------------------------------
    def fetch_account_content(self, platform: str, creator: str, since: datetime) -> list[RawContent]:
        return self.fetch_instagram(creator, since) if platform == "instagram" else self.fetch_facebook(creator, since)

    def fetch_search_content(self, platform: str, query_or_tag: str, since: datetime) -> list[RawContent]:
        raise NotImplementedError("Hashtag search is not part of the official API for this use case. Use Apify for discovery.")

    def fetch_account_profile(self, platform: str, creator: str) -> RawAccount:
        raise NotImplementedError("Follower counts come with the content rows.")

    def fetch_all(self, since: datetime, on_status: Callable[[str], None] | None = None) -> list[RawContent]:
        note = on_status or (lambda s: None)
        out: list[RawContent] = []
        for pid in self.cfg.fb_page_ids:
            note(f"Facebook page {pid}")
            try:
                out += self.fetch_facebook(pid, since)
            except ConnectorError as e:
                self.warnings.append(f"page {pid}: {str(e)[:160]}")
        for iid in self.cfg.ig_user_ids:
            note(f"Instagram account {iid}")
            try:
                out += self.fetch_instagram(iid, since)
            except ConnectorError as e:
                self.warnings.append(f"instagram {iid}: {str(e)[:160]}")
        return out
