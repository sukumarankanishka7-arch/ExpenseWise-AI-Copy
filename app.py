"""Entry point: page settings, styling and sidebar navigation."""
import streamlit as st

import config
from modules import (ai_insights, budget_manager, category_manager, dashboard,
                     expense_manager, reports)
from utils.helpers import load_css


def main() -> None:
    st.set_page_config(page_title=config.APP_NAME, layout="wide")
    load_css(config.STYLES_PATH)

    def page(module, title, url, icon, default=False):
        return st.Page(module.render, title=title, url_path=url,
                       icon=f":material/{icon}:", default=default)

    navigation = st.navigation({
        "Overview": [
            page(dashboard, "Dashboard", "dashboard", "dashboard", True),
            page(ai_insights, "AI insights", "insights", "insights"),
        ],
        "Manage": [
            page(expense_manager, "Expenses", "expenses", "receipt_long"),
            page(category_manager, "Categories", "categories", "category"),
            page(budget_manager, "Budget", "budget", "savings"),
        ],
        "Export": [page(reports, "Reports", "reports", "summarize")],
    })
    st.sidebar.caption(f"**{config.APP_NAME}** · Personal expense analyzer")
    navigation.run()


if __name__ == "__main__":
    main()
