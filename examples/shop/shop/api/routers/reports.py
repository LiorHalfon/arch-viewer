"""The monthly sales report, as data or as a page to print."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse

from shop.api.dependencies import Analytics, Store
from shop.api.schemas import ReportOut
from shop.reports.monthly import MonthlyReport, monthly_report
from shop.reports.printed import page

router = APIRouter(prefix="/reports", tags=["reports"])


def report_for(year: int, month: int, store: Store, analytics: Analytics) -> MonthlyReport:
    """The orders come from the store and the visitors from analytics."""
    return monthly_report(
        store.placed_in(year, month), analytics.visitors(year, month), year, month
    )


Report = Annotated[MonthlyReport, Depends(report_for)]


@router.get("/{year}/{month}")
def as_data(report: Report) -> ReportOut:
    return ReportOut(**asdict(report), conversion=report.conversion)


@router.get("/{year}/{month}/printed", response_class=PlainTextResponse)
def as_page(report: Report) -> str:
    return page(report)
