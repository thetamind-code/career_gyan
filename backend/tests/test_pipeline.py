
from tests.conftest import SAMPLES


def _upload(client, auth, name, dataset):
    with open(SAMPLES / name, "rb") as f:
        r = client.post("/api/ingest/file", headers=auth, files={"file": (name, f, "text/csv")}, data={"dataset_type": dataset})
    assert r.status_code == 200, r.text
    b = client.get(f"/api/ingest/batches/{r.json()['batch_id']}", headers=auth).json()
    assert b["status"] == "done", b
    return b


def test_health_and_auth(client, auth):
    assert client.get("/api/health").json() == {"ok": True}
    assert client.get("/api/contents/top").status_code == 401
    assert client.post("/api/auth/login", json={"email": "t@example.com", "password": "nope"}).status_code == 401


def test_missing_columns_rejects_whole_batch(client, auth, tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("url,views\nhttps://instagram.com/reel/A1/,5\n")
    with open(p, "rb") as f:
        r = client.post("/api/ingest/file", headers=auth, files={"file": ("bad.csv", f, "text/csv")}, data={"dataset_type": "viral_discovery"})
    assert r.status_code == 422
    d = r.json()["detail"]
    assert "likes" in d["missing"] and "creator" in d["message"]


def test_ingest_idempotent_and_first_seen(client, auth):
    from app.db import db_session
    b1 = _upload(client, auth, "sample_viral.csv", "viral_discovery")
    assert b1["rows_loaded"] > 200 and b1["rows_rejected"] >= 4 and b1["rows_duplicate"] >= 10
    assert set(b1["stats"]["per_platform"]) == {"instagram", "facebook", "youtube"}
    rej = client.get(f"/api/ingest/batches/{b1['id']}/rejects", headers=auth).json()
    assert len(rej) == b1["rows_rejected"] and all(r["reason"] for r in rej)
    lg = client.get(f"/api/ingest/batches/{b1['id']}/error-log", headers=auth).json()   # the same rejects, as the error log
    assert lg["total"] == b1["rows_rejected"] and {i["source"] for i in lg["items"]} == {"row"} and all(i["reason"] and i["raw_row"] for i in lg["items"])
    client.put("/api/ingest/error-log", headers=auth, json={"enabled": False})
    try:   # log off: rejects are still counted on the batch, but no detail is stored
        off = _upload(client, auth, "sample_viral.csv", "viral_discovery")
        assert off["rows_rejected"] >= 4 and client.get(f"/api/ingest/batches/{off['id']}/error-log", headers=auth).json()["total"] == 0
    finally:
        client.put("/api/ingest/error-log", headers=auth, json={"enabled": True})
    with db_session() as db:
        n1, sn1 = db.val("SELECT COUNT(*) FROM contents"), db.val("SELECT COUNT(*) FROM content_metrics_snapshots")
        first = {r["id"]: r["first_seen_date"] for r in db.all("SELECT id, first_seen_date FROM contents ORDER BY id LIMIT 20")}
    _upload(client, auth, "sample_viral.csv", "viral_discovery")   # re-upload
    with db_session() as db:
        assert db.val("SELECT COUNT(*) FROM contents") == n1
        assert db.val("SELECT COUNT(*) FROM content_metrics_snapshots") == sn1
        again = {r["id"]: r["first_seen_date"] for r in db.all("SELECT id, first_seen_date FROM contents ORDER BY id LIMIT 20")}
        assert again == first


def test_competitor_alias_file(client, auth):
    b = _upload(client, auth, "sample_competitor.csv", "competitor_monitoring")
    assert b["rows_loaded"] > 150 and b["rows_rejected"] == 0


def test_top_per_platform_percentile_and_fallback(client, auth):
    t = client.get("/api/contents/top?n=20", headers=auth).json()
    assert set(t["per_platform"]) == {"instagram", "facebook", "youtube"}
    assert t["tier"] == "strict" and "not comparable" in t["combined_note"]
    pcts = [c["likes_pct"] for c in t["combined"] if c["likes_pct"] is not None]
    assert pcts == sorted(pcts, reverse=True) and all(0 <= p <= 100 for p in pcts)
    small = [p for p, v in t["per_platform"].items() if v["qualifying"] < 20]
    assert small, "sample data should trigger the fallback notice for at least one platform"
    assert t["per_platform"][small[0]]["notice"] and t["per_platform"][small[0]]["relaxed_available"]
    rel = client.get("/api/contents/top?tier=relaxed", headers=auth).json()
    assert rel["tier"] == "relaxed"


def test_enrichment_and_exercises(client, auth):
    client.post("/api/contents/enrich?force=true", headers=auth)
    st = client.get("/api/contents/enrich/status", headers=auth).json()
    assert not st["running"] and st["error"] is None and st["model"].startswith("heuristic")
    f = client.get("/api/contents/facets", headers=auth).json()
    assert f["countries"] and f["categories"]
    a = client.post("/api/exercises/A/run?include_long_form=false", headers=auth).json()
    assert a["run_id"] and a["result"]["items"] > 0 and a["result"]["top20"]
    assert a["result"]["categories"]["combined"] and a["result"]["hooks"]["combined"] and a["llm"]["summary"]
    assert client.get("/api/exercises/A/latest", headers=auth).json()["run_id"] == a["run_id"]
    c = client.post("/api/exercises/C/run", headers=auth).json()
    assert c["result"]["summary"]["student"]["combined"]["items"] > 0
    d = client.post("/api/exercises/D/run", headers=auth).json()
    assert d["result"]["by_country"] and "percentile" in d["result"]["caveat"]
    b = client.post("/api/exercises/B/run", headers=auth).json()
    assert any(b["result"]["leaderboard"].values()) and b["result"]["history_ok"] is False
    assert "Not enough history" in b["result"]["history_note"]
    g = client.get("/api/analysis/gaps", headers=auth).json()
    assert g["matrix"] and g["top_gaps"]
    assert client.get("/api/analysis/platforms", headers=auth).status_code == 200


def test_percentiles_never_use_raw_cross_platform():
    import pandas as pd
    from app.analysis import pct_rank
    s = pd.Series([1, 2, 3, 4, 5], dtype=float)
    assert list(pct_rank(s)) == [0, 25, 50, 75, 100]


def test_concepts(client, auth):
    r = client.post("/api/concepts/generate", headers=auth).json()
    cs = r["concepts"]
    assert len(cs) == 10 and sum(1 for c in cs if c["platform"] == "cross-platform") >= 2
    assert {c["platform"] for c in cs} >= {"instagram", "youtube", "facebook"}
    assert all(c["hook"] and c["cta"] and c["target_country"] and c["audience"] in ("student", "parent") for c in cs)
    assert len(client.get("/api/concepts", headers=auth).json()) == 10
    e = client.put(f"/api/concepts/{cs[0]['id']}", headers=auth, json={"title": "Edited"}).json()
    assert e["title"] == "Edited"


def test_config_endpoints(client, auth):
    ps = client.get("/api/config/platform-settings", headers=auth).json()
    assert {p["platform"] for p in ps} == {"instagram", "facebook", "youtube"} and all(p["min_views"] == 500000 for p in ps)
    ps[0]["min_views"] = 100000
    assert client.put("/api/config/platform-settings", headers=auth, json=ps).json()[0]["min_views"] == 100000
    ps[0]["min_views"] = 500000
    client.put("/api/config/platform-settings", headers=auth, json=ps)
    assert "views" in client.get("/api/config/column-mapping", headers=auth).json()["aliases"]
    assert client.get("/api/config/llm", headers=auth).json()["live"] is False


def test_sql_injection_is_inert(client, auth):
    """Filter values travel as parameters; sort/order only come from whitelists."""
    before = client.get("/api/contents/facets", headers=auth).json()["total_items"]
    evil = ["x'; DROP TABLE contents; --", "' OR '1'='1", "a%' UNION SELECT password_hash FROM admin_users -- "]
    for v in evil:
        for param in ("creator", "country", "category", "language"):
            r = client.get("/api/contents/top", params={param: v}, headers=auth)
            assert r.status_code == 200 and all(x["qualifying"] == 0 for x in r.json()["per_platform"].values())
    r = client.post("/api/auth/login", json={"email": "a@b.co", "password": "' OR 1=1 --"})
    assert r.status_code == 401
    assert client.get("/api/contents/facets", headers=auth).json()["total_items"] == before


def test_migrations_are_idempotent():
    from app.migrate import apply
    assert apply() == []


def test_very_long_urls_and_text_do_not_fail_the_batch(client, auth, tmp_path):
    """Regression: 1406 'Data too long for column thumbnail_url' on Instagram CDN links."""
    long_thumb = "https://scontent.cdninstagram.com/v/t51.2885-15/" + "a1b2c3" * 300 + "?_nc_ht=x&oh=" + "z" * 200
    csv = ("content_url,creator,caption,published_date,views,likes,comments,thumbnail_url,title,data_collected_at\n"
           f"https://www.instagram.com/reel/LONGURL001/,longtester,hello,2026-12-01,900000,100,5,{long_thumb},{'T' * 900},2026-12-02\n")
    p = tmp_path / "long.csv"
    p.write_text(csv)
    with open(p, "rb") as f:
        r = client.post("/api/ingest/file", headers=auth, files={"file": ("long.csv", f, "text/csv")}, data={"dataset_type": "viral_discovery"})
    assert r.status_code == 200, r.text
    b = client.get(f"/api/ingest/batches/{r.json()['batch_id']}", headers=auth).json()
    assert b["status"] == "done" and b["rows_loaded"] == 1, b
    from app.db import db_session
    with db_session() as db:
        row = db.one("SELECT thumbnail_url, title FROM contents WHERE external_id LIKE %s", ("LONGURL001%",))
    assert row["thumbnail_url"] == long_thumb and len(row["title"]) == 500


def test_profile_and_password(client, auth):
    me = client.get("/api/auth/me", headers=auth).json()
    assert "first_name" in me and "last_name" in me
    r = client.put("/api/auth/profile", json={"first_name": " Asha ", "last_name": "Rao", "email": "Asha.Rao@Example.com"}, headers=auth)
    assert r.status_code == 200 and r.json()["name"] == "Asha Rao" and r.json()["email"] == "asha.rao@example.com"
    assert client.get("/api/auth/me", headers=auth).json()["first_name"] == "Asha"        # same session still works after an email change
    assert client.put("/api/auth/profile", json={"first_name": "", "last_name": "x", "email": "a@b.co"}, headers=auth).status_code == 400
    assert client.put("/api/auth/profile", json={"first_name": "A", "last_name": "", "email": "not-an-email"}, headers=auth).status_code == 422
    assert client.put("/api/auth/profile", json={"first_name": "A"}, headers=auth).status_code == 422
    assert client.put("/api/auth/profile", json={"first_name": "A", "email": "a@b.co"}).status_code in (401, 403)
    # password: wrong current, too short, same as current, then a real change that logs in
    bad = client.post("/api/auth/password", json={"current": "nope", "new": "BrandNewPassw0rd!"}, headers=auth)
    assert bad.status_code == 400
    assert client.post("/api/auth/password", json={"current": "TestPassw0rd!", "new": "short"}, headers=auth).status_code == 400
    assert client.post("/api/auth/password", json={"current": "TestPassw0rd!", "new": "TestPassw0rd!"}, headers=auth).status_code == 400
    assert client.post("/api/auth/password", json={"current": "TestPassw0rd!", "new": "BrandNewPassw0rd!"}, headers=auth).status_code == 200
    assert client.post("/api/auth/login", json={"email": "asha.rao@example.com", "password": "BrandNewPassw0rd!"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "asha.rao@example.com", "password": "TestPassw0rd!"}).status_code == 401
