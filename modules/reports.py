"""The Reports page: period reports, downloads and database backup."""
import calendar
from datetime import date

import pandas as pd
import plotly.express as px
import streamlit as st

import config
import database
from utils.calculations import format_inr
from utils.reports import build_report, excel_report, expenses_csv


def _choose_period() -> tuple[date, date] | None:
    today = config.today()
    if st.radio("Report type", ("Monthly", "Custom range"), horizontal=True) == "Monthly":
        left, right = st.columns(2)
        month = left.selectbox("Month", range(1, 13), index=today.month - 1,
                               format_func=lambda m: calendar.month_name[m])
        years = list(range(today.year, config.EARLIEST_DATE.year - 1, -1))
        year = right.selectbox("Year", years)
        return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
    left, right = st.columns(2)
    limits = {"min_value": config.EARLIEST_DATE, "max_value": today,
              "format": "DD/MM/YYYY"}
    start = left.date_input("Start date", today.replace(day=1), **limits)
    end = right.date_input("End date", today, **limits)
    if start > end:
        st.error("The start date must be on or before the end date.")
        return None
    return start, end


def _chart(data: pd.DataFrame, x: str, title: str) -> None:
    frame = data.assign(Rupees=data["amount_paise"] / 100)
    figure = px.bar(frame, x=x, y="Rupees", labels={x: ""},
                    color_discrete_sequence=["#168F87"])
    figure.update_xaxes(type="category")
    figure.update_layout(height=340, margin=dict(l=0, r=0, t=10, b=0))
    st.subheader(title)
    st.plotly_chart(figure, width="stretch")


def _show(report: dict) -> None:
    totals = report["summary"]
    cards = (("Total spent", format_inr(totals["total"])),
             ("Transactions", totals["count"]),
             ("Average", format_inr(totals["average"])),
             ("Highest", format_inr(totals["highest"])))
    for column, (label, value) in zip(st.columns(4), cards):
        column.metric(label, value, border=True)
    if not report["expenses"]:
        st.info("No expenses match this period and these categories.")
    else:
        left, right = st.columns(2)
        with left:
            _chart(report["categories"], "category", "By category")
        with right:
            _chart(report["months"], "label", "By month")
        table = report["categories"]
        st.dataframe(pd.DataFrame({
            "Category": table["category"],
            "Amount": table["amount_paise"].map(format_inr),
            "Share": table["percent"].map("{:.1f}%".format),
        }), hide_index=True, width="stretch")
    st.subheader("Budget versus actual")
    if not report["budgets"]:
        st.caption("No budgets are set for this period.")
        return
    st.caption("Budgets are monthly, so these figures cover whole months.")
    st.dataframe(pd.DataFrame([{
        "Month": b["month"], "Budget for": b["name"],
        "Budget": format_inr(b["budget"]), "Actual": format_inr(b["spent"]),
        "Remaining": format_inr(b["remaining"]), "Used": f"{b['percent']:.1f}%"}
        for b in report["budgets"]]), hide_index=True, width="stretch")


def _downloads(report: dict, path) -> None:
    st.subheader("Downloads")
    name = f"expensewise_{report['start']}_to_{report['end']}"
    left, middle, right = st.columns(3)
    left.download_button("Expenses (CSV)", expenses_csv(report["expenses"]),
                         f"{name}.csv", "text/csv", on_click="ignore",
                         disabled=not report["expenses"])
    middle.download_button(
        "Full report (Excel)", excel_report(report), f"{name}.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        on_click="ignore")
    right.download_button(
        "Database backup", database.backup_bytes(path),
        f"expensewise_backup_{config.today()}.db", "application/octet-stream",
        on_click="ignore")
    st.caption("The backup holds every record, not only this period. "
               "Keep it private and never upload it to GitHub.")


def render(path=None) -> None:
    """Draw the page. The path is only passed in by tests."""
    path = path or config.DATABASE_PATH
    st.title("Reports")
    try:
        database.init_db(path)
        expenses = database.list_expenses(path)
        budgets = database.list_budgets(path)
        period = _choose_period()
        if period is None:
            return
        names = sorted({e["category"] for e in expenses})
        chosen = st.multiselect("Categories", names, placeholder="All categories")
        if not expenses:
            st.info("No expenses yet. Add some on the Expenses page.")
        with st.spinner("Preparing report..."):
            report = build_report(expenses, budgets, *period, chosen)
            _show(report)
            _downloads(report, path)
    except database.DatabaseError as error:
        st.error(str(error))
