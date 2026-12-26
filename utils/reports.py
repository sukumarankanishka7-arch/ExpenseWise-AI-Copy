"""Report calculations and file exports. No Streamlit, no database writes."""
import csv
import io
from datetime import date

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font

from utils.analytics import category_totals, monthly_totals
from utils.budget_rules import budget_status
from utils.calculations import summarize

EXPENSE_HEADERS = ["ID", "Date", "Description", "Category",
                   "Payment method", "Amount (INR)", "Notes"]


def build_report(expenses: list[dict], budgets: list[dict], start: date,
                 end: date, categories: list[str] | None = None) -> dict:
    """Totals for start..end (inclusive). An empty category list means all."""
    if start > end:
        raise ValueError("The start date must be on or before the end date.")
    rows = [e for e in expenses
            if start.isoformat() <= e["expense_date"] <= end.isoformat()
            and (not categories or e["category"] in categories)]
    # Budgets are monthly, so every month the range touches is shown in full.
    compared = []
    for b in budgets:
        if not start.isoformat()[:7] <= b["month"] <= end.isoformat()[:7]:
            continue
        if categories and b["category"] not in categories:
            continue
        compared.append({
            "month": b["month"], "name": b["category"] or "Overall budget",
            "budget": b["amount_paise"], "spent": b["spent_paise"],
            **budget_status(b["amount_paise"], b["spent_paise"])})
    return {"start": start, "end": end, "expenses": rows,
            "summary": summarize(rows), "categories": category_totals(rows),
            "months": monthly_totals(rows), "budgets": compared}


def _safe_csv(value: str) -> str:
    """Stop spreadsheet programs running typed text as a formula."""
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


def expenses_csv(expenses: list[dict]) -> bytes:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(EXPENSE_HEADERS)
    for e in expenses:
        writer.writerow([
            e["id"], e["expense_date"], _safe_csv(e["description"]),
            _safe_csv(e["category"]), e["payment_method"],
            f"{e['amount_paise'] // 100}.{e['amount_paise'] % 100:02d}",
            _safe_csv(e["notes"])])
    # The BOM helps Excel read non-English text correctly.
    return output.getvalue().encode("utf-8-sig")


def _add_sheet(book: Workbook, title: str, headers: list[str], rows: list[list],
               money: tuple = ()) -> None:
    sheet = book.create_sheet(title)
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for r, row in enumerate(rows, start=2):
        for c, value in enumerate(row, start=1):
            if isinstance(value, str):
                value = ILLEGAL_CHARACTERS_RE.sub("", value)
            cell = sheet.cell(r, c, value)
            if isinstance(value, str):
                cell.data_type = "s"  # always text, never a formula
            elif isinstance(value, date):
                cell.number_format = "DD-MMM-YYYY"
            if headers[c - 1] in money:
                cell.number_format = '"₹"#,##0.00'
    for column in sheet.columns:
        sheet.column_dimensions[column[0].column_letter].width = 18
    sheet.freeze_panes = "A2"


def excel_report(report: dict) -> bytes:
    book = Workbook()
    book.remove(book.active)
    _add_sheet(book, "Expenses", EXPENSE_HEADERS, [
        [e["id"], date.fromisoformat(e["expense_date"]), e["description"],
         e["category"], e["payment_method"], e["amount_paise"] / 100, e["notes"]]
        for e in report["expenses"]], money=("Amount (INR)",))
    _add_sheet(book, "Categories", ["Category", "Amount (INR)", "Share %"], [
        [row.category, row.amount_paise / 100, round(row.percent, 1)]
        for row in report["categories"].itertuples()], money=("Amount (INR)",))
    _add_sheet(book, "Months", ["Month", "Amount (INR)"], [
        [row.label, row.amount_paise / 100]
        for row in report["months"].itertuples()], money=("Amount (INR)",))
    _add_sheet(book, "Budgets", ["Month", "Budget for", "Budget", "Actual",
                                 "Remaining", "Used %"], [
        [b["month"], b["name"], b["budget"] / 100, b["spent"] / 100,
         b["remaining"] / 100, b["percent"]]
        for b in report["budgets"]], money=("Budget", "Actual", "Remaining"))
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()
