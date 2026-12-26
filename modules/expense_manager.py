"""The Expenses page: summary, filters, table, add, edit and delete."""
from datetime import date
from uuid import uuid4

import pandas as pd
import streamlit as st

import config
import database
from utils.calculations import format_inr, summarize
from utils.validators import ValidationError, clean_expense

ALL = "All"
VIEWS = ("All expenses", "Add", "Edit", "Delete")
FILTER_DEFAULTS = {"f_search": "", "f_category": ALL, "f_payment": ALL,
                   "f_from": None, "f_to": None}
FIELD_NAMES = ("description", "amount", "expense_date",
               "category", "payment_method", "notes")


def _flash(kind: str, message: str) -> None:
    """Keep a message so it survives the rerun after a button click."""
    st.session_state["flash"] = (kind, message)


def _read_form(path, prefix: str) -> dict:
    values = (st.session_state[f"{prefix}_{name}"] for name in FIELD_NAMES)
    return clean_expense(*values, categories=database.category_names(path))


# Callbacks run once per click, before the page is redrawn.
def _save_new(path, token: str) -> None:
    try:
        new_id = database.add_expense(path, _read_form(path, f"add_{token}"), token)
    except ValidationError as error:
        _flash("error", " ".join(error.messages))
    except database.DatabaseError as error:
        _flash("error", str(error))
    else:
        st.session_state["add_token"] = uuid4().hex  # gives a fresh, empty form
        if new_id is None:
            _flash("warning", "That expense was already saved.")
        else:
            _flash("success", f"Expense #{new_id} saved.")


def _save_edit(path, expense_id: int, prefix: str) -> None:
    try:
        found = database.update_expense(path, expense_id, _read_form(path, prefix))
    except ValidationError as error:
        _flash("error", " ".join(error.messages))
    except database.DatabaseError as error:
        _flash("error", str(error))
    else:
        if found:
            _flash("success", f"Expense #{expense_id} updated.")
        else:
            _flash("error", "That expense no longer exists.")


def _delete(path, expense_id: int) -> None:
    try:
        found = database.delete_expense(path, expense_id)
    except database.DatabaseError as error:
        _flash("error", str(error))
        return
    st.session_state.pop("pending_delete", None)
    if found:
        _flash("success", f"Expense #{expense_id} deleted.")
    else:
        _flash("error", "That expense no longer exists.")


def _ask_delete(expense_id: int) -> None:
    st.session_state["pending_delete"] = expense_id


def _cancel_delete() -> None:
    st.session_state.pop("pending_delete", None)


def _clear_filters() -> None:
    st.session_state.update(FILTER_DEFAULTS)


def _filters(categories: list[str]) -> dict | None:
    """Draw the filter controls. Return None if the date range is invalid."""
    with st.expander("Search and filter", expanded=True):
        first, second, third = st.columns([2, 1, 1])
        search = first.text_input("Search description", key="f_search")
        category = second.selectbox(
            "Category filter", (ALL, *categories), key="f_category")
        payment = third.selectbox(
            "Payment filter", (ALL, *config.PAYMENT_METHODS), key="f_payment")
        left, right = st.columns(2)
        limits = {"value": None, "min_value": config.EARLIEST_DATE,
                  "max_value": config.today(), "format": "DD/MM/YYYY"}
        start = left.date_input("From date", key="f_from", **limits)
        end = right.date_input("To date", key="f_to", **limits)
        st.button("Clear filters", on_click=_clear_filters)
    if start and end and start > end:
        st.error("'From date' must be on or before 'To date'.")
        return None
    return {"search": search, "start_date": start, "end_date": end,
            "category": None if category == ALL else category,
            "payment_method": None if payment == ALL else payment}


def _summary(expenses: list[dict]) -> None:
    totals = summarize(expenses)
    values = (("Expenses", str(totals["count"])),
              ("Total spent", format_inr(totals["total"])),
              ("Average", format_inr(totals["average"])),
              ("Highest", format_inr(totals["highest"])))
    for column, (label, value) in zip(st.columns(4), values):
        column.metric(label, value, border=True)


def _table(expenses: list[dict]) -> None:
    frame = pd.DataFrame(expenses)
    frame["expense_date"] = pd.to_datetime(frame["expense_date"])
    frame = frame[["id", "description", "amount_paise", "expense_date",
                   "category", "payment_method", "notes"]]
    frame.columns = ["ID", "Description", "Amount", "Date",
                     "Category", "Payment method", "Notes"]
    # The column stays numeric (sorts correctly) but displays as rupees.
    styled = frame.style.format({"Amount": format_inr})
    st.dataframe(styled, hide_index=True, width="stretch", column_config={
        "Date": st.column_config.DateColumn(format="DD MMM YYYY")})


def _fields(categories: list[str], prefix: str, current: dict | None = None) -> None:
    """Draw the inputs shared by the add and edit forms."""
    current = current or {}

    def position(options, name):
        value = current.get(name)
        return options.index(value) if value in options else 0

    st.text_input("Description", value=current.get("description", ""),
                  max_chars=config.MAX_DESCRIPTION_LENGTH,
                  placeholder="e.g. Lunch at college canteen",
                  key=f"{prefix}_description")
    left, right = st.columns(2)
    paise = current.get("amount_paise")
    left.number_input("Amount (₹)", value=paise / 100 if paise else None,
                      min_value=0.0, step=10.0, format="%.2f",
                      key=f"{prefix}_amount")
    saved = current.get("expense_date")
    right.date_input("Date", value=date.fromisoformat(saved) if saved else config.today(),
                     min_value=config.EARLIEST_DATE, max_value=config.today(),
                     format="DD/MM/YYYY", key=f"{prefix}_expense_date")
    left.selectbox("Category", categories,
                   index=position(categories, "category"),
                   key=f"{prefix}_category")
    right.selectbox("Payment method", config.PAYMENT_METHODS,
                    index=position(config.PAYMENT_METHODS, "payment_method"),
                    key=f"{prefix}_payment_method")
    st.text_area("Notes (optional)", value=current.get("notes", ""),
                 max_chars=config.MAX_NOTES_LENGTH, key=f"{prefix}_notes")


def _add_view(path) -> None:
    token = st.session_state.setdefault("add_token", uuid4().hex)
    with st.form(f"add_form_{token}"):
        _fields(database.category_names(path), f"add_{token}")
        st.form_submit_button("Save expense", type="primary",
                              on_click=_save_new, args=(path, token))


def _choose(expenses: list[dict], key: str) -> dict:
    by_id = {item["id"]: item for item in expenses}

    def label(expense_id):
        item = by_id[expense_id]
        return (f"#{expense_id} · {item['expense_date']} · {item['description']}"
                f" · {format_inr(item['amount_paise'])}")

    return by_id[st.selectbox("Select an expense", list(by_id), format_func=label, key=key)]


def _edit_view(path, expenses: list[dict]) -> None:
    chosen = _choose(expenses, "edit_choice")
    # A new key after each save makes the form reload the stored values.
    prefix = f"edit_{chosen['id']}_{chosen['updated_at']}"
    with st.form(f"form_{prefix}"):
        _fields(database.category_names(path), prefix, chosen)
        st.form_submit_button("Save changes", type="primary",
                              on_click=_save_edit, args=(path, chosen["id"], prefix))


def _delete_view(path, expenses: list[dict]) -> None:
    chosen = _choose(expenses, "delete_choice")
    with st.container(border=True):
        st.text(f"{chosen['description']}\n"
                f"{format_inr(chosen['amount_paise'])} on {chosen['expense_date']}\n"
                f"{chosen['category']}, {chosen['payment_method']}\n"
                f"Notes: {chosen['notes'] or 'none'}")
    if st.session_state.get("pending_delete") != chosen["id"]:
        st.button("Delete expense", on_click=_ask_delete, args=(chosen["id"],))
        return
    st.warning("Delete this expense permanently? This cannot be undone.")
    yes, no = st.columns(2)
    yes.button("Yes, delete", type="primary", on_click=_delete, args=(path, chosen["id"]))
    no.button("Cancel", on_click=_cancel_delete)


def render(path=config.DATABASE_PATH) -> None:
    """Draw the whole Expenses page for the given database."""
    st.title("Expenses")
    if "flash" in st.session_state:
        kind, message = st.session_state.pop("flash")
        getattr(st, kind)(message)
    try:
        database.init_db(path)
        everything = database.list_expenses(path)
        filters = _filters(database.category_names(path))
        if filters is None:
            shown = []
        else:
            shown = database.list_expenses(path, **filters)
    except database.DatabaseError as error:
        st.error(str(error))
        return
    _summary(shown)
    view = st.radio("View", VIEWS, horizontal=True, key="view",
                    label_visibility="collapsed")
    if view == "Add":
        _add_view(path)
    elif not everything:
        st.info("No expenses yet. Choose 'Add' to record your first one.")
    elif not shown:
        st.info("No expenses match these filters.")
    elif view == "All expenses":
        _table(shown)
    elif view == "Edit":
        _edit_view(path, shown)
    else:
        _delete_view(path, shown)
