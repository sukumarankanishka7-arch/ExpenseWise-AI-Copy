"""The Categories page: overview, search, add, edit and delete."""
from datetime import datetime

import streamlit as st

import config
import database
from utils.calculations import format_inr
from utils.category_rules import clean_category
from utils.validators import ValidationError

VIEWS = ("Browse", "Add", "Edit", "Delete")


def _flash(kind: str, message: str) -> None:
    st.session_state["cat_flash"] = (kind, message)


def _save(path, prefix: str, category_id: int | None) -> None:
    """Callback for both the add form (no ID) and the edit form."""
    state = st.session_state
    try:
        record = clean_category(*(state[f"{prefix}_{field}"] for field in
                                  ("name", "description", "type", "icon")))
        if category_id is None:
            if not database.add_category(path, record):
                _flash("error", "A category with this name already exists.")
                return
            state["cat_form_number"] += 1  # empty the add form
        else:
            database.update_category(path, category_id, record)
    except (ValidationError, database.DatabaseError) as error:
        _flash("error", str(error))
    else:
        _flash("success", "Category saved.")


def _ask(category_id: int) -> None:
    st.session_state["cat_pending"] = category_id


def _cancel() -> None:
    st.session_state.pop("cat_pending", None)


def _delete(path, category_id: int, move_to: str | None) -> None:
    try:
        moved = database.delete_category(path, category_id, move_to)
    except database.DatabaseError as error:
        _flash("error", str(error))
    else:
        _flash("success", f"Category deleted. Expenses moved: {moved}.")
    _cancel()


def _browse(categories: list[dict]) -> None:
    left, right = st.columns([2, 1])
    search = left.text_input("Search categories").strip().casefold()
    kind = right.selectbox("Type", ("All", *config.CATEGORY_TYPES))
    shown = [c for c in categories
             if search in f"{c['name']} {c['description']}".casefold()
             and kind in ("All", c["type"])]
    if not shown:
        st.info("No categories match.")
    for start in range(0, len(shown), 3):
        for column, item in zip(st.columns(3), shown[start:start + 3]):
            added = datetime.fromisoformat(item["created_at"]).astimezone(config.LOCAL_TIMEZONE)
            with column.container(border=True):
                st.text(f"{item['icon']}  {item['name']}")
                st.caption(f"{'System' if item['is_default'] else 'Custom'} · "
                           f"{item['type']} · added {added:%d %b %Y}")
                st.text(item["description"] or "No description")
                if item["type"] == "Expense":
                    st.caption(f"{item['expense_count']} expense(s) · "
                               f"{format_inr(item['total_paise'])}")


def _form(path, prefix: str, current: dict | None = None) -> None:
    current = current or {}
    system = bool(current.get("is_default"))
    with st.form(f"form_{prefix}"):
        st.text_input("Name", current.get("name", ""), disabled=system,
                      max_chars=config.MAX_CATEGORY_NAME_LENGTH, key=f"{prefix}_name")
        st.text_input("Description (optional)", current.get("description", ""),
                      max_chars=config.MAX_CATEGORY_DESCRIPTION_LENGTH,
                      key=f"{prefix}_description")
        left, right = st.columns(2)
        left.selectbox("Category type", config.CATEGORY_TYPES, disabled=system,
                       index=config.CATEGORY_TYPES.index(current.get("type", "Expense")),
                       key=f"{prefix}_type")
        right.text_input("Icon (emoji)", current.get("icon", config.DEFAULT_ICON),
                         max_chars=8, key=f"{prefix}_icon")
        st.form_submit_button("Save category", type="primary", on_click=_save,
                              args=(path, prefix, current.get("id")))


def _choose(categories: list[dict], label: str) -> dict:
    by_id = {c["id"]: c for c in categories}
    chosen = st.selectbox(label, list(by_id),
                          format_func=lambda i: f"{by_id[i]['icon']} {by_id[i]['name']}")
    return by_id[chosen]


def _delete_view(path, categories: list[dict]) -> None:
    custom = [c for c in categories if not c["is_default"]]
    if not custom:
        st.info("Only custom categories can be deleted, and there are none yet.")
        return
    chosen = _choose(custom, "Category to delete")
    move_to = None
    if chosen["expense_count"]:
        st.warning(f"{chosen['expense_count']} expense(s) use this category. "
                   "They will be moved, not deleted.")
        move_to = st.selectbox("Move expenses to", [
            c["name"] for c in categories
            if c["type"] == "Expense" and c["id"] != chosen["id"]],
            index=None, placeholder="Choose a category")
        if move_to is None:
            return
    if st.session_state.get("cat_pending") != chosen["id"]:
        st.button("Delete category", on_click=_ask, args=(chosen["id"],))
        return
    st.warning("Delete this category permanently? This cannot be undone.")
    yes, no = st.columns(2)
    yes.button("Yes, delete", type="primary", on_click=_delete,
               args=(path, chosen["id"], move_to))
    no.button("Cancel", on_click=_cancel)


def render(path=None) -> None:
    """Draw the Categories page. The path is only passed in by tests."""
    path = path or config.DATABASE_PATH
    st.title("Categories")
    number = st.session_state.setdefault("cat_form_number", 0)
    if "cat_flash" in st.session_state:
        kind, message = st.session_state.pop("cat_flash")
        getattr(st, kind)(message)
    try:
        database.init_db(path)
        categories = database.list_categories(path)
    except database.DatabaseError as error:
        st.error(str(error))
        return
    system = sum(c["is_default"] for c in categories)
    for column, (label, value) in zip(st.columns(3), (
            ("Total categories", len(categories)), ("System", system),
            ("Custom", len(categories) - system))):
        column.metric(label, value, border=True)
    view = st.radio("View", VIEWS, horizontal=True, key="cat_view",
                    label_visibility="collapsed")
    if view == "Browse":
        _browse(categories)
    elif view == "Add":
        _form(path, f"cat_add_{number}")
    elif view == "Edit":
        chosen = _choose(categories, "Category to edit")
        # The prefix includes the saved values, so the form reloads after a save.
        _form(path, f"cat_edit_{chosen['id']}_{chosen['name']}_{chosen['icon']}", chosen)
    else:
        _delete_view(path, categories)
