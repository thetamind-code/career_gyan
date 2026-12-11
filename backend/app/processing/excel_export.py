"""Exports of the processed data: an Excel workbook (Viral Reels, Competitor Analysis, Country Analysis, Content Ideas) and a CSV.

Everything is written as plain values, never formulas, so any tool (pandas, an LLM file upload, Google Sheets, a preview pane) reads
the same numbers without a recalculation step."""
import csv
import io
from collections import defaultdict

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

from .report import UNSET

NAVY, LINE = "23345A", "D9DBD3"
F = lambda **k: Font(name="Arial", size=k.pop("size", 10), **k)  # noqa: E731
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
THIN = Side(style="thin", color=LINE)
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

# (header, width, key/func, number format) for the processed-data table, shared by the sheet and the CSV
def _eng(r):
    return round((((r["likes"] or 0) + (r["comments"] or 0)) / r["views"]), 4) if r["views"] else None


REEL_COLUMNS = [
    ("S.No.", 7, None, None), ("Platform", 11, "platform", None), ("Reel URL", 44, "content_url", None), ("Account", 22, "creator", None),
    ("Content type", 12, "content_type", None), ("Data source", 20, "dataset_type", None),
    ("Published", 13, lambda r: r["published_date"], "dd-mmm-yyyy"), ("Collected", 13, lambda r: r["data_collected_at"], "dd-mmm-yyyy"),
    ("Views", 13, "views", "#,##0"), ("Likes", 11, "likes", "#,##0"), ("Comments", 11, "comments", "#,##0"),
    ("Engagement rate", 12, _eng, "0.00%"), ("Duration (s)", 11, "duration_sec", "0"),
    ("Country", 16, lambda r: r["country"] or UNSET, None), ("Topic", 18, lambda r: r["topic"] or UNSET, None),
    ("Audience", 11, lambda r: r["audience"] or UNSET, None), ("Language", 11, "language", None),
    ("Hook type", 16, "hook_type", None), ("Hook text", 50, "hook_text", None), ("Storytelling format", 22, "storytelling_format", None),
    ("Hashtags", 30, "hashtags", None), ("Title", 36, "title", None), ("Caption", 70, "caption", None),
]


def _val(col, r, i):
    key = col[2]
    return i if key is None else key(r) if callable(key) else r.get(key)


def _head(ws, headers, widths):
    for i, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=i, value=h)
        c.font, c.fill, c.border = F(bold=True, color="FFFFFF"), HEAD_FILL, BOX
        c.alignment = Alignment(horizontal="left" if i == 1 else "center", vertical="center", wrap_text=True)
        ws.column_dimensions[L(i)].width = widths[i - 1]
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"


def _fill(ws, rows, fmts):
    for ri, row in enumerate(rows, 2):
        for ci, v in enumerate(row, 1):
            c = ws.cell(row=ri, column=ci, value=v)
            c.font, c.border = F(), BOX
            if ci in fmts:
                c.number_format = fmts[ci]
    ws.auto_filter.ref = f"A1:{L(ws.max_column)}{max(ws.max_row, 2)}"


def to_csv(res: dict) -> str:
    """The processed reels as UTF-8 CSV (header row + one row per reel): the simplest thing to paste or upload into an LLM."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([c[0] for c in REEL_COLUMNS])
    for i, r in enumerate(res["rows"], 1):
        w.writerow([("" if v is None else v.isoformat(sep=" ", timespec="seconds") if hasattr(v, "isoformat") else v)
                    for v in (_val(c, r, i) for c in REEL_COLUMNS)])
    return buf.getvalue()


def build(res: dict) -> bytes:
    rows = res["rows"]
    wb = Workbook()
    vr = wb.active
    vr.title = "Viral Reels"

    _head(vr, [c[0] for c in REEL_COLUMNS], [c[1] for c in REEL_COLUMNS])
    _fill(vr, [[_val(c, r, i) for c in REEL_COLUMNS] for i, r in enumerate(rows, 1)], {i: c[3] for i, c in enumerate(REEL_COLUMNS, 1) if c[3]})
    for r in range(2, vr.max_row + 1):
        link = vr.cell(r, 3)
        if link.value:
            link.hyperlink = link.value
            link.font = F(color="0563C1", underline="single")

    ca = wb.create_sheet("Competitor Analysis")
    cols = ["Account", "Platform", "Reels", "Total Views", "Avg Views", "Avg Likes", "Top Reel Views", "Top Topic", "Top Country"]
    _head(ca, cols, [26, 12, 9, 15, 14, 12, 15, 20, 18])
    _fill(ca, [[c["account"], c["platform"], c["reels"], c["total_views"], c["avg_views"], c["avg_likes"], c["top_views"], c["top_topic"] or UNSET,
                c["top_country"] or UNSET] for c in res["competitors"][:500]], {4: "#,##0", 5: "#,##0", 6: "#,##0", 7: "#,##0"})

    cy = wb.create_sheet("Country Analysis")
    cols = ["Country", "Reels", "Share", "Total Views", "Avg Views", "Avg Likes", "Student", "Parent", "Both", "Top Topic"]
    _head(cy, cols, [22, 9, 9, 15, 14, 12, 10, 10, 10, 22])
    by = defaultdict(list)
    for r in rows:
        by[r["country"] or UNSET].append(r)

    def mode(xs):
        xs = [x for x in xs if x]
        return max(set(xs), key=xs.count) if xs else ""
    _fill(cy, [[c["name"], c["reels"], c["share"], sum(x["views"] for x in by[c["name"]]), c["avg_views"], c["avg_likes"],
                *(sum(1 for x in by[c["name"]] if x["audience"] == a) for a in ("student", "parent", "both")),
                mode([x["topic"] or UNSET for x in by[c["name"]]])] for c in res["by_country"]], {3: "0%", 4: "#,##0", 5: "#,##0", 6: "#,##0"})

    ci = wb.create_sheet("Content Ideas")
    cols = ["#", "Idea", "Topic", "Hook type", "Format", "Target country", "Reels", "Avg Views", "Example hook", "Example reel"]
    _head(ci, cols, [5, 58, 18, 16, 18, 18, 8, 13, 52, 40])
    ideas = res["ideas"]
    _fill(ci, [[i, d["idea"][0].upper() + d["idea"][1:], d["topic"], d["hook_type"], d["format"], d["country"], d["reels"], d["avg_views"],
                d["example_hook"], d["example_url"]] for i, d in enumerate(ideas, 1)], {8: "#,##0"})
    note = ("Derived from the filtered reels: each row is a topic × hook type × storytelling format combination, ranked by average views. "
            if ideas else "No hook data yet for these reels. Run 'Re-run enrichment' on Upload & Ingest, then export again. ")
    ci.cell(max(len(ideas) + 3, 3), 1, note + "Starting points to test, not guarantees.").font = F(color="5B6579", size=9)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
