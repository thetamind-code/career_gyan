"""Apify + Meta connectors: clients (mock transport) and the settings/test/run API."""
import json
from datetime import datetime, timedelta

import httpx
import pytest

from app.connectors import http as chttp
from app.connectors.apify import ApifyConnector, build_input
from app.connectors.base import ConnectorError
from app.connectors.config_models import ApifyConfig, MetaConfig
from app.connectors.meta import MetaGraphAPIConnector

TOKEN = "apify_api_SECRETTOKEN1234"
NOW = datetime.utcnow()


def _recent(days=1):
    return (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def apify_handler(calls, polls=2):
    state = {"n": 0}

    def h(req: httpx.Request):
        calls.append((req.method, req.url.path, req.headers.get("authorization"), str(req.url)))
        p = req.url.path
        if p == "/v2/users/me":
            return httpx.Response(200, json={"data": {"username": "careergyan", "plan": {"id": "FREE"}}})
        if p == "/v2/acts/apify~instagram-reel-scraper":
            return httpx.Response(200, json={"data": {"title": "Instagram Reel Scraper"}})
        if p == "/v2/acts/nobody~missing":
            return httpx.Response(404, json={"error": {"message": "Actor was not found"}})
        if p.endswith("/runs") and req.method == "POST":
            calls.append(("BODY", json.loads(req.content)))
            return httpx.Response(201, json={"data": {"id": "run1", "defaultDatasetId": "ds1", "status": "READY"}})
        if p == "/v2/actor-runs/run1":
            state["n"] += 1
            return httpx.Response(200, json={"data": {"status": "SUCCEEDED" if state["n"] >= polls else "RUNNING"}})
        if p == "/v2/datasets/ds1/items":
            if int(req.url.params.get("offset", 0)) > 0:
                return httpx.Response(200, json=[])
            return httpx.Response(200, json=[
                {"url": "https://www.instagram.com/reel/AAA111/", "ownerUsername": "studyabroadhub", "timestamp": _recent(),
                 "videoPlayCount": 900000, "likesCount": 40000, "commentsCount": 300, "caption": "Canada MS 2026 intake tips",
                 "hashtags": ["canada", "studyabroad"], "videoDuration": 22},
                {"url": "https://www.instagram.com/reel/BBB222/", "ownerUsername": "studyabroadhub", "timestamp": _recent(2),
                 "videoPlayCount": 700000, "likesCount": 20000, "commentsCount": 100, "caption": "IELTS vs PTE", "hashtags": []},
                {"error": "not_found", "url": "x"}])
        return httpx.Response(500)
    return h


def test_apify_run_maps_items_and_keeps_token_out_of_urls():
    calls = []
    cfg = ApifyConfig(targets=["@studyabroadhub"], results_limit=25)
    c = ApifyConnector(TOKEN, cfg, httpx.Client(transport=httpx.MockTransport(apify_handler(calls))), sleep=lambda s: None)
    items = c.run(cfg.targets, NOW - timedelta(days=7))
    assert len(items) == 2 and items[0].data["views"] == 900000 and items[0].data["hashtags"] == "canada,studyabroad"
    assert any("1 dataset item" in w for w in c.warnings)
    assert len(c.item_errors) == 1 and c.item_errors[0]["row_number"] == 3 and "not_found" in c.item_errors[0]["reason"] and c.item_errors[0]["raw_row"]["url"] == "x"
    body = next(x[1] for x in calls if x[0] == "BODY")
    assert body == {"username": ["studyabroadhub"], "resultsLimit": 25}
    http_calls = [x for x in calls if x[0] != "BODY"]
    assert all(x[2] == f"Bearer {TOKEN}" and TOKEN not in x[3] for x in http_calls)


def test_apify_test_and_errors():
    calls = []
    mk = lambda cfg: ApifyConnector(TOKEN, cfg, httpx.Client(transport=httpx.MockTransport(apify_handler(calls))), sleep=lambda s: None)  # noqa: E731
    d = mk(ApifyConfig()).test()
    assert d["account"] == "careergyan" and d["actor"] == "Instagram Reel Scraper"
    with pytest.raises(ConnectorError, match="not found"):
        mk(ApifyConfig(actor_id="nobody/missing")).test()


def test_apify_failed_and_timeout_runs():
    def failing(req):
        if req.method == "POST":
            return httpx.Response(201, json={"data": {"id": "r", "defaultDatasetId": "d", "status": "READY"}})
        return httpx.Response(200, json={"data": {"status": "FAILED"}})
    c = ApifyConnector(TOKEN, ApifyConfig(), httpx.Client(transport=httpx.MockTransport(failing)), sleep=lambda s: None)
    with pytest.raises(ConnectorError, match="FAILED"):
        c.run(["x"], NOW)


def test_apify_input_template_placeholders():
    cfg = ApifyConfig(platform="facebook", actor_id="apify/facebook-posts-scraper", results_limit=10)
    assert build_input(cfg, ["leverageedu", "https://www.facebook.com/x"], NOW) == {
        "startUrls": [{"url": "https://www.facebook.com/leverageedu"}, {"url": "https://www.facebook.com/x"}], "resultsLimit": 10}
    custom = ApifyConfig(input={"directUrls": ["{{target_urls}}"], "onlyPostsNewerThan": "{{since}}", "keep": 1})
    out = build_input(custom, ["abc"], datetime(2026, 12, 1))
    assert out == {"directUrls": [{"url": "https://www.instagram.com/abc/"}], "onlyPostsNewerThan": "2026-12-01", "keep": 1}


def test_apify_hashtags_placeholder_and_validation():
    cfg = ApifyConfig(hashtags=["#studyabroad", "studyinGermany", "studyabroad"], input={"hashtags": ["{{hashtags}}"], "n": "{{limit}}"})
    assert cfg.hashtags == ["studyabroad", "studyinGermany"]
    assert build_input(cfg, [], NOW) == {"hashtags": ["studyabroad", "studyinGermany"], "n": 50}
    with pytest.raises(ValueError):
        ApifyConfig(hashtags=["bad tag!"])


def test_config_validation():
    with pytest.raises(ValueError):
        ApifyConfig(actor_id="../../etc/passwd")
    with pytest.raises(ValueError):
        ApifyConfig(field_map={"x": "not_a_field"})
    with pytest.raises(ValueError):
        MetaConfig(api_version="../v1")
    with pytest.raises(ValueError):
        MetaConfig(fb_page_ids=["12 3; DROP"])


def meta_handler(calls):
    def h(req: httpx.Request):
        p, q = req.url.path, dict(req.url.params)
        calls.append((p, str(req.url), req.headers.get("authorization")))
        if p == "/v25.0/me":
            return httpx.Response(200, json={"id": "1", "name": "Career Gyan Admin"})
        if p == "/v25.0/999":
            return httpx.Response(200, json={"id": "999", "name": "Career Gyan"} if "name" in q["fields"] else {})
        if p == "/v25.0/bad":
            return httpx.Response(400, json={"error": {"message": "Unsupported get request", "code": 100}})
        if p == "/v25.0/999/videos":
            return httpx.Response(200, json={"data": [
                {"id": "1000123456789", "permalink_url": "/careergyan/videos/1000123456789/", "description": "Germany blocked account",
                 "created_time": _recent(1), "length": 40, "reactions": {"summary": {"total_count": 120}}, "comments": {"summary": {"total_count": 9}}},
                {"id": "1000123456780", "permalink_url": "/careergyan/videos/1000123456780/", "description": "old", "created_time": _recent(40), "length": 30}],
                "paging": {"cursors": {"after": "AFTER"}, "next": "https://graph.facebook.com/leaky?access_token=SHOULDNOTBEUSED"}})
        if p == "/v25.0/999/video_reels":
            return httpx.Response(400, json={"error": {"message": "edge not available", "code": 100}})
        if p == "/v25.0/1000123456789/video_insights":
            return httpx.Response(200, json={"data": [{"name": "total_video_views", "values": [{"value": 55000}]}]})
        if p == "/v25.0/17841/media":
            return httpx.Response(200, json={"data": [
                {"id": "m1", "permalink": "https://www.instagram.com/reel/XYZ/", "caption": "Visa tips", "timestamp": _recent(2),
                 "like_count": 800, "comments_count": 12, "media_product_type": "REELS", "media_type": "VIDEO", "username": "careergyan_official"},
                {"id": "m2", "permalink": "https://www.instagram.com/p/IMG/", "timestamp": _recent(2), "media_type": "IMAGE", "media_product_type": "FEED"}]})
        if p == "/v25.0/17841":
            return httpx.Response(200, json={"username": "careergyan_official", "followers_count": 52000})
        if p == "/v25.0/m1/insights":
            return httpx.Response(200, json={"data": [{"name": "views", "values": [{"value": 310000}]}]})
        return httpx.Response(404, json={"error": {"message": "nope", "code": 803}})
    return h


def test_meta_fetch_facebook_and_instagram():
    calls = []
    cfg = MetaConfig(fb_page_ids=["999"], ig_user_ids=["17841"])
    c = MetaGraphAPIConnector("EAAGTOKEN", cfg, httpx.Client(transport=httpx.MockTransport(meta_handler(calls))))
    items = c.fetch_all(NOW - timedelta(days=7))
    fb = [i for i in items if i.platform == "facebook"]
    ig = [i for i in items if i.platform == "instagram"]
    assert len(fb) == 1 and fb[0].data["views"] == 55000 and fb[0].data["reactions_total"] == 120 and fb[0].data["comments"] == 9
    assert fb[0].data["content_url"] == "https://www.facebook.com/careergyan/videos/1000123456789/" and fb[0].data["creator"] == "Career Gyan"
    assert len(ig) == 1 and ig[0].data["views"] == 310000 and ig[0].data["follower_count"] == 52000 and ig[0].data["content_type"] == "reel"
    assert any("video_reels" in w for w in c.warnings)                      # one edge failing does not fail the run
    assert all(a == "Bearer EAAGTOKEN" and "EAAGTOKEN" not in u and "SHOULDNOTBEUSED" not in u for _, u, a in calls)
    assert any("after=AFTER" in u for _, u, _ in calls) is False             # stopped at `since`; never needed page 2


def test_meta_test_reports_bad_targets():
    c = MetaGraphAPIConnector("T", MetaConfig(fb_page_ids=["999", "bad"]), httpx.Client(transport=httpx.MockTransport(meta_handler([]))))
    d = c.test()
    assert d["token_owner"] == "Career Gyan Admin" and d["failed_targets"] == 1
    assert [t["ok"] for t in d["targets"]] == [True, False]


@pytest.fixture()
def mock_net():
    calls: list = []

    ap_h, me_h = apify_handler(calls), meta_handler(calls)   # built once: the Apify handler keeps run state

    def handler(req):
        return (ap_h if req.url.host == "api.apify.com" else me_h)(req)
    chttp.set_factory(lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    yield calls
    chttp.set_factory(lambda: httpx.Client(timeout=30))


def test_connector_api_end_to_end(client, auth, mock_net):
    from app.db import db_session
    with db_session() as db:   # clean slate (the DB can be shared across runs)
        db.run("DELETE FROM connector_configs")
        db.run("UPDATE ingest_batches SET status='failed' WHERE source IN ('apify','meta_api') AND status IN ('queued','running')")
    r = client.get("/api/connectors", headers=auth)
    assert r.status_code == 200 and {c["kind"] for c in r.json()} == {"apify", "meta_api"} and not r.json()[0]["configured"]
    # run/test are refused until a token is saved
    assert client.post("/api/connectors/apify/test", headers=auth).status_code == 400
    # validation errors are readable
    bad = client.put("/api/connectors/apify", headers=auth, json={"config": {"actor_id": "a b c"}})
    assert bad.status_code == 422 and "Actor ID" in bad.json()["detail"]["message"]
    # save
    r = client.put("/api/connectors/apify", headers=auth, json={"secret": TOKEN, "enabled": True,
        "config": {"targets": ["studyabroadhub"], "results_limit": 25, "dataset_type": "viral_discovery"}})
    assert r.status_code == 200
    body = r.json()
    assert body["configured"] and body["has_secret"] and body["secret_hint"] == "••••1234" and TOKEN not in json.dumps(body)
    assert body["config"]["input"] == {"username": "{{targets}}", "resultsLimit": "{{limit}}"}
    with db_session() as db:
        enc = db.val("SELECT secret_enc FROM connector_configs WHERE kind='apify'")
    assert enc and TOKEN not in enc
    # saving again without a secret keeps the token
    client.put("/api/connectors/apify", headers=auth, json={"enabled": True, "config": {"targets": ["studyabroadhub"]}})
    assert client.get("/api/connectors", headers=auth).json()[0]["has_secret"]
    # test
    t = client.post("/api/connectors/apify/test", headers=auth).json()
    assert t["last_test"]["ok"] and "careergyan" in t["last_test"]["message"]
    # run -> background task ingests through the normal pipeline
    from app.connectors import apify as ap
    orig = ap.time.sleep
    ap.time.sleep = lambda s: None
    try:
        r = client.post("/api/connectors/apify/run", headers=auth, json={})
    finally:
        ap.time.sleep = orig
    assert r.status_code == 202
    b = client.get(f"/api/ingest/batches/{r.json()['batch_id']}", headers=auth).json()
    assert b["source"] == "apify" and b["status"] == "done" and b["rows_loaded"] == 2, b
    assert client.get("/api/connectors", headers=auth).json()[0]["last_batch_id"] == b["id"]
    # error log: the provider's error item is recorded with its reason and raw data
    assert client.get("/api/ingest/error-log", headers=auth).json() == {"enabled": True}
    lg = client.get(f"/api/ingest/batches/{b['id']}/error-log", headers=auth).json()
    assert lg["enabled"] and lg["total"] == 1 and lg["items"][0]["source"] == "dataset"
    assert "not_found" in lg["items"][0]["reason"] and lg["items"][0]["raw_row"]["url"] == "x" and lg["items"][0]["logged_at"]
    got = client.get(f"/api/ingest/batches/{b['id']}/items", headers=auth).json()
    assert got["total"] == 2 and {i["creator"] for i in got["items"]} == {"studyabroadhub"}
    assert got["items"][0]["views"] == 900000 and got["items"][0]["url"].startswith("https://www.instagram.com/reel/")
    # switched off: the next run still counts and warns, but stores no per-item detail
    assert client.put("/api/ingest/error-log", headers=auth, json={"enabled": False}).json() == {"enabled": False}
    ap.time.sleep = lambda s: None
    try:
        r2 = client.post("/api/connectors/apify/run", headers=auth, json={})
    finally:
        ap.time.sleep = orig
    b2 = client.get(f"/api/ingest/batches/{r2.json()['batch_id']}", headers=auth).json()
    assert "1 dataset item" in (b2["message"] or "")
    off = client.get(f"/api/ingest/batches/{b2['id']}/error-log", headers=auth).json()
    assert off["enabled"] is False and off["total"] == 0 and off["items"] == []
    assert client.get(f"/api/ingest/batches/{b['id']}/error-log", headers=auth).json()["total"] == 1   # earlier entries stay readable
    assert client.put("/api/ingest/error-log", headers=auth, json={"enabled": True}).json() == {"enabled": True}
    assert client.get("/api/ingest/batches/999999/error-log", headers=auth).status_code == 404
    # meta
    r = client.put("/api/connectors/meta_api", headers=auth, json={"secret": "EAAGTOKEN9999", "config": {"fb_page_ids": ["999"], "ig_user_ids": ["17841"]}})
    assert r.status_code == 200 and r.json()["configured"]
    t = client.post("/api/connectors/meta_api/test", headers=auth).json()["last_test"]
    assert t["ok"] and t["detail"]["token_owner"] == "Career Gyan Admin"
    r = client.post("/api/connectors/meta_api/run", headers=auth, json={})
    b = client.get(f"/api/ingest/batches/{r.json()['batch_id']}", headers=auth).json()
    assert b["status"] == "done" and b["rows_loaded"] == 2 and set(b["stats"]["per_platform"]) == {"facebook", "instagram"}, b
    # disabled connectors do not run; unknown kinds 404; reset clears
    client.put("/api/connectors/meta_api", headers=auth, json={"enabled": False, "config": {"fb_page_ids": ["999"]}})
    assert client.post("/api/connectors/meta_api/run", headers=auth, json={}).status_code == 400
    assert client.post("/api/connectors/nope/run", headers=auth, json={}).status_code == 404
    assert not client.delete("/api/connectors/apify", headers=auth).json()["has_secret"]


def test_connector_api_needs_login(client):
    assert client.get("/api/connectors").status_code in (401, 403)
