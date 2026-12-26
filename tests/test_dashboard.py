"""Dashboard calculations and page integration, using temporary databases."""
import tempfile
import unittest
from datetime import date, timedelta
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import config
import database
from utils.analytics import (category_totals, month_spending, monthly_totals,
                             recent_expenses)
from utils.calculations import summarize


def record(amount_paise, day, category="Food", description="Test"):
    return {"description": description, "amount_paise": amount_paise,
            "expense_date": day, "category": category,
            "payment_method": "UPI", "notes": ""}


class DashboardTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "dashboard.db"
        database.init_db(self.path)

    def add(self, *records):
        for item in records:
            database.add_expense(self.path, item)

    def rows(self, **filters):
        return database.list_expenses(self.path, **filters)


class CalculationTests(DashboardTestCase):
    def setUp(self):
        super().setUp()
        self.add(record(10000, "2025-12-31"),
                 record(20000, "2026-02-01", "Travel"),
                 record(30050, "2026-02-28"))

    def test_total_and_average(self):
        totals = summarize(self.rows())
        self.assertEqual((totals["total"], totals["count"], totals["average"]),
                         (60050, 3, 20017))

    def test_monthly_totals_fill_gaps_across_years(self):
        data = monthly_totals(self.rows())
        self.assertEqual(data["label"].tolist(), ["Dec 2025", "Jan 2026", "Feb 2026"])
        self.assertEqual(data["amount_paise"].tolist(), [10000, 0, 50050])

    def test_this_month(self):
        self.assertEqual(month_spending(self.rows(), date(2026, 2, 15)), 50050)
        self.assertEqual(month_spending(self.rows(), date(2025, 2, 15)), 0)

    def test_category_totals_and_percentages(self):
        data = category_totals(self.rows())
        self.assertEqual(data["category"].tolist(), ["Food", "Travel"])
        self.assertEqual(data["amount_paise"].tolist(), [40050, 20000])
        self.assertAlmostEqual(data["percent"].sum(), 100)

    def test_date_filter_includes_both_ends(self):
        found = self.rows(start_date=date(2026, 2, 1), end_date=date(2026, 2, 28))
        self.assertEqual(summarize(found)["total"], 50050)

    def test_recent_order_and_limit(self):
        self.add(record(1, "2026-02-28", description="Same day, added later"))
        latest = recent_expenses(list(reversed(self.rows())), limit=2)
        self.assertEqual([r["amount_paise"] for r in latest], [1, 30050])


class EmptyDatabaseTests(DashboardTestCase):
    def test_empty_results(self):
        rows = self.rows()
        self.assertEqual(summarize(rows)["total"], 0)
        self.assertTrue(monthly_totals(rows).empty)
        self.assertTrue(category_totals(rows).empty)
        self.assertEqual(recent_expenses(rows), [])
        self.assertEqual(month_spending(rows, date(2026, 1, 1)), 0)


@unittest.skipUnless(find_spec("streamlit") and find_spec("plotly"),
                     "Streamlit and Plotly are not installed")
class DashboardPageTests(DashboardTestCase):
    def open_app(self):
        """Run the real app.py against the temporary database."""
        from streamlit.testing.v1 import AppTest

        patcher = patch.object(config, "DATABASE_PATH", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        app = AppTest.from_file(str(config.BASE_DIR / "app.py"), default_timeout=30)
        return app.run()

    def test_empty_database(self):
        app = self.open_app()
        self.assertFalse(app.exception)
        self.assertIn("No expenses yet", app.info[0].value)

    def test_cards_charts_filter_and_read_only(self):
        today = config.today()
        self.add(record(12500, today.isoformat()),
                 record(7500, (today - timedelta(days=60)).isoformat()))
        before = self.rows()
        app = self.open_app()
        self.assertEqual(app.metric[0].value, "₹200.00")
        self.assertEqual(len(app.get("plotly_chart")), 2)
        self.assertEqual(len(app.dataframe), 1)
        next(d for d in app.date_input if d.label == "From date").set_value(today)
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "₹125.00")
        self.assertEqual(app.metric[2].value, "1")
        self.assertEqual(self.rows(), before)


if __name__ == "__main__":
    unittest.main()
