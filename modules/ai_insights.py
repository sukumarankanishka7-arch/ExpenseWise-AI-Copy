"""The AI Insights page. It only reads data; calculations live in utils/insights.py."""
import calendar
import os

import pandas as pd
import plotly.express as px
import streamlit as st

import config
import database
from utils.analytics import monthly_totals
from utils.calculations import format_inr
from utils.insights import (analyse, find_anomalies, observations,
                            previous_month, recommendations)
from utils.llm import LLMError, generate_summary

SPECIAL = str.maketrans({c: "\\" + c for c in "\\`*_[]<>$#~"})


def _safe(text: str) -> str:
    """Stop user-typed names being read as Markdown."""
    return text.translate(SPECIAL)


def _setting(name: str) -> str:
    try:
        value = st.secrets.get(name, "")
    except FileNotFoundError:  # no secrets file is a normal situation
        value = ""
    return value or os.environ.get(name, "")


def _label(month: str) -> str:
    return f"{calendar.month_name[int(month[5:])]} {month[:4]}"


def _show(figure, title: str) -> None:
    st.subheader(title)
    figure.update_layout(height=360, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(figure, width="stretch")


def _charts(report: dict, expenses: list[dict]) -> None:
    month = report["month"]
    if report["categories"]:
        rows = [{"Category": c["name"], "Month": _label(m), "Rupees": c[key] / 100}
                for c in report["categories"]
                for key, m in (("previous", previous_month(month)), ("current", month))]
        _show(px.bar(pd.DataFrame(rows), x="Category", y="Rupees", color="Month",
                     barmode="group", color_discrete_sequence=["#8AA6AD", "#168F87"]),
              "Compared with last month")
    if report["count"]:
        data = pd.DataFrame([{"Category": c["name"], "Rupees": c["current"] / 100}
                             for c in report["categories"] if c["current"]])
        _show(px.pie(data, names="Category", values="Rupees", hole=0.6),
              "Category distribution")
    history = [e for e in expenses if e["expense_date"][:7] <= month]
    if not history:
        return
    trend = monthly_totals(history).tail(12)
    trend["Rupees"] = trend["amount_paise"] / 100
    figure = px.line(trend, x="label", y="Rupees", markers=True,
                     color_discrete_sequence=["#168F87"])
    figure.update_xaxes(title=None, type="category")
    _show(figure, "Spending trend")
    if report["budgets"]:
        data = pd.DataFrame([{"Budget": b["name"], "Used %": b["percent"],
                              "Status": b["level"]} for b in report["budgets"]])
        figure = px.bar(data, x="Used %", y="Budget", color="Status", orientation="h",
                        color_discrete_map={"ok": "#2E9E63", "near": "#E0A21A",
                                            "over": "#D2493F"})
        figure.add_vline(x=100, line_dash="dash")
        _show(figure, "Budget utilisation")
    flagged = {a["id"] for a in find_anomalies(history)}
    points = pd.DataFrame([{
        "Date": pd.Timestamp(e["expense_date"]), "Rupees": e["amount_paise"] / 100,
        "Category": e["category"],
        "Status": "Unusual" if e["id"] in flagged else "Typical"} for e in history])
    _show(px.scatter(points, x="Date", y="Rupees", color="Status", hover_data=["Category"],
                     color_discrete_map={"Typical": "#168F87", "Unusual": "#D2493F"}),
          "Unusual expense check")


def _ai_summary(facts: list[str]) -> None:
    st.subheader("AI-written summary (optional)")
    key, model = _setting("GEMINI_API_KEY"), _setting("GEMINI_MODEL")
    if not (key and model):
        st.caption("Not configured. Everything else on this page is calculated locally.")
        return
    st.caption("Sends the facts above (totals and category names, no descriptions "
               "or notes) to Google Gemini.")
    if st.button("Generate AI summary"):
        with st.spinner("Writing summary..."):
            try:
                text = generate_summary(facts, key, model)
            except LLMError as error:
                st.session_state.pop("ai_summary", None)
                st.error(str(error))
            else:
                st.session_state["ai_summary"] = (facts, text)
    saved = st.session_state.get("ai_summary")
    if saved and saved[0] == facts:  # never show text written for older data
        st.info(_safe(saved[1]))
        st.caption("Written by AI. Check it against the calculated figures.")


def render(path=None) -> None:
    """Draw the page. The path is only passed in by tests."""
    path = path or config.DATABASE_PATH
    st.title("AI insights")
    try:
        database.init_db(path)
        expenses = database.list_expenses(path)
        budgets = database.list_budgets(path)
    except database.DatabaseError as error:
        st.error(str(error))
        return
    if not expenses:
        st.info("No expenses yet. Add some on the Expenses page to see insights.")
        return
    today = config.today()
    months = sorted({e["expense_date"][:7] for e in expenses} | {f"{today:%Y-%m}"},
                    reverse=True)
    month = st.selectbox("Month", months, format_func=_label)
    # A click reruns the page, which reads the database again.
    if st.button("Refresh insights"):
        st.session_state.pop("ai_summary", None)
    report = analyse(expenses, budgets, month, today)
    change = report["change"]
    cards = (("Spent", format_inr(report["total"])),
             ("Change", "No comparison" if change is None else f"{change:+.0f}%"),
             ("Transactions", report["count"]),
             ("Average", format_inr(report["average"])))
    for column, (label, value) in zip(st.columns(4), cards):
        column.metric(label, value, border=True)
    if report["is_current"]:
        st.caption(f"Month so far, compared with days 1–{report['cutoff']} of last month.")
    if report["skipped_rows"]:
        st.warning(f"{report['skipped_rows']} unreadable record(s) were left out.")

    st.subheader("What the data shows (calculated)")
    facts = observations(report)
    for line in facts:
        st.markdown(f"- {_safe(line)}")
    for budget in report["budgets"]:
        text = (f"{_safe(budget['name'])}: {budget['percent']:.0f}% used, "
                f"{format_inr(budget['remaining'])} remaining.")
        if budget["level"] == "over":
            st.error(text)
        elif budget["level"] == "near":
            st.warning(text)

    st.subheader("Suggestions (rule-based)")
    for saw, try_this in recommendations(report) or [("Nothing stands out.", "")]:
        with st.container(border=True):
            st.markdown(f"**Observed:** {_safe(saw)}")
            if try_this:
                st.markdown(f"**You could:** {_safe(try_this)}")

    st.subheader("Expenses to review")
    for item in report["anomalies"]:
        st.warning(_safe(
            f"{item['expense_date']}: {item['description']} "
            f"({item['category']}) was {format_inr(item['amount_paise'])}; "
            f"your earlier average was {format_inr(item['typical'])}."))
    if not report["anomalies"]:
        st.caption(f"Nothing flagged. A category needs {config.ANOMALY_MIN_HISTORY} "
                   "earlier expenses before it can be checked.")
    st.subheader("Recurring expenses")
    for item in report["recurring"]:
        st.markdown(_safe(f"• {item['description']}: about {format_inr(item['typical'])}, "
                          f"seen in {item['months']} months"))
    if not report["recurring"]:
        st.caption("No pattern found yet. It needs 3 months of similar expenses.")
    _ai_summary(facts + [f"{b['name']} budget: {b['percent']:.0f}% used."
                         for b in report["budgets"]])
    _charts(report, expenses)
