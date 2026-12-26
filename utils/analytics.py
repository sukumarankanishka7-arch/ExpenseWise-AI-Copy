"""Pandas calculations for the dashboard. No Streamlit code, so easy to test.

Every function takes rows from database.list_expenses. Money is integer paise.
"""
from datetime import date

import pandas as pd


def monthly_totals(expenses: list[dict]) -> pd.DataFrame:
    """One row per month, oldest first. Months with no spending show 0."""
    if not expenses:
        return pd.DataFrame(columns=["month", "label", "amount_paise"])
    frame = pd.DataFrame(expenses)
    frame["month"] = pd.to_datetime(frame["expense_date"]).dt.to_period("M")
    totals = frame.groupby("month")["amount_paise"].sum()
    every_month = pd.period_range(totals.index.min(), totals.index.max(), freq="M")
    result = totals.reindex(every_month, fill_value=0).rename_axis("month").reset_index()
    result["label"] = result["month"].dt.strftime("%b %Y")
    return result[["month", "label", "amount_paise"]]


def category_totals(expenses: list[dict]) -> pd.DataFrame:
    """Total and percentage share per category, largest first."""
    if not expenses:
        return pd.DataFrame(columns=["category", "amount_paise", "percent"])
    totals = (pd.DataFrame(expenses)
              .groupby("category", as_index=False)["amount_paise"].sum()
              .sort_values("amount_paise", ascending=False, ignore_index=True))
    totals["percent"] = totals["amount_paise"] / totals["amount_paise"].sum() * 100
    return totals


def month_spending(expenses: list[dict], day: date) -> int:
    """Total for the calendar month that contains the given day."""
    month = day.strftime("%Y-%m")
    return sum(item["amount_paise"] for item in expenses
               if item["expense_date"].startswith(month))


def recent_expenses(expenses: list[dict], limit: int = 10) -> list[dict]:
    """Latest by expense date; same-day entries newest first."""
    return sorted(expenses, key=lambda item: (item["expense_date"], item["id"]),
                  reverse=True)[:limit]
