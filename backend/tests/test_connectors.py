import httpx

from app.connectors import apify, meta
from app.connectors.youtube import QuotaExceeded, YouTubeDataAPIConnector, map_video
from app.config import settings


def test_youtube_mapping():
    d = map_video({"id": "abcdefghijk", "snippet": {"title": "T", "description": "D", "channelTitle": "Chan", "publishedAt": "2026-12-01T10:00:00Z"},
                   "statistics": {"viewCount": "900", "likeCount": "40", "commentCount": "3"}, "contentDetails": {"duration": "PT45S"}})
    assert d["views"] == "900" and d["likes"] == "40" and d["creator"] == "Chan" and d["duration_sec"] == 45
    assert "/shorts/abcdefghijk" in d["content_url"] and d["caption"] == "T\nD"
    hidden = map_video({"id": "x1x1x1x1x1x", "snippet": {}, "statistics": {"viewCount": "5"}, "contentDetails": {"duration": "PT10M"}})
    assert hidden["likes"] is None and "watch?v=" in hidden["content_url"]


def test_youtube_fetch_with_mock_and_quota():
    calls = []

    def handler(req: httpx.Request):
        calls.append(req.url.path)
        p = req.url.path
        if p.endswith("/channels"):
            return httpx.Response(200, json={"items": [{"snippet": {}, "statistics": {"subscriberCount": "1000"},
                                                        "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
        if p.endswith("/playlistItems"):
            return httpx.Response(200, json={"items": [{"contentDetails": {"videoId": "v1v1v1v1v1v", "videoPublishedAt": "2026-12-01T00:00:00Z"}}]})
        return httpx.Response(200, json={"items": [{"id": "v1v1v1v1v1v", "snippet": {"title": "t", "channelTitle": "c", "publishedAt": "2026-12-01T00:00:00Z"},
                                                    "statistics": {"viewCount": "10", "likeCount": "1", "commentCount": "0"}, "contentDetails": {"duration": "PT30S"}}]})
    from datetime import datetime
    c = YouTubeDataAPIConnector("k", httpx.Client(transport=httpx.MockTransport(handler)))
    out = c.fetch_account_content("youtube", "somechannel", datetime(2026, 11, 1))
    assert len(out) == 1 and out[0].data["follower_count"] == "1000" and c.quota_used == 3
    settings.youtube_daily_quota, old = 3, settings.youtube_daily_quota
    try:
        try:
            c._get("search", q="x")
            raise AssertionError("should have hit the quota guard")
        except QuotaExceeded:
            pass
    finally:
        settings.youtube_daily_quota = old


def test_apify_and_meta_mappings():
    ig = apify.map_item("instagram", {"url": "u", "ownerUsername": "o", "timestamp": "t", "videoPlayCount": 5, "likesCount": 2, "commentsCount": 1,
                                      "caption": "c", "hashtags": ["a", "b"], "videoDuration": 12.5})
    assert ig["views"] == 5 and ig["hashtags"] == "a,b" and ig["creator"] == "o"
    fb = meta.map_item("facebook", {"permalink_url": "u", "reactions": {"summary": {"total_count": 9}}, "total_video_views": 100})
    assert fb["reactions_total"] == 9 and fb["views"] == 100
