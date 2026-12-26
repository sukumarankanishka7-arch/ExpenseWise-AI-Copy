"""Budget display pieces shared by the Budget page and the Dashboard."""
import streamlit as st

from utils.budget_rules import budget_status
from utils.calculations import format_inr

LABELS = {"ok": "Within budget", "near": "Near the limit", "over": "Over budget"}


def budget_title(budget: dict) -> str:
    return budget["category"] or "Overall monthly budget"


def progress_bar(status: dict) -> None:
    """Green, yellow or red bar. Only numbers go into the HTML."""
    width = min(status["percent"], 100)
    st.html(f'<div class="budget-track" role="progressbar" aria-valuenow="{width}">'
            f'<div class="budget-fill {status["level"]}" style="width:{width}%">'
            '</div></div>')
    st.caption(f"{LABELS[status['level']]} · {status['percent']:.1f}% used")


def summary_cards(budget_paise: int, spent_paise: int) -> None:
    status = budget_status(budget_paise, spent_paise)
    cards = (("Monthly budget", format_inr(budget_paise)),
             ("Spent", format_inr(spent_paise)),
             ("Remaining" if status["remaining"] >= 0 else "Over by",
              format_inr(abs(status["remaining"]))),
             ("Used", f"{status['percent']:.1f}%"))
    for column, (label, value) in zip(st.columns(4), cards):
        column.metric(label, value, border=True)
    progress_bar(status)


def alerts(budgets: list[dict]) -> None:
    """Each budget appears in at most one message: near OR over."""
    names = {"near": [], "over": []}
    for budget in budgets:
        level = budget_status(budget["amount_paise"], budget["spent_paise"])["level"]
        if level in names:
            names[level].append(budget_title(budget))
    # Category names are typed by the user, so escape Markdown characters.
    safe = str.maketrans({c: "\\" + c for c in "\\`*_[]<>$#"})
    if names["over"]:
        st.error("Budget exceeded: " + ", ".join(names["over"]).translate(safe))
    if names["near"]:
        st.warning("Nearly used up: " + ", ".join(names["near"]).translate(safe))
