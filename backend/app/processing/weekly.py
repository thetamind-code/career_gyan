"""Weekly Viral Reel Intelligence Report (.docx): top 20 reels, countries & topics, hooks & formats, competitor insights,
10 original reel ideas with hooks and scripts, and a 7-day publishing calendar. Built from the same filtered set as the dashboard."""
import io
import re
from collections import defaultdict
from datetime import datetime, timedelta
from statistics import mean

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Cm, Pt, RGBColor

from ..enrichment.llm import get_client
from .report import UNSET

BLUE, NAVY, SOFT = "1E4FA0", RGBColor(0x23, 0x34, 0x5A), RGBColor(0x5B, 0x65, 0x79)
FONT = "Arial"
SLOTS = ["7:30 PM", "7:30 PM", "7:30 PM", "7:30 PM", "6:30 PM", "11:00 AM", "11:00 AM"]   # Mon..Sun, IST (assumption)


# ------------------------------------------------------------------ docx helpers
def _shade(cell, hex_):
    pr = cell._tc.get_or_add_tcPr()
    el = OxmlElement("w:shd")
    el.set(qn("w:val"), "clear"); el.set(qn("w:color"), "auto"); el.set(qn("w:fill"), hex_)
    pr.append(el)


def _run(p, text, *, bold=False, size=10, color=None, italic=False):
    r = p.add_run(text)
    r.font.name, r.font.size, r.bold, r.italic = FONT, Pt(size), bold, italic
    r._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    if color is not None:
        r.font.color.rgb = color
    return r


def _link(p, url, text, size=9):
    rid = p.part.relate_to(url, RT.HYPERLINK, is_external=True)
    h = OxmlElement("w:hyperlink")
    h.set(qn("r:id"), rid)
    r = OxmlElement("w:r")
    pr = OxmlElement("w:rPr")
    for tag, attrs in (("w:rFonts", {"w:ascii": FONT, "w:hAnsi": FONT}), ("w:color", {"w:val": "0563C1"}), ("w:u", {"w:val": "single"}), ("w:sz", {"w:val": str(size * 2)})):
        e = OxmlElement(tag)
        for k, v in attrs.items():
            e.set(qn(k), v)
        pr.append(e)
    r.append(pr)
    t = OxmlElement("w:t"); t.text = text; t.set(qn("xml:space"), "preserve")
    r.append(t); h.append(r); p._p.append(h)


def _para(doc, text="", *, size=10, bold=False, color=None, after=4, italic=False, align=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_after, p.paragraph_format.space_before = Pt(after), Pt(0)
    if align:
        p.alignment = align
    if text:
        _run(p, text, bold=bold, size=size, color=color, italic=italic)
    return p


def _h1(doc, num, text):
    p = _para(doc, after=6)
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.keep_with_next = True
    _run(p, f"{num}  ", bold=True, size=16, color=RGBColor(0x1E, 0x4F, 0xA0))
    _run(p, text, bold=True, size=16, color=NAVY)
    return p


def _table(doc, headers, rows, widths, *, num_cols=(), link_col=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style, t.alignment, t.autofit = "Table Grid", WD_TABLE_ALIGNMENT.CENTER, False
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        _shade(c, "23345A")
        c.paragraphs[0].paragraph_format.space_after = Pt(0)
        _run(c.paragraphs[0], h, bold=True, size=9, color=RGBColor(255, 255, 255))
        if i in num_cols:
            c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    tr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader"); th.set(qn("w:val"), "true"); tr.append(th)   # repeat header row on each page
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        cant = OxmlElement("w:cantSplit"); cant.set(qn("w:val"), "true"); t.rows[-1]._tr.get_or_add_trPr().append(cant)
        for i, v in enumerate(row):
            p = cells[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            if ri % 2:
                _shade(cells[i], "F4F6FA")
            if i == link_col and v:
                _link(p, v, "Open reel")
            else:
                _run(p, "" if v is None else str(v), size=9)
            if i in num_cols:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for i, w in enumerate(widths):
        t.columns[i].width = Cm(w)
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)
    _para(doc, after=6)
    return t


# ------------------------------------------------------------------ numbers
k = lambda n: "–" if n is None else (f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.1f}K" if n >= 1e3 else f"{int(n)}")  # noqa: E731
pc = lambda x: f"{round(x * 100)}%"  # noqa: E731


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return round(mean(xs)) if xs else None


def _agg(rows, key, min_reels=1):
    g = defaultdict(list)
    for r in rows:
        if r.get(key):
            g[r[key]].append(r)
    out = [{"name": n, "reels": len(v), "share": len(v) / len(rows) if rows else 0, "avg_views": _avg([x["views"] for x in v]),
            "best": max(v, key=lambda x: x["views"])} for n, v in g.items() if len(v) >= min_reels]
    return sorted(out, key=lambda x: (-x["avg_views"] if x["avg_views"] else 0, -x["reels"]))


def _findings(res):
    rows = res["rows"]
    own = {(r["country"], r["topic"]) for r in rows if r.get("is_own")}
    combos = defaultdict(list)
    for r in rows:
        if r["country"] and r["topic"]:
            combos[(r["country"], r["topic"])].append(r["views"])
    gaps = sorted(({"country": c, "category": t, "reels": len(v), "avg_views": _avg(v)} for (c, t), v in combos.items() if (c, t) not in own),
                  key=lambda g: -(g["avg_views"] or 0))[:6]
    best = {}
    for plat in {r["platform"] for r in rows}:
        sub = [r for r in rows if r["platform"] == plat]
        h, f = _agg(sub, "hook_type"), _agg(sub, "storytelling_format")
        best[plat] = {"hook": h[0]["name"] if h else None, "format": f[0]["name"] if f else None}
    named = lambda xs: [x for x in xs if x["name"] != UNSET]  # noqa: E731
    return {"top_countries": [{"country": c["name"], "reels": c["reels"]} for c in named(res["by_country"])[:6]],
            "top_categories": [{"category": t["name"], "reels": t["reels"]} for t in named(res["by_topic"])[:6]],
            "gaps": gaps, "best_by_platform": best,
            "top_hooks": [{"hook": h["name"], "avg_views": h["avg_views"], "reels": h["reels"]} for h in _agg(rows, "hook_type")[:5]]}


def _ideas(res, n=10):
    try:
        out = get_client().generate_concepts(_findings(res), n)
    except Exception:
        from ..enrichment.heuristic import HeuristicClient
        out = HeuristicClient().generate_concepts(_findings(res), n)
    return out[:n]


_POINTS = {   # what a good 3-point explainer covers per topic; the creator fills in the verified figures
    "visa": ["the document students most often get wrong", "how long approval really takes and when to apply", "the one question the officer always asks"],
    "scholarship": ["who is actually eligible (not just the headline)", "the deadline and how to apply", "the mistake that gets applications rejected"],
    "part-time jobs": ["how many hours students are allowed to work", "typical pay in ₹ after tax", "where students actually find these jobs"],
    "cost & finance": ["tuition for one year in ₹", "monthly living cost in ₹", "the cost nobody budgets for"],
    "university selection": ["ranking vs. fit: what to check first", "the course-level detail that changes outcomes", "how to shortlist in one evening"],
    "exams": ["the score you really need (not the minimum)", "how long to prepare and when to book", "the section most students lose marks on"],
    "pr & settlement": ["the route from student visa to PR", "how long it realistically takes", "the step people miss"],
    "student life": ["a normal day from morning to night", "what surprised you most", "what you would do differently"],
}
_DEFAULT_POINTS = ["the fact most students miss", "the number that matters in ₹", "the mistake to avoid"]


def _script(c, topic):
    """Timed spoken script. Uses the model's own outline when it wrote one; otherwise a structured shooting script from the data."""
    if "Three facts about" not in c.outline:                                  # a model-written outline: keep it
        beats = [b.strip() for b in re.split(r"\s*(?=\d\)\s)", c.outline) if b.strip()]
        return beats if len(beats) > 1 else [c.outline]
    pts = _POINTS.get((topic or "").lower(), _DEFAULT_POINTS)
    t, ctry = (topic or "this").lower(), c.target_country
    who = "parents" if c.audience == "parent" else "Indian students"
    return [
        f"0–3s  HOOK: say the hook above to camera. Put the key number or claim on screen as large text.",
        f"3–10s  PROMISE: “If you’re one of the {who} thinking about {t} in {ctry}, here are 3 things to know in 40 seconds.”",
        f"10–20s  POINT 1: {pts[0]}. One line to camera, then the answer on screen. [Check the figure on the official {ctry} source before you post.]",
        f"20–30s  POINT 2: {pts[1]}. Cut to a screen recording or a simple graphic.",
        f"30–42s  POINT 3: {pts[2]}. Say it as a warning, not a lecture.",
        f"42–50s  PAYOFF: one sentence on what to do next, with the single most useful link or step.",
        f"50–60s  CTA: {c.cta}.",
    ]


def _proof(rows, country, topic):
    """The best-performing reel that matches an idea, as evidence (not something to copy)."""
    for pred in (lambda r: r["country"] == country and r["topic"] == topic, lambda r: r["topic"] == topic, lambda r: r["country"] == country):
        m = [r for r in rows if pred(r)]
        if m:
            return max(m, key=lambda r: r["views"])
    return None


def _calendar(ideas, start):
    """One idea per day, never the same country two days running where the pool allows it."""
    pool, order, last = list(range(len(ideas))), [], None
    while pool and len(order) < 7:
        pick = next((i for i in pool if last is None or ideas[i].target_country != last), pool[0])
        pool.remove(pick); order.append(pick); last = ideas[pick].target_country
    return [(start + timedelta(days=d), ideas[i], SLOTS[(start + timedelta(days=d)).weekday()]) for d, i in enumerate(order)]


# ------------------------------------------------------------------ document
def build(res: dict) -> bytes:
    rows, p = res["rows"], res["params"]
    start, end = datetime.fromisoformat(res["window_from"]), datetime.fromisoformat(res["as_of"])
    span = f"{start:%b %d} – {end:%b %d, %Y}" if start.year == end.year else f"{start:%b %d, %Y} – {end:%b %d, %Y}"
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(1.9)
    sec.top_margin = sec.bottom_margin = Cm(1.8)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = FONT, Pt(10)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)

    # --- cover
    cover = doc.add_table(rows=1, cols=1)
    cover.alignment = WD_TABLE_ALIGNMENT.CENTER
    c = cover.rows[0].cells[0]
    _shade(c, BLUE)
    c.width = Cm(17.2)
    trh = OxmlElement("w:trHeight"); trh.set(qn("w:val"), str(int(12 * 567))); trh.set(qn("w:hRule"), "atLeast")
    cover.rows[0]._tr.get_or_add_trPr().append(trh)
    white = RGBColor(255, 255, 255)
    first = c.paragraphs[0]; first.paragraph_format.space_before = Pt(60)
    _run(first, "Career Gyan", bold=True, size=14, color=white)
    for line in ("Weekly", "Viral Reel", "Intelligence", "Report"):
        q = c.add_paragraph(); q.paragraph_format.space_after = Pt(0)
        _run(q, line, bold=True, size=34, color=white)
    q = c.add_paragraph(); q.paragraph_format.space_before = Pt(24)
    _run(q, span, bold=True, size=13, color=white)
    q = c.add_paragraph()
    _run(q, f"Reels with more than {p['min_views']:,} views, published in the last {p['days']} days · {len(rows):,} reels analysed", size=10, color=RGBColor(0xDD, 0xE6, 0xF5))
    _para(doc, after=10)
    _para(doc, "Report includes", bold=True, size=12, color=NAVY, after=4)
    for i, t in enumerate(["Top 20 viral reels (with links)", "Top countries and topics", "Trending hooks and formats", "Competitor insights",
                           "10 original reel ideas (with hooks and scripts)", "7-day publishing calendar"], 1):
        _para(doc, f"{i}.  {t}", size=10, after=2)

    # --- key takeaways
    doc.add_page_break()
    countries = [x for x in res["by_country"] if x["name"] != UNSET]
    topics = [x for x in res["by_topic"] if x["name"] != UNSET]
    hooks, fmts = _agg(rows, "hook_type", 2), _agg(rows, "storytelling_format", 2)
    accts = res["competitors"]
    _h1(doc, "", "Key takeaways")
    tk = [f"{len(rows):,} reels crossed {p['min_views']:,} views in this period, averaging {k(res['kpis']['avg_views'])} views and {k(res['kpis']['avg_likes'])} likes."]
    if countries:
        tk.append(f"{countries[0]['name']} leads by volume with {pc(countries[0]['share'])} of viral reels" + (f", followed by {countries[1]['name']} ({pc(countries[1]['share'])})." if len(countries) > 1 else "."))
    if topics:
        tk.append(f"{topics[0]['name']} is the most common topic ({pc(topics[0]['share'])})" + (f", then {topics[1]['name']} ({pc(topics[1]['share'])})." if len(topics) > 1 else "."))
    if hooks:
        tk.append(f"Best-performing hook style by average views: {hooks[0]['name']} ({k(hooks[0]['avg_views'])} across {hooks[0]['reels']} reels).")
    if fmts:
        tk.append(f"Best-performing format: {fmts[0]['name']} ({k(fmts[0]['avg_views'])} average views).")
    if accts:
        tk.append(f"{accts[0]['account']} earned the most total views ({k(accts[0]['total_views'])} from {accts[0]['reels']} reels).")
    unset = sum(1 for r in rows if not r["country"])
    if unset:
        tk.append(f"{unset} of {len(rows)} reels have no detectable country (caption names none), so they are excluded from the country ranking.")
    for t in tk:
        pp = _para(doc, after=3); pp.paragraph_format.left_indent = Cm(0.5); pp.paragraph_format.first_line_indent = Cm(-0.4)
        _run(pp, "•  ", bold=True, color=RGBColor(0x1E, 0x4F, 0xA0)); _run(pp, t)

    # --- 1 top 20
    _h1(doc, "1", "Top 20 Viral Reels")
    top = rows[:20]
    _table(doc, ["#", "Account", "Views", "Likes", "Country", "Topic", "Link"],
           [[i, f"@{r['creator'] or 'unknown'}", k(r["views"]), "–" if r["likes"] is None else k(r["likes"]), r["country"] or UNSET, r["topic"] or UNSET, r["content_url"]]
            for i, r in enumerate(top, 1)], [0.9, 4.2, 1.8, 1.8, 2.8, 3.4, 2.3], num_cols=(2, 3), link_col=6)
    if top and any(r["hook_text"] for r in top[:5]):
        _para(doc, "What the top reels open with", bold=True, size=10, color=NAVY, after=3)
        for r in [r for r in top if r["hook_text"]][:5]:
            pp = _para(doc, after=2); pp.paragraph_format.left_indent = Cm(0.5)
            _run(pp, f"@{r['creator']} · {k(r['views'])}: ", bold=True, size=9); _run(pp, f"“{r['hook_text'][:160]}”", size=9, italic=True)

    # --- 2 countries & topics
    _h1(doc, "2", "Top Countries & Topics")
    _para(doc, "Share of viral reels and average views. Reels whose caption names no country or topic are counted separately.", size=9, color=SOFT)
    _table(doc, ["Country", "Reels", "Share", "Avg views"], [[x["name"], x["reels"], pc(x["share"]), k(x["avg_views"])] for x in res["by_country"][:10]], [6, 2.5, 2.5, 3], num_cols=(1, 2, 3))
    _table(doc, ["Topic", "Reels", "Share", "Avg views"], [[x["name"], x["reels"], pc(x["share"]), k(x["avg_views"])] for x in res["by_topic"][:10]], [6, 2.5, 2.5, 3], num_cols=(1, 2, 3))

    # --- 3 hooks & formats
    _h1(doc, "3", "Trending Hooks & Formats")
    _para(doc, "Ranked by average views among this period’s viral reels (styles used by at least two reels).", size=9, color=SOFT)
    _table(doc, ["Hook style", "Reels", "Avg views", "Example opening line"],
           [[h["name"], h["reels"], k(h["avg_views"]), (h["best"]["hook_text"] or "")[:110]] for h in hooks[:6]] or [["No hook data yet", "", "", "Run “Re-run enrichment” on Upload & Ingest"]],
           [3.6, 1.6, 2.2, 9.8], num_cols=(1, 2))
    _table(doc, ["Format", "Reels", "Avg views", "Best reel"],
           [[f["name"], f["reels"], k(f["avg_views"]), f"@{f['best']['creator']} · {k(f['best']['views'])}"] for f in fmts[:6]] or [["No format data yet", "", "", ""]],
           [5.2, 1.6, 2.2, 8.2], num_cols=(1, 2))

    # --- 4 competitors
    _h1(doc, "4", "Competitor Insights")
    comp_rows = [r for r in rows if r["dataset_type"] == "competitor_monitoring"]
    pool, label = (comp_rows, "Accounts from your competitor list") if comp_rows else (rows, "Accounts in the viral set (no competitor-monitoring reels matched this period)")
    _para(doc, label + ".", size=9, color=SOFT)
    by = defaultdict(list)
    for r in pool:
        by[r["creator"] or "unknown"].append(r)
    board = sorted(by.items(), key=lambda kv: -sum(x["views"] for x in kv[1]))[:10]
    def mode(xs):
        xs = [x for x in xs if x]
        return max(set(xs), key=xs.count) if xs else "–"
    _table(doc, ["Account", "Reels", "Total views", "Avg views", "Top topic", "Top hook", "Best reel"],
           [[f"@{a}", len(v), k(sum(x["views"] for x in v)), k(_avg([x["views"] for x in v])), mode([x["topic"] for x in v]), mode([x["hook_type"] for x in v]),
             max(v, key=lambda x: x["views"])["content_url"]] for a, v in board], [3.4, 1.2, 2.1, 2.0, 3.0, 2.6, 2.2], num_cols=(1, 2, 3), link_col=6)
    if board:
        a, v = board[0]
        _para(doc, f"@{a} leads this group with {k(sum(x['views'] for x in v))} views across {len(v)} reels, mostly on {mode([x['topic'] for x in v])}.", size=10)

    # --- 5 ideas
    ideas = _ideas(res)
    doc.add_page_break()
    _h1(doc, "5", "10 Original Reel Ideas")
    _para(doc, "Built from this period’s data. The “Evidence” line links the best-performing matching reel so you can see what proved the angle; do not copy it. Any statistic inside a hook is a placeholder: replace it with a figure you can source before posting.", size=9, color=SOFT)
    for i, c in enumerate(ideas, 1):
        box = doc.add_table(rows=1, cols=1); box.style = "Table Grid"; box.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = box.rows[0].cells[0]; cell.width = Cm(17.2); _shade(cell, "F4F6FA")
        cant = OxmlElement("w:cantSplit"); cant.set(qn("w:val"), "true"); box.rows[0]._tr.get_or_add_trPr().append(cant)
        h = cell.paragraphs[0]; h.paragraph_format.space_after = Pt(2)
        _run(h, f"Idea {i}  ", bold=True, size=11, color=RGBColor(0x1E, 0x4F, 0xA0)); _run(h, c.title, bold=True, size=11, color=NAVY)
        m = cell.add_paragraph(); m.paragraph_format.space_after = Pt(4)
        _run(m, f"{c.platform} · {c.format} · for {c.target_country} · audience: {c.audience}", size=8.5, color=SOFT)
        def line(label, text):
            q = cell.add_paragraph(); q.paragraph_format.space_after = Pt(3)
            _run(q, f"{label}  ", bold=True, size=9.5); _run(q, text, size=9.5)
        line("Hook (0–3s):", c.hook.strip())
        topic_guess = next((t["name"] for t in topics if t["name"].lower() in (c.title + c.rationale + c.outline).lower()), None)
        q = cell.add_paragraph(); q.paragraph_format.space_after = Pt(1); _run(q, "Script:", bold=True, size=9.5)
        for b in _script(c, topic_guess):
            q = cell.add_paragraph(); q.paragraph_format.space_after = Pt(1); q.paragraph_format.left_indent = Cm(0.5)
            _run(q, b, size=9.5)
        if c.visual_cue:
            line("Visuals:", c.visual_cue)
        line("Call to action:", c.cta)
        line("Why it should work:", c.rationale)
        ev = _proof(rows, c.target_country, topic_guess)
        if ev:
            q = cell.add_paragraph(); q.paragraph_format.space_after = Pt(2)
            _run(q, "Evidence:  ", bold=True, size=9.5); _run(q, f"@{ev['creator']} · {k(ev['views'])} views · ", size=9.5); _link(q, ev["content_url"], "open reel", 9)
        _para(doc, after=6)

    # --- 6 calendar
    _h1(doc, "6", "7-Day Publishing Calendar")
    today = (datetime.utcnow() + timedelta(hours=5, minutes=30)).date()
    cal = _calendar(ideas, datetime.combine(today + timedelta(days=1), datetime.min.time()))
    _para(doc, "One idea per day, starting tomorrow. Times are IST suggestions (evenings on weekdays, late morning at weekends); replace them with your own best posting times from platform analytics.", size=9, color=SOFT)
    _table(doc, ["Day", "Date", "Time (IST)", "Idea", "Where"],
           [[d.strftime("%A"), d.strftime("%d %b"), t, c.title, "Instagram, repurpose to YouTube Shorts and Facebook" if c.platform == "cross-platform" else c.platform.capitalize()] for d, c, t in cal],
           [2.3, 1.9, 2.0, 7.0, 4.0])
    _para(doc, f"Generated {datetime.utcnow() + timedelta(hours=5, minutes=30):%d %b %Y, %H:%M} IST by Instaveda. Views are as reported by each platform; ideas are starting points to test, not guarantees.", size=8, color=SOFT, italic=True)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
