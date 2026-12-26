"""The Budget page: monthly summary, progress, add, edit and delete."""
import calendar

import pandas as pd
import streamlit as st

import config
import database
from modules.budget_widgets import alerts, budget_title, progress_bar, summary_cards
from utils.budget_rules import budget_status, clean_budget
from utils.calculations import format_inr
from utils.validators import ValidationError

VIEWS = ("Budgets", "Add", "Edit", "Delete")
MONTHS = list(range(1, 13))


def _flash(kind: str, message: str) -> None:
    st.session_state["budget_flash"] = (kind, message)


def _save(path, prefix: str, budget_id: int | None) -> None:
    state = st.session_state
    try:
        record = clean_budget(*(state[f"{prefix}_{field}"] for field in
                                ("category", "month", "year", "amount")))
        if budget_id is None:
            saved = database.add_budget(path, record)
        else:
            saved = database.update_budget(path, budget_id, record)
    except (ValidationError, database.DatabaseError) as error:
        _flash("error", str(error))
        return
    if not saved:
        _flash("error", "A budget for this category and month already exists.")
        return
    if budget_id is None:
        state["budget_form_number"] += 1  # empty the add form
    _flash("success", "Budget saved.")


def _ask(budget_id: int) -> None:
    st.session_state["budget_pending"] = budget_id


def _cancel() -> None:
    st.session_state.pop("budget_pending", None)


def _delete(path, budget_id: int) -> None:
    try:
        found = database.delete_budget(path, budget_id)
    except database.DatabaseError as error:
        _flash("error", str(error))
    else:
        _flash("success" if found else "error",
               "Budget deleted." if found else "That budget no longer exists.")
    _cancel()


def _month_name(month: str) -> str:
    return f"{calendar.month_name[int(month[5:])]} {month[:4]}"


def _years() -> list[int]:
    return list(range(config.EARLIEST_DATE.year,
                      config.today().year + config.BUDGET_YEARS_AHEAD + 1))


def _period(prefix: str, month: str) -> None:
    """Month and year boxes, starting at the given 'YYYY-MM'."""
    left, right = st.columns(2)
    left.selectbox("Month", MONTHS, index=int(month[5:]) - 1, key=f"{prefix}_month",
                   format_func=lambda m: calendar.month_name[m])
    years = _years()
    right.selectbox("Year", years, index=years.index(int(month[:4])), key=f"{prefix}_year")


def _form(path, categories: list[dict], prefix: str, month: str,
          current: dict | None = None) -> None:
    names = {c["id"]: c["name"] for c in categories if c["type"] == "Expense"}
    options = [None, *names]
    current = current or {}
    with st.form(f"form_{prefix}"):
        st.selectbox("Budget for", options,
                     index=options.index(current.get("category_id")),
                     format_func=lambda i: names.get(i, "Overall (all spending)"),
                     key=f"{prefix}_category")
        _period(prefix, current.get("month", month))
        paise = current.get("amount_paise")
        st.number_input("Budget amount (₹)", value=paise / 100 if paise else None,
                        min_value=0.0, step=500.0, format="%.2f", key=f"{prefix}_amount")
        st.form_submit_button("Save budget", type="primary", on_click=_save,
                              args=(path, prefix, current.get("id")))


def _overview(path, month: str, budgets: list[dict]) -> None:
    overall = next((b for b in budgets if b["category"] is None), None)
    by_category = [b for b in budgets if b["category"] is not None]
    st.subheader(f"{_month_name(month)} summary")
    if overall:
        summary_cards(overall["amount_paise"], overall["spent_paise"])
        planned = sum(b["amount_paise"] for b in by_category)
        if planned > overall["amount_paise"]:
            st.info(f"Category budgets add up to {format_inr(planned)}, "
                    "which is more than the overall budget.")
    else:
        spent = sum(e["amount_paise"] for e in database.list_expenses(path)
                    if e["expense_date"].startswith(month))
        st.info(f"No overall budget for this month. Spent so far: {format_inr(spent)}.")
    for budget in by_category:
        status = budget_status(budget["amount_paise"], budget["spent_paise"])
        with st.container(border=True):
            st.text(budget_title(budget))
            left, middle, right = st.columns(3)
            left.caption(f"Budget {format_inr(budget['amount_paise'])}")
            middle.caption(f"Spent {format_inr(budget['spent_paise'])}")
            right.caption(f"Remaining {format_inr(status['remaining'])}")
            progress_bar(status)


def _all_table(budgets: list[dict]) -> None:
    rows = []
    for b in budgets:
        status = budget_status(b["amount_paise"], b["spent_paise"])
        rows.append({"Month": _month_name(b["month"]), "Budget for": budget_title(b),
                     "Budget": format_inr(b["amount_paise"]),
                     "Spent": format_inr(b["spent_paise"]),
                     "Remaining": format_inr(status["remaining"]),
                     "Used": f"{status['percent']:.1f}%"})
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.info("No budgets yet. Choose 'Add' to create one.")


def render(path=None) -> None:
    """Draw the Budget page. The path is only passed in by tests."""
    path = path or config.DATABASE_PATH
    st.title("Budget")
    number = st.session_state.setdefault("budget_form_number", 0)
    if "budget_flash" in st.session_state:
        kind, message = st.session_state.pop("budget_flash")
        getattr(st, kind)(message)
    try:
        database.init_db(path)
        _period("view", f"{config.today():%Y-%m}")
        month = f"{st.session_state['view_year']}-{st.session_state['view_month']:02d}"
        budgets = database.list_budgets(path, month)
        categories = database.list_categories(path)
        alerts(budgets)
        view = st.radio("View", VIEWS, horizontal=True, key="budget_view",
                        label_visibility="collapsed")
        if view == "Budgets":
            _overview(path, month, budgets)
            with st.expander("All budgets, every month"):
                _all_table(database.list_budgets(path))
        elif view == "Add":
            _form(path, categories, f"budget_add_{number}_{month}", month)
        elif not budgets:
            st.info("No budgets for this month.")
        else:
            by_id = {b["id"]: b for b in budgets}
            chosen = by_id[st.selectbox(
                "Select a budget", list(by_id),
                format_func=lambda i: f"{budget_title(by_id[i])} · "
                                      f"{format_inr(by_id[i]['amount_paise'])}")]
            if view == "Edit":
                _form(path, categories,
                      f"budget_edit_{chosen['id']}_{chosen['updated_at']}", month, chosen)
            elif st.session_state.get("budget_pending") != chosen["id"]:
                st.button("Delete budget", on_click=_ask, args=(chosen["id"],))
            else:
                st.warning("Delete this budget? Your expenses are not affected.")
                yes, no = st.columns(2)
                yes.button("Yes, delete", type="primary", on_click=_delete,
                           args=(path, chosen["id"]))
                no.button("Cancel", on_click=_cancel)
    except database.DatabaseError as error:
        st.error(str(error))
