"""The Dashboard page. It only reads from the database."""
import pandas as pd
import plotly.express as px
import streamlit as st

import config
import database
from modules.budget_widgets import alerts, summary_cards
from utils.analytics import (category_totals, month_spending, monthly_totals,
                             recent_expenses)
from utils.calculations import format_inr, summarize

# One fixed colour per category, readable on light and dark backgrounds.
CATEGORY_COLORS = dict(zip(config.DEFAULT_CATEGORIES, (
    "#168F87", "#4C8BC9", "#D9902F", "#7D6BC4", "#C9628F",
    "#4FA36C", "#C8624E", "#35A7C2", "#A39A3A", "#7C8D96")))


def _clear_dates() -> None:
    st.session_state.update({"d_from": None, "d_to": None})


def _date_filter():
    """Return (start, end). Empty boxes mean no limit."""
    left, right = st.columns(2)
    limits = {"value": None, "min_value": config.EARLIEST_DATE,
              "max_value": config.today(), "format": "DD/MM/YYYY"}
    start = left.date_input("From date", key="d_from", **limits)
    end = right.date_input("To date", key="d_to", **limits)
    st.button("Show all time", on_click=_clear_dates)
    return start, end


def _cards(shown: list[dict], everything: list[dict]) -> None:
    totals = summarize(shown)
    today = config.today()
    cards = (
        ("Total expenses", format_inr(totals["total"]), "Within the selected dates."),
        (f"This month ({today:%b %Y})", format_inr(month_spending(everything, today)),
         "Always the current month, whatever dates are selected."),
        ("Transactions", str(totals["count"]), "Within the selected dates."),
        ("Average expense", format_inr(totals["average"]), "Within the selected dates."),
    )
    for column, (label, value, note) in zip(st.columns(4), cards):
        column.metric(label, value, help=note, border=True)


def _monthly_chart(expenses: list[dict]) -> None:
    data = monthly_totals(expenses)
    data["rupees"] = data["amount_paise"] / 100
    data["amount"] = data["amount_paise"].map(format_inr)
    figure = px.bar(data, x="label", y="rupees", custom_data=["amount"])
    figure.update_traces(marker_color="#168F87",
                         hovertemplate="%{x}<br>%{customdata[0]}<extra></extra>")
    figure.update_xaxes(title=None, type="category")
    figure.update_yaxes(title=None, tickprefix="₹")
    figure.update_layout(height=380, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(figure, width="stretch")


def _category_chart(expenses: list[dict]) -> None:
    data = category_totals(expenses)
    data["rupees"] = data["amount_paise"] / 100
    data["amount"] = data["amount_paise"].map(format_inr)
    # The legend shows the name and amount; the slices show the percentage.
    data["legend"] = data["category"] + " · " + data["amount"]
    palette = list(CATEGORY_COLORS.values())
    # Custom categories get a colour based on their name, so it stays the same.
    colors = {row.legend: CATEGORY_COLORS.get(
        row.category, palette[sum(map(ord, row.category)) % len(palette)])
              for row in data.itertuples()}
    figure = px.pie(data, names="legend", values="rupees", hole=0.6,
                    color="legend", color_discrete_map=colors)
    figure.update_traces(textinfo="percent", textposition="inside", sort=False,
                         hovertemplate="%{label}<br>%{percent}<extra></extra>")
    figure.update_layout(height=380, margin=dict(l=0, r=0, t=10, b=0),
                         legend=dict(orientation="h", y=-0.05))
    st.plotly_chart(figure, width="stretch")


def _recent_table(expenses: list[dict]) -> None:
    frame = pd.DataFrame(recent_expenses(expenses))
    frame = frame[["description", "amount_paise", "expense_date",
                   "category", "payment_method"]]
    frame.columns = ["Description", "Amount", "Date", "Category", "Payment method"]
    frame["Date"] = pd.to_datetime(frame["Date"])
    st.dataframe(frame.style.format({"Amount": format_inr}), hide_index=True,
                 width="stretch", column_config={
                     "Date": st.column_config.DateColumn(format="DD MMM YYYY")})


def _budget_section(budgets: list[dict]) -> None:
    """This month's budgets. The dashboard date filter does not apply."""
    st.subheader(f"Budget for {config.today():%B %Y}")
    alerts(budgets)
    overall = next((b for b in budgets if b["category"] is None), None)
    if overall:
        summary_cards(overall["amount_paise"], overall["spent_paise"])
    else:
        st.caption("No overall budget for this month. Set one on the Budget page.")


def render(path=None) -> None:
    """Draw the dashboard. The path is only passed in by tests."""
    path = path or config.DATABASE_PATH
    st.title("Dashboard")
    start, end = _date_filter()
    if start and end and start > end:
        st.error("'From date' must be on or before 'To date'.")
        return
    try:
        database.init_db(path)  # creates the table only if it is missing
        everything = database.list_expenses(path)
        shown = database.list_expenses(path, start_date=start, end_date=end)
        names = database.category_names(path)
        budgets = database.list_budgets(path, f"{config.today():%Y-%m}")
    except database.DatabaseError as error:
        st.error(str(error))
        return
    _cards(shown, everything)
    _budget_section(budgets)
    if not everything:
        st.info("No expenses yet. Add your first one on the Expenses page.")
        return
    if not shown:
        st.info("No expenses in these dates. Try 'Show all time'.")
        return
    left, right = st.columns([3, 2])
    with left:
        st.subheader("Monthly spending")
        _monthly_chart(shown)
    with right:
        st.subheader("Spending by category")
        _category_chart(shown)
        unused = sorted(set(names) - {item["category"] for item in shown})
        if unused:
            with st.expander(f"Categories with no spending ({len(unused)})"):
                st.text(", ".join(unused))
    st.subheader("Recent transactions")
    _recent_table(shown)
