"""Generate realistic dummy CSVs for testing the whole pipeline (deterministic).

  sample_data/sample_viral.csv       canonical column names, ~230 rows, all three platforms
  sample_data/sample_competitor.csv  alias column names (ownerUsername, videoPlayCount ...), ~110 rows, 8 weeks

Includes: hidden likes (blank / -1), '1.2M' style counts, relative dates, duplicates, bad rows, YouTube long-form,
Facebook rows with reactions only, and a few off-topic captions. Usage: python -m scripts.make_sample
"""
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

R = random.Random(42)
COLLECTED = datetime(2026, 12, 3, 9, 0, 0)
OUT = Path(__file__).resolve().parent.parent / "sample_data"

COUNTRIES = ["Germany", "Canada", "USA", "UK", "Australia", "Ireland", "France", "New Zealand"]
TOPICS = {
    "Scholarship": ["{c} scholarships for Indian students: 5 you can still apply for in 2026",
                    "Fully funded scholarship in {c}? Here is how I got mine. SOP tips inside",
                    "Don't miss these {c} scholarships. Deadline is close #studyabroad #scholarship"],
    "Part-time jobs": ["How much can an Indian student earn from part-time jobs in {c}? Real ₹ numbers",
                       "POV: you land in {c} and need a part time job in week one",
                       "3 part-time jobs in {c} that pay above minimum wage #indianstudents"],
    "Visa": ["{c} student visa rejected? Don't make these 4 mistakes in your SOP",
             "The truth about the {c} study permit interview nobody tells you",
             "New {c} visa rule announced: what it means for Indian students applying in the next intake"],
    "Cost & finance": ["Total cost of studying in {c} in ₹ lakh, no sugar-coating",
                       "Education loan for {c}: how much collateral do parents really need?",
                       "My first month expenses in {c} as an Indian student (₹ breakdown)"],
    "Exams": ["IELTS 7.5 in 30 days: my study abroad plan for {c}",
              "GRE or no GRE for MS in {c}? Myth vs reality",
              "PTE vs IELTS for {c} visa: which one should you pick?"],
    "University selection": ["Top 5 universities in {c} for MS in 2026 intake",
                             "Is a {c} university worth it? ROI for Indian students",
                             "How to shortlist universities in {c} in 10 minutes"],
    "PR & settlement": ["Can you get PR after studying in {c}? Post study work explained",
                        "Stay back options in {c} for Indian graduates"],
    "Student life": ["Day in the life of an Indian student in {c} (campus, hostel, food)",
                     "Is {c} safe for Indian students? Parents, watch this"],
}
OFF_TOPIC = ["Best butter chicken recipe in 15 minutes #food", "Gym day 5: shoulder workout that works",
             "India vs Australia highlights: that last over!", "Unboxing the new phone, camera test",
             "Monday motivation: wake up at 5am"]
HANDLES = {
    "instagram": ["careerwithriya", "sheenamgautam", "hiralsworld", "gursahibsingh_ca", "leverageedu", "indo_european",
                  "abroad.with.aman", "studyin.canada.in", "mba.in.europe", "careergyan_official"],
    "youtube": ["Rohit_In_Germany", "CanadaDreamsIndia", "AbroadAdvisor", "UKStudentDiaries", "careergyan", "StudyUSAwithNeha"],
    "facebook": ["Leverage Edu", "Indo European Education", "Study Abroad India", "Career Gyan", "Canada Student Guide"],
}
OWN = {"instagram": "careergyan_official", "youtube": "careergyan", "facebook": "career gyan"}
FOLLOWERS = {h: R.randint(8_000, 900_000) for hs in HANDLES.values() for h in hs}


def url(platform: str, i: int, kind: str) -> str:
    code = f"{R.randrange(16**10):010x}{i:03d}"
    if platform == "instagram":
        return f"https://www.instagram.com/{'reel' if kind != 'post' else 'p'}/{code}/"
    if platform == "youtube":
        return f"https://www.youtube.com/{'shorts/' if kind == 'short' else 'watch?v='}{code[:11]}"
    return f"https://www.facebook.com/{'reel/' if kind == 'reel' else 'watch/?v='}{R.randrange(10**14, 10**15)}"


def caption() -> str:
    if R.random() < 0.14:
        return R.choice(OFF_TOPIC)
    cat = R.choice(list(TOPICS))
    c = R.choice(COUNTRIES)
    return R.choice(TOPICS[cat]).format(c=c)


def fmt_count(n: int) -> str:
    r = R.random()
    if r < 0.1 and n >= 1_000_000:
        return f"{n/1e6:.1f}M"
    if r < 0.2 and n >= 10_000:
        return f"{n//1000}K"
    if r < 0.3 and n >= 100_000:
        s = f"{n:,}"  # western grouping
        return s
    return str(n)


def build_viral() -> list[dict]:
    rows: list[dict] = []
    plan = [("instagram", 90, 0.78), ("youtube", 80, 0.38), ("facebook", 50, 0.24)]
    i = 0
    for plat, n, hi_share in plan:
        for _ in range(n):
            i += 1
            kind = {"instagram": "reel", "youtube": "short", "facebook": "reel"}[plat]
            if plat == "youtube" and R.random() < 0.2:
                kind = "video"   # long-form: ingested but excluded by default
            if plat == "facebook" and R.random() < 0.15:
                kind = "video"
            views = int(R.lognormvariate(13.4 if R.random() < hi_share else 12.2, 0.55))
            views = max(views, 120_000) if R.random() < 0.9 else views
            if kind == "video":
                views = int(views * 1.4)
            lr = {"instagram": R.uniform(.02, .09), "youtube": R.uniform(.01, .045), "facebook": R.uniform(.004, .03)}[plat]
            likes = int(views * lr)
            published = COLLECTED - timedelta(days=R.uniform(0, 26 if R.random() < .2 else 7), hours=R.uniform(0, 8))
            h = R.choice(HANDLES[plat])
            cap = caption()
            row = {"platform": plat, "content_url": url(plat, i, kind), "creator": ("@" + h) if R.random() < .3 else h,
                   "caption": cap, "published_date": published.strftime("%Y-%m-%d %H:%M:%S"), "views": fmt_count(views),
                   "likes": likes if plat != "facebook" else "", "comments": int(views * R.uniform(.0003, .004)),
                   "data_collected_at": COLLECTED.strftime("%Y-%m-%d %H:%M:%S"), "content_type": kind,
                   "reactions_total": likes if plat == "facebook" else "",
                   "shares": int(views * R.uniform(.0005, .004)) if plat == "facebook" else "",
                   "duration_sec": R.randint(18, 58) if kind != "video" else R.randint(300, 1400),
                   "hashtags": "#studyabroad #indianstudents" if R.random() < .5 else "",
                   "thumbnail_url": "", "follower_count": FOLLOWERS[h]}
            if plat == "youtube":
                row["title"] = cap.split(".")[0][:70]
                row["description"] = "Subscribe for more study abroad tips."
            if R.random() < 0.06:
                row["likes"], row["reactions_total"] = (-1 if plat != "facebook" else ""), ""  # hidden likes
            rows.append(row)
    # duplicates (later collected wins), relative dates, bad rows
    for r in R.sample(rows, 12):
        d = dict(r)
        d["views"] = int(str(r["views"]).replace(",", "").replace("M", "000000").replace("K", "000").replace(".", "") or 0) or 600000
        d["data_collected_at"] = (COLLECTED - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
        rows.append(d)
    for r in R.sample(rows, 6):
        r["published_date"] = f"{R.randint(1, 6)}d ago"
    bad = [
        {"platform": "instagram", "content_url": "", "creator": "x", "caption": "no url", "published_date": "2026-12-01", "views": "900000", "likes": "9000", "comments": "10", "data_collected_at": COLLECTED.isoformat()},
        {"platform": "", "content_url": "https://example.com/video/1", "creator": "x", "caption": "unknown site", "published_date": "2026-12-01", "views": "900000", "likes": "9000", "comments": "10", "data_collected_at": COLLECTED.isoformat()},
        {"platform": "instagram", "content_url": url("instagram", 9001, "reel"), "creator": "badviews", "caption": "bad views", "published_date": "2026-12-01", "views": "lots", "likes": "9000", "comments": "10", "data_collected_at": COLLECTED.isoformat()},
        {"platform": "youtube", "content_url": url("youtube", 9002, "short"), "creator": "baddate", "caption": "bad date", "published_date": "not a date", "views": "900000", "likes": "9000", "comments": "10", "data_collected_at": COLLECTED.isoformat()},
        {"platform": "instagram", "content_url": url("instagram", 9003, "reel"), "creator": "futurepost", "caption": "Study abroad future date (flagged suspect)", "published_date": "2027-03-01", "views": "800000", "likes": "9000", "comments": "10", "data_collected_at": COLLECTED.isoformat()},
        {"platform": "instagram", "content_url": url("instagram", 9004, "reel"), "creator": "likesgtviews", "caption": "IELTS visa: views < likes (flagged suspect)", "published_date": "2026-12-01", "views": "5000", "likes": "9000", "comments": "10", "data_collected_at": COLLECTED.isoformat()},
    ]
    return rows + bad


def build_competitor() -> list[dict]:
    """Weekly-ish items for the watchlist over 8 weeks, with alias column names. Includes own accounts."""
    rows: list[dict] = []
    i = 5000
    for plat, handles in HANDLES.items():
        for h in handles:
            strength = R.uniform(0.3, 1.3)
            n = R.randint(4, 16)
            for _ in range(n):
                i += 1
                kind = {"instagram": "reel", "youtube": "short", "facebook": "reel"}[plat]
                age = R.uniform(0, 55)
                views = int(R.lognormvariate(12.6, 0.9) * strength * (1.15 if age < 28 else 0.9))
                lr = {"instagram": R.uniform(.02, .08), "youtube": R.uniform(.01, .04), "facebook": R.uniform(.004, .025)}[plat]
                rows.append({
                    "network": plat, "reel_url": url(plat, i, kind), "ownerUsername": h, "text": caption(),
                    "timestamp": (COLLECTED - timedelta(days=age)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "videoPlayCount": views, "likesCount": int(views * lr), "commentsCount": int(views * R.uniform(.0003, .004)),
                    "scraped_at": COLLECTED.strftime("%Y-%m-%d %H:%M:%S"), "followers": FOLLOWERS[h],
                    "videoDuration": f"PT{R.randint(0, 1)}M{R.randint(5, 59)}S" if plat == "youtube" else R.randint(15, 60)})
    return rows


def write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(exist_ok=True)
    cols: list[str] = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    v, c = build_viral(), build_competitor()
    write(OUT / "sample_viral.csv", v)
    write(OUT / "sample_competitor.csv", c)
    print(f"sample_viral.csv: {len(v)} rows, sample_competitor.csv: {len(c)} rows -> {OUT}")


if __name__ == "__main__":
    main()
