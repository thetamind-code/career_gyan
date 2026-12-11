from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from ..db import DB, get_db
from ..processing import excel_export, report, weekly
from ..security import current_user

router = APIRouter(prefix="/api/processing", tags=["processing"], dependencies=[Depends(current_user)])

Days = Query(default=7, ge=1, le=730)
Views = Query(default=500_000, ge=0)
Platform = Query(default="all", pattern="^(all|instagram|facebook|youtube)$")
Dataset = Literal["all", "viral_discovery", "competitor_monitoring"]
Anchor = Literal["data", "today"]


@router.get("/run")
def run(days: int = Days, min_views: int = Views, platform: str = Platform, dataset: Dataset = "all", anchor: Anchor = "data",
        classify: bool = False, s: DB = Depends(get_db)):
    """Counts and rows for the rules. Classification (and its saved results) only happens when classify=true, i.e. when the user presses Run processing."""
    return report.to_json(report.run(s, days=days, min_views=min_views, platform=platform, dataset=dataset, anchor=anchor, classify=classify))


@router.get("/export.xlsx")
def export(days: int = Days, min_views: int = Views, platform: str = Platform, dataset: Dataset = "all", anchor: Anchor = "data",
           s: DB = Depends(get_db)):
    res = report.run(s, days=days, min_views=min_views, platform=platform, dataset=dataset, anchor=anchor, classify=False)
    name = f"Career_Gyan_Viral_Reel_Intelligence_{datetime.utcnow():%Y%m%d}.xlsx"
    return Response(excel_export.build(res), headers={"Content-Disposition": f'attachment; filename="{name}"'},
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/report.docx")
def weekly_report(days: int = Days, min_views: int = Views, platform: str = Platform, dataset: Dataset = "all", anchor: Anchor = "data",
                  s: DB = Depends(get_db)):
    res = report.run(s, days=days, min_views=min_views, platform=platform, dataset=dataset, anchor=anchor, classify=False)
    if not res["rows"]:
        raise HTTPException(400, "No reels match the current rules, so there is nothing to report. Widen the days or lower the views threshold in Data Processing.")
    name = f"Career_Gyan_Weekly_Viral_Reel_Report_{datetime.utcnow():%Y%m%d}.docx"
    return Response(weekly.build(res), headers={"Content-Disposition": f'attachment; filename="{name}"'},
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


@router.get("/export.csv")
def export_csv(days: int = Days, min_views: int = Views, platform: str = Platform, dataset: Dataset = "all", anchor: Anchor = "data",
               s: DB = Depends(get_db)):
    """The processed reels as plain UTF-8 CSV, ready to paste or upload into an LLM."""
    res = report.run(s, days=days, min_views=min_views, platform=platform, dataset=dataset, anchor=anchor, classify=False)
    name = f"Career_Gyan_Processed_Reels_{datetime.utcnow():%Y%m%d}.csv"
    return Response(excel_export.to_csv(res), headers={"Content-Disposition": f'attachment; filename="{name}"'}, media_type="text/csv; charset=utf-8")
