"""Settings shared by the whole app. Change values here, not inside pages."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

APP_NAME = "ExpenseWise AI"
CURRENCY_SYMBOL = "₹"

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATABASE_PATH = DATA_DIR / "expensewise.db"
# Demo data lives in its own file, so it can never mix with real records.
DEMO_DATABASE_PATH = DATA_DIR / "expensewise_demo.db"
STYLES_PATH = BASE_DIR / "assets" / "styles.css"

DEFAULT_CATEGORIES = (
    "Food", "Transportation", "Shopping", "Education", "Entertainment",
    "Healthcare", "Bills", "Travel", "Personal Care", "Others",
)
PAYMENT_METHODS = ("UPI", "Cash", "Debit card", "Credit card", "Bank transfer", "Other")

# Budget warnings, as percentages of the monthly budget.
BUDGET_WARNING_PERCENT = 70
BUDGET_CRITICAL_PERCENT = 90
BUDGET_EXCEEDED_PERCENT = 100

# India Standard Time, so "today" is right even on servers running in UTC.
LOCAL_TIMEZONE = timezone(timedelta(hours=5, minutes=30))
EARLIEST_DATE = date(2000, 1, 1)
MAX_AMOUNT_RUPEES = 100_000_000
MAX_DESCRIPTION_LENGTH = 100
MAX_NOTES_LENGTH = 500


def today() -> date:
    return datetime.now(LOCAL_TIMEZONE).date()

# Categories created by the app. DEFAULT_CATEGORIES is kept as it was.
EXTRA_SYSTEM_CATEGORIES = ("Rent", "Groceries")
SYSTEM_CATEGORIES = DEFAULT_CATEGORIES + EXTRA_SYSTEM_CATEGORIES
CATEGORY_TYPES = ("Expense", "Income")
CATEGORY_ICONS = {
    "Food": "🍽️", "Transportation": "🚌", "Shopping": "🛍️", "Education": "🎓",
    "Entertainment": "🎬", "Healthcare": "🩺", "Bills": "🧾", "Travel": "✈️",
    "Personal Care": "🧴", "Others": "📦", "Rent": "🏠", "Groceries": "🛒",
}
DEFAULT_ICON = "🏷️"
MAX_CATEGORY_NAME_LENGTH = 40
MAX_CATEGORY_DESCRIPTION_LENGTH = 200

# Budgets: alert once spending reaches this percentage.
BUDGET_ALERT_PERCENT = 80
BUDGET_YEARS_AHEAD = 5

# Insights thresholds. Change these to make the analysis stricter or looser.
ANOMALY_MIN_HISTORY = 8      # earlier expenses needed in the same category
ANOMALY_Z_SCORE = 2.5
ANOMALY_MIN_RATIO = 1.5      # must also be 1.5 times the usual amount
INCREASE_PERCENT = 30        # "large increase" needs this percentage
INCREASE_MIN_PAISE = 50_000  # and at least ₹500
RECURRING_MIN_MONTHS = 3
LARGE_SHARE_PERCENT = 40
