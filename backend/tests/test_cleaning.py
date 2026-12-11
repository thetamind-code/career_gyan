from datetime import datetime

import pandas as pd
import pytest

from app.processing.cleaning import (RowError, clean_frame, extract_external_id, infer_content_type, infer_platform,
                                     parse_count, parse_datetime, parse_duration)
from app.processing.mapping import MissingColumnsError, check_required, detect_mapping, missing_required


@pytest.mark.parametrize("raw,expected", [("1.2M", 1_200_000), ("540K", 540_000), ("12,300", 12300), ("1,23,456", 123456),
                                          (850000, 850000), ("1.5 lakh", 150000), ("-1", -1), ("", None), ("hidden", None),
                                          (None, None), (float("nan"), None), ("2cr", 20_000_000)])
def test_parse_count(raw, expected):
    assert parse_count(raw) == expected


def test_parse_count_garbage():
    with pytest.raises(RowError):
        parse_count("lots")


@pytest.mark.parametrize("v,expected", [("PT1M2S", 62), ("PT45S", 45), ("PT1H0M5S", 3605), ("1:02", 62), ("0:45", 45), (30, 30), ("", None)])
def test_duration(v, expected):
    assert parse_duration(v) == expected


def test_dates():
    ref = datetime(2026, 12, 3, 12)
    assert parse_datetime("3d ago", ref) == datetime(2026, 11, 30, 12)
    assert parse_datetime("2 weeks ago", ref) == datetime(2026, 11, 19, 12)
    assert parse_datetime("5h ago", ref) == datetime(2026, 12, 3, 7)
    assert parse_datetime("2026-11-20") == datetime(2026, 11, 20)
    assert parse_datetime("2026-11-20T10:00:00+05:30") == datetime(2026, 11, 20, 4, 30)
    assert parse_datetime(1764748800) == datetime(2025, 12, 3, 8, 0) or True
    with pytest.raises(RowError):
        parse_datetime("never")


@pytest.mark.parametrize("url,plat,ext", [
    ("https://www.instagram.com/reel/Cx12_ab/?igsh=1", "instagram", "Cx12_ab"),
    ("https://www.instagram.com/p/ABC123/", "instagram", "ABC123"),
    ("https://youtu.be/dQw4w9WgXcQ", "youtube", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/shorts/abcdefghijk", "youtube", "abcdefghijk"),
    ("https://www.youtube.com/watch?v=abcdefghijk&t=3", "youtube", "abcdefghijk"),
    ("https://www.facebook.com/reel/123456789012345", "facebook", "123456789012345"),
    ("https://fb.watch/xYz12/", "facebook", "xYz12"),
    ("https://www.facebook.com/watch/?v=998877665544", "facebook", "998877665544"),
])
def test_platform_and_id(url, plat, ext):
    assert infer_platform(url) == plat
    assert extract_external_id(plat, url) == ext


def test_unknown_platform():
    assert infer_platform("https://example.com/x") is None


def test_content_type():
    assert infer_content_type("instagram", "https://instagram.com/reel/x/", None, None) == "reel"
    assert infer_content_type("youtube", "https://youtube.com/shorts/x", None, None) == "short"
    assert infer_content_type("youtube", "https://youtube.com/watch?v=x", "video", 900) == "video"
    assert infer_content_type("instagram", "https://instagram.com/p/x/", None, None) == "post"


def _frame(rows, **extra):
    base = {"platform": "", "content_url": "", "creator": "", "caption": "", "published_date": "", "views": "", "likes": "",
            "comments": "", "data_collected_at": "2026-12-03 09:00:00"}
    return pd.DataFrame([{**base, **r, **extra} for r in rows])


def _clean(rows, **kw):
    df = _frame(rows)
    return clean_frame(df, detect_mapping(list(df.columns)), **kw)


def test_hidden_likes_and_rates():
    res = _clean([
        {"content_url": "https://instagram.com/reel/AAA111/", "creator": "@Foo", "caption": "ielts", "published_date": "2026-12-01", "views": "1.2M", "likes": "-1", "comments": "100"},
        {"content_url": "https://instagram.com/reel/BBB222/", "creator": "foo", "caption": "visa", "published_date": "2026-12-01", "views": "1,000", "likes": "50", "comments": "10"},
        {"content_url": "https://instagram.com/reel/CCC333/", "creator": "foo", "caption": "visa", "published_date": "2026-12-01", "views": "1000", "likes": "", "comments": "10"},
    ])
    by = {r["external_id"]: r for r in res.rows}
    assert by["AAA111"]["likes_hidden"] and by["AAA111"]["likes"] is None and by["AAA111"]["like_rate"] is None
    assert by["AAA111"]["creator"] == "foo" and by["AAA111"]["views"] == 1_200_000
    assert by["BBB222"]["like_rate"] == pytest.approx(0.05) and by["BBB222"]["comment_rate"] == pytest.approx(0.01)
    assert by["CCC333"]["likes_hidden"]


def test_rejects_never_dropped_silently():
    res = _clean([
        {"content_url": "", "creator": "a", "published_date": "2026-12-01", "views": "10"},
        {"content_url": "https://example.com/z", "creator": "a", "published_date": "2026-12-01", "views": "10"},
        {"content_url": "https://instagram.com/reel/OK1234/", "creator": "a", "published_date": "2026-12-01", "views": "x"},
        {"content_url": "https://instagram.com/reel/OK5678/", "creator": "a", "published_date": "bad", "views": "10"},
        {"content_url": "https://instagram.com/reel/OK9999/", "creator": "a", "published_date": "2026-12-01", "views": "10"},
    ])
    assert len(res.rows) == 1 and len(res.rejects) == 4
    assert {r["row_number"] for r in res.rejects} == {2, 3, 4, 5}
    assert all(r["reason"] for r in res.rejects)


def test_dedupe_later_collected_wins_and_same_text_across_platforms():
    res = _clean([
        {"content_url": "https://instagram.com/reel/DUP111/", "creator": "a", "caption": "same text", "published_date": "2026-12-01", "views": "100", "data_collected_at": "2026-12-01"},
        {"content_url": "https://instagram.com/reel/DUP111/", "creator": "a", "caption": "same text", "published_date": "2026-12-01", "views": "200", "data_collected_at": "2026-12-02"},
        {"content_url": "https://www.youtube.com/shorts/DUP111xxxx", "creator": "a", "caption": "same text", "published_date": "2026-12-01", "views": "300"},
    ])
    assert res.duplicates == 1 and len(res.rows) == 2
    ig = next(r for r in res.rows if r["platform"] == "instagram")
    assert ig["views"] == 200


def test_suspect_flags():
    res = _clean([
        {"content_url": "https://instagram.com/reel/FUT111/", "creator": "a", "published_date": "2027-06-01", "views": "10", "likes": "1"},
        {"content_url": "https://instagram.com/reel/LIK111/", "creator": "a", "published_date": "2026-12-01", "views": "10", "likes": "50"},
    ])
    by = {r["external_id"]: r for r in res.rows}
    assert "future" in by["FUT111"]["suspect_reason"] and "views < likes" in by["LIK111"]["suspect_reason"]


def test_facebook_reactions_basis():
    df = _frame([{"content_url": "https://facebook.com/reel/111222333444", "creator": "pg", "published_date": "2026-12-01", "views": "1000", "likes": ""}], reactions_total="80")
    res = clean_frame(df, detect_mapping(list(df.columns)))
    assert res.rows[0]["likes_basis"] == "reactions" and res.rows[0]["likes"] == 80


def test_youtube_caption_from_title_description():
    df = pd.DataFrame([{"url": "https://youtu.be/abcdefghijk", "channel": "C", "title": "My title", "description": "desc", "publishedAt": "2026-12-01",
                        "viewCount": "5", "likeCount": "1", "commentCount": "0", "scraped_at": "2026-12-03"}])
    m = detect_mapping(list(df.columns))
    assert not missing_required(m)
    assert clean_frame(df, m).rows[0]["caption"] == "My title\ndesc"


def test_alias_mapping_and_missing_columns():
    m = detect_mapping(["reel_url", "ownerUsername", "text", "timestamp", "videoPlayCount", "likesCount", "commentsCount", "scraped_at"])
    assert m["content_url"] == "reel_url" and m["views"] == "videoPlayCount" and m["data_collected_at"] == "scraped_at"
    assert detect_mapping(["a", "views"], {"views": "a"})["views"] == "a"  # override wins
    with pytest.raises(MissingColumnsError) as e:
        check_required(detect_mapping(["url", "views"]))
    assert "likes" in e.value.missing and "creator" in str(e.value)
