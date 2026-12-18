"""The monthly report as a page of plain text, for printing."""

from shop.reports.monthly import MonthlyReport


def page(report: MonthlyReport) -> str:
    title = f"Sales for {report.year}-{report.month:02d}"
    rows = [
        ("Orders", f"{report.orders:,}"),
        ("Revenue", f"${report.revenue / 100:,.2f}"),
        ("Visitors", f"{report.visitors:,}"),
        ("Conversion", f"{report.conversion:.1%}"),
    ]
    return "\n".join([title, "=" * len(title), *(f"{k:<12}{v:>14}" for k, v in rows)]) + "\n"
