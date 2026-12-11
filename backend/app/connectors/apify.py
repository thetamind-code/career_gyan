"""Apify connector (Instagram + Facebook scrapers). Runs an actor, waits for it, reads its dataset.

Apify API (https://docs.apify.com/api/v2): POST /acts/{actor}/runs starts a run with the input JSON as the body,
GET /actor-runs/{id} reports status, GET /datasets/{id}/items returns the rows. The token goes in an Authorization
header, never in the URL, so it cannot leak into logs or error messages. Actor output fields differ per actor; the
field map is editable in Settings > Upload & Ingest > API connectors.
"""
import time
from collections.abc import Callable
from datetime import datetime, timedelta

import httpx

from .base import ConnectorError, RawAccount, RawContent, dig, register
from .config_models import APIFY_DEFAULT_INPUT, ApifyConfig
from .http import new_client

API = "https://api.apify.com/v2"
INSTAGRAM_MAP = {"url": "content_url", "ownerUsername": "creator", "timestamp": "published_date",
                 "videoPlayCount": "views", "likesCount": "likes", "commentsCount": "comments", "caption": "caption",
                 "hashtags": "hashtags", "videoDuration": "duration_sec", "displayUrl": "thumbnail_url",
                 "type": "content_type"}
# Facebook field names differ between actors; check the actor's output sample and edit the map if needed.
FACEBOOK_MAP: dict[str, str] = {"url": "content_url", "pageName": "creator", "time": "published_date", "text": "caption",
                                "viewsCount": "views", "likes": "likes", "comments": "comments", "shares": "shares"}
DEFAULT_MAPS = {"instagram": INSTAGRAM_MAP, "facebook": FACEBOOK_MAP}
TERMINAL_BAD = {"FAILED", "ABORTED", "TIMED-OUT"}
MAX_ROWS = 20_000


def map_item(platform: str, item: dict, field_map: dict[str, str] | None = None) -> dict:
    m = {**DEFAULT_MAPS.get(platform, FACEBOOK_MAP), **(field_map or {})}
    out = {canon: dig(item, src) for src, canon in m.items() if dig(item, src) is not None}
    if isinstance(out.get("hashtags"), list):
        out["hashtags"] = ",".join(str(h) for h in out["hashtags"])
    return out


def _url_for(platform: str, target: str) -> str:
    if target.startswith(("http://", "https://")):
        return target
    t = target.lstrip("@").strip("/")
    return f"https://www.instagram.com/{t}/" if platform == "instagram" else f"https://www.facebook.com/{t}"


def build_input(cfg: ApifyConfig, targets: list[str], since: datetime) -> dict:
    """Fill {{placeholders}} in the input template. Placeholders are replaced only when they are the whole value."""
    def fill(v):
        if isinstance(v, dict):
            return {k: fill(x) for k, x in v.items()}
        if isinstance(v, list):
            return [fill(x) for x in v]
        if v == "{{targets}}":
            return [t.lstrip("@") for t in targets]
        if v == "{{hashtags}}":
            return list(cfg.hashtags)
        if v == "{{target_urls}}":
            return [{"url": _url_for(cfg.platform, t)} for t in targets]
        if v == "{{limit}}":
            return cfg.results_limit
        if v == "{{since}}":
            return since.strftime("%Y-%m-%d")
        return v
    # `{{targets}}` inside a list ([ "{{targets}}" ]) should splice, not nest
    tpl = cfg.input if cfg.input is not None else APIFY_DEFAULT_INPUT[cfg.platform]
    filled = fill(tpl)

    def flatten(v):
        if isinstance(v, dict):
            return {k: flatten(x) for k, x in v.items()}
        if isinstance(v, list):
            out = []
            for x in v:
                x = flatten(x)
                out += x if isinstance(x, list) and len(v) == 1 else [x]
            return out
        return v
    return flatten(filled)


@register("apify", "instagram", "facebook")
class ApifyConnector:
    source = "apify"

    def __init__(self, token: str, cfg: ApifyConfig, client: httpx.Client | None = None,
                 sleep: Callable[[float], None] | None = None):
        self.token, self.cfg = token, cfg
        self.http = client or new_client()
        self.sleep = sleep or (lambda s: time.sleep(s))
        self.warnings: list[str] = []
        self.item_errors: list[dict] = []   # dataset items the actor returned as errors: {row_number, reason, raw_row}

    def _req(self, method: str, path: str, **kw) -> dict:
        try:
            r = self.http.request(method, f"{API}{path}", headers={"Authorization": f"Bearer {self.token}"}, **kw)
        except httpx.HTTPError as e:
            raise ConnectorError(f"Could not reach Apify ({type(e).__name__})") from None
        if r.status_code >= 400:
            try:
                msg = r.json().get("error", {}).get("message") or r.text[:200]
            except Exception:
                msg = r.text[:200]
            hint = " Check the API token." if r.status_code in (401, 403) else ""
            raise ConnectorError(f"Apify returned {r.status_code}: {msg}.{hint}")
        return r.json()

    @property
    def _actor(self) -> str:
        return self.cfg.actor_id.replace("/", "~")

    def test(self) -> dict:
        me = self._req("GET", "/users/me").get("data", {})
        detail = {"account": me.get("username"), "plan": (me.get("plan") or {}).get("id")}
        actor = self._req("GET", f"/acts/{self._actor}").get("data", {})  # 404 here = wrong actor id
        detail["actor"] = actor.get("title") or actor.get("name") or self.cfg.actor_id
        return detail

    def run(self, targets: list[str], since: datetime, on_status: Callable[[str], None] | None = None) -> list[RawContent]:
        note = on_status or (lambda s: None)
        run = self._req("POST", f"/acts/{self._actor}/runs", json=build_input(self.cfg, targets, since))["data"]
        run_id, dataset = run["id"], run["defaultDatasetId"]
        note(f"Apify run {run_id} started")
        deadline = time.monotonic() + self.cfg.max_wait_sec
        status = run.get("status", "READY")
        while status not in ("SUCCEEDED", *TERMINAL_BAD):
            if time.monotonic() > deadline:
                try:
                    self._req("POST", f"/actor-runs/{run_id}/abort")
                except ConnectorError:
                    pass
                raise ConnectorError(f"Apify run {run_id} did not finish within {self.cfg.max_wait_sec}s and was aborted")
            self.sleep(5)
            status = self._req("GET", f"/actor-runs/{run_id}")["data"]["status"]
        if status != "SUCCEEDED":
            raise ConnectorError(f"Apify run {run_id} ended with status {status}")
        items: list[dict] = []
        while len(items) < MAX_ROWS:
            page = self._req("GET", f"/datasets/{dataset}/items", params={"format": "json", "clean": "true",
                                                                          "offset": len(items), "limit": 1000})
            if not isinstance(page, list) or not page:
                break
            items += page
        out: list[RawContent] = []
        skipped = 0
        for n, it in enumerate(items, start=1):
            if not isinstance(it, dict) or it.get("error"):
                skipped += 1
                self.item_errors.append({"row_number": n, "reason": _item_error(it), "raw_row": it})
                continue
            out.append(RawContent(platform=self.cfg.platform, data=map_item(self.cfg.platform, it, self.cfg.field_map), raw=it))
        if skipped:
            self.warnings.append(f"{skipped} dataset item(s) were errors and skipped")
        return out

    def fetch_account_content(self, platform: str, creator: str, since: datetime) -> list[RawContent]:
        return self.run([creator], since)

    def fetch_search_content(self, platform: str, query_or_tag: str, since: datetime) -> list[RawContent]:
        return self.run([query_or_tag], since)

    def fetch_account_profile(self, platform: str, creator: str) -> RawAccount:
        raise NotImplementedError("Profiles come from the content rows (follower_count) when the actor returns them")


def _item_error(it) -> str:
    """A readable reason for a dataset item that is an error (Apify puts it in `error` / `errorDescription`)."""
    if not isinstance(it, dict):
        return f"Dataset item is not an object ({type(it).__name__})"
    parts = [str(it[k]) for k in ("error", "errorDescription") if it.get(k) and str(it[k]) not in ("True", "true")]
    where = it.get("url") or it.get("inputUrl") or it.get("username")
    return ": ".join(parts) + (f" ({where})" if where else "") if parts else "Provider returned an error item"


def since_from(cfg_days: int, now: datetime | None = None) -> datetime:
    return (now or datetime.utcnow()) - timedelta(days=cfg_days)
