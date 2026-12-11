import io

from openpyxl import load_workbook

from tests.test_pipeline import _upload


def _seed(client, auth):
    _upload(client, auth, "sample_viral.csv", "viral_discovery")
    _upload(client, auth, "sample_competitor.csv", "competitor_monitoring")
    client.post("/api/contents/enrich?force=true", headers=auth)


def test_processing_steps_and_rules(client, auth):
    _seed(client, auth)
    r = client.get("/api/processing/run?days=730&min_views=500000", headers=auth).json()
    steps = {s["key"]: s for s in r["steps"]}
    assert [s["key"] for s in r["steps"]] == ["collect", "window", "views", "dedupe", "categorise", "export"]
    assert steps["collect"]["out"] >= steps["window"]["out"] >= steps["views"]["out"] >= steps["dedupe"]["out"] > 0
    assert r["kpis"]["reels"] == steps["dedupe"]["out"]
    assert all(x["views"] > 500_000 for x in r["reels"])                 # strictly greater, like the reference
    assert [x["views"] for x in r["reels"]] == sorted((x["views"] for x in r["reels"]), reverse=True)
    assert sum(c["reels"] for c in r["by_country"]) == r["kpis"]["reels"]
    # narrower window / higher threshold only ever shrinks the set
    n7 = client.get("/api/processing/run?days=1&min_views=500000", headers=auth).json()["kpis"]["reels"]
    nhi = client.get("/api/processing/run?days=730&min_views=5000000", headers=auth).json()["kpis"]["reels"]
    assert n7 <= r["kpis"]["reels"] and nhi <= r["kpis"]["reels"]
    assert client.get("/api/processing/run?days=0", headers=auth).status_code == 422
    assert client.get("/api/processing/run?platform=tiktok", headers=auth).status_code == 422
    assert client.get("/api/processing/run").status_code in (401, 403)


def test_excel_export_is_values_only_without_a_dashboard_sheet(client, auth):
    _seed(client, auth)
    res = client.get("/api/processing/export.xlsx?days=730&min_views=500000", headers=auth)
    assert res.status_code == 200 and "attachment" in res.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(res.content))
    assert wb.sheetnames == ["Viral Reels", "Competitor Analysis", "Country Analysis", "Content Ideas"]
    n = client.get("/api/processing/run?days=730&min_views=500000", headers=auth).json()["kpis"]["reels"]
    vr = wb["Viral Reels"]
    assert vr.max_row == n + 1
    heads = [c.value for c in vr[1]]
    assert {"Reel URL", "Caption", "Country", "Topic", "Audience", "Hook text", "Collected", "Engagement rate"} <= set(heads)
    for ws in wb:                                            # no formulas anywhere: any reader sees real numbers
        assert not any(isinstance(c.value, str) and c.value.startswith("=") for row in ws.iter_rows() for c in row)
    assert all(isinstance(vr.cell(r, heads.index("Views") + 1).value, int) for r in range(2, vr.max_row + 1))


def test_csv_export_matches_the_workbook(client, auth):
    import csv as _csv
    _seed(client, auth)
    r = client.get("/api/processing/export.csv?days=730&min_views=500000", headers=auth)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"] and not r.text.startswith("\ufeff")
    rows = list(_csv.DictReader(io.StringIO(r.text)))
    n = client.get("/api/processing/run?days=730&min_views=500000", headers=auth).json()["kpis"]["reels"]
    assert len(rows) == n and rows[0]["Caption"] and rows[0]["Country"] and rows[0]["Reel URL"].startswith("http")
    assert int(rows[0]["Views"]) > 500_000


def test_excel_export_with_no_matching_rows(client, auth):
    res = client.get("/api/processing/export.xlsx?days=1&min_views=900000000000", headers=auth)
    assert res.status_code == 200
    wb = load_workbook(io.BytesIO(res.content))
    assert wb["Viral Reels"]["C2"].value is None


def test_categorise_step_classifies_reels_the_keyword_gate_skipped(client, auth):
    from app.db import db_session
    _seed(client, auth)
    with db_session() as db:   # simulate reels that never got enriched
        db.run("DELETE e FROM content_enrichment e JOIN contents c ON c.id=e.content_id WHERE c.views > 500000 AND c.dataset_type='viral_discovery'")
        db.run("UPDATE contents SET country_topic=NULL, content_category=NULL WHERE views > 500000")
    peek = client.get("/api/processing/run?days=730&min_views=500000", headers=auth).json()["steps"][4]
    assert peek["classified_now"] == 0 and peek["pending"] > 0         # opening the page / exporting never classifies
    assert client.get("/api/processing/export.csv?days=730&min_views=500000", headers=auth).status_code == 200
    assert client.get("/api/processing/run?days=730&min_views=500000", headers=auth).json()["steps"][4]["classified_now"] == 0
    r = client.get("/api/processing/run?days=730&min_views=500000&classify=true", headers=auth).json()
    cat = r["steps"][4]
    assert cat["classified_now"] > 0 and cat["pending"] == 0           # only "Run processing" classifies, once, then persisted
    assert all(x["audience"] for x in r["reels"])
    again = client.get("/api/processing/run?days=730&min_views=500000&classify=true", headers=auth).json()["steps"][4]
    assert again["classified_now"] == 0                                  # idempotent: nothing left to classify
    names = [c["name"] for c in r["by_country"]]
    assert sum(c["reels"] for c in r["by_country"]) == r["kpis"]["reels"] and len(names) == len(set(names))


def test_weekly_report_docx(client, auth):
    from docx import Document
    _seed(client, auth)
    res = client.get("/api/processing/report.docx?days=730&min_views=500000", headers=auth)
    assert res.status_code == 200 and "attachment" in res.headers["content-disposition"]
    doc = Document(io.BytesIO(res.content))
    text = "\n".join(p.text for p in doc.paragraphs)
    for h in ("Top 20 Viral Reels", "Top Countries & Topics", "Trending Hooks & Formats", "Competitor Insights", "10 Original Reel Ideas", "7-Day Publishing Calendar"):
        assert h in text
    assert sum(1 for t in doc.tables for c in [t.rows[0].cells[0]] if c.text.startswith("Idea ")) == 10
    assert client.get("/api/processing/report.docx?days=1&min_views=900000000000", headers=auth).status_code == 400


def test_empty_kpis_explain_why(client, auth):
    _seed(client, auth)
    ok = client.get("/api/contents/kpis?dataset_type=competitor_monitoring&platform=instagram&days=30", headers=auth).json()
    assert ok["overall"]["items"] > 0 and "diagnosis" not in ok
    # window far in the past: items exist, none inside the window
    old = client.get("/api/contents/kpis?dataset_type=competitor_monitoring&platform=instagram&date_from=2020-01-01&date_to=2020-01-31", headers=auth).json()
    g = old["diagnosis"]
    assert old["overall"]["items"] == 0 and g["in_dataset"] > 0 and g["in_window"] == 0 and g["newest_published"] and g["in_other_dataset"] > 0
    # the other dataset's items are reported so a wrong "Loads into" is visible
    assert g["other_dataset"] == "viral_discovery"
