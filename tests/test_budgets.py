"""Budget rules, database behaviour and page integration."""
import tempfile
import unittest
from datetime import date
from importlib.util import find_spec
from pathlib import Path

import config
import database
from utils.budget_rules import budget_status, clean_budget
from utils.category_rules import clean_category
from utils.validators import ValidationError, clean_expense


def page(path):
    from modules.budget_manager import render
    render(path)


class BudgetTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "budgets.db"
        database.init_db(self.path)

    def category_id(self, name):
        return next(c["id"] for c in database.list_categories(self.path)
                    if c["name"] == name)

    def budget(self, amount="1000", category=None, month=3):
        key = self.category_id(category) if category else None
        return clean_budget(key, month, 2026, amount)

    def spend(self, amount, category="Food", day=date(2026, 3, 5)):
        database.add_expense(self.path, clean_expense(
            "Test", amount, day, category, "UPI",
            categories=database.category_names(self.path)))


class BudgetTests(BudgetTestCase):
    def test_create_and_reject_duplicates(self):
        for category in (None, "Food"):
            self.assertTrue(database.add_budget(self.path, self.budget(category=category)))
            self.assertFalse(database.add_budget(self.path, self.budget(category=category)))
        self.assertTrue(database.add_budget(self.path, self.budget(month=4)))
        self.assertEqual(len(database.list_budgets(self.path)), 3)

    def test_edit_and_delete(self):
        database.add_budget(self.path, self.budget())
        database.add_budget(self.path, self.budget(month=4))
        april, march = database.list_budgets(self.path)
        self.assertTrue(database.update_budget(self.path, march["id"], self.budget("2500")))
        self.assertEqual(database.list_budgets(self.path, "2026-03")[0]["amount_paise"], 250000)
        self.assertFalse(database.update_budget(self.path, april["id"], self.budget()))
        self.assertTrue(database.delete_budget(self.path, march["id"]))
        self.assertFalse(database.delete_budget(self.path, march["id"]))

    def test_invalid_values(self):
        for args in ((None, 3, 2026, 0), (None, 13, 2026, 10),
                     (None, 3, 1990, 10), (None, 3, 2026, None)):
            with self.subTest(args=args), self.assertRaises(ValidationError):
                clean_budget(*args)

    def test_calculations_and_alert_boundaries(self):
        cases = ((7999, "ok"), (8000, "near"), (10000, "near"), (10001, "over"))
        for spent, level in cases:
            with self.subTest(spent=spent):
                status = budget_status(10000, spent)
                self.assertEqual((status["level"], status["remaining"]),
                                 (level, 10000 - spent))
        self.assertEqual(budget_status(10000, 7999)["percent"], 79.9)

    def test_spending_uses_matching_month_and_category(self):
        database.add_budget(self.path, self.budget())
        database.add_budget(self.path, self.budget(category="Food"))
        self.spend("100")
        self.spend("50", "Travel")
        self.spend("999", day=date(2026, 2, 28))
        overall, food = database.list_budgets(self.path, "2026-03")
        self.assertEqual((overall["spent_paise"], food["spent_paise"]), (15000, 10000))

    def test_custom_category_rename_and_protection(self):
        database.add_category(self.path, clean_category("Pets"))
        database.add_budget(self.path, self.budget(category="Pets"))
        self.spend("20", "Pets")
        key = self.category_id("Pets")
        database.update_category(self.path, key, clean_category("Animals"))
        row = database.list_budgets(self.path)[0]
        self.assertEqual((row["category"], row["spent_paise"]), ("Animals", 2000))
        with self.assertRaises(database.DatabaseError):
            database.delete_category(self.path, key, "Others")
        with self.assertRaises(database.DatabaseError):
            database.update_category(
                self.path, key, clean_category("Animals", "", "Income"))
        self.assertEqual(database.list_expenses(self.path)[0]["category"], "Animals")

    def test_migration_from_phase4_keeps_records(self):
        self.spend("10")
        with database._connect(self.path) as db:
            db.execute("DROP TABLE budgets")  # now it looks like Phase 4
        expenses = database.list_expenses(self.path)
        categories = database.list_categories(self.path)
        database.init_db(self.path)
        self.assertEqual(database.list_expenses(self.path), expenses)
        self.assertEqual(database.list_categories(self.path), categories)
        self.assertEqual(database.list_budgets(self.path), [])


@unittest.skipUnless(find_spec("streamlit") and find_spec("plotly"),
                     "Streamlit and Plotly are not installed")
class BudgetPageTests(BudgetTestCase):
    def test_add_and_delete_through_the_page(self):
        from streamlit.testing.v1 import AppTest

        def button(label):
            return next(b for b in app.button if b.label == label)

        app = AppTest.from_function(page, args=(self.path,), default_timeout=30).run()
        app.radio[0].set_value("Add").run()
        app.number_input[0].set_value(500.0)
        button("Save budget").click().run()
        self.assertEqual(database.list_budgets(self.path)[0]["amount_paise"], 50000)
        app.radio[0].set_value("Delete").run()
        button("Delete budget").click().run()
        button("Yes, delete").click().run()
        self.assertEqual(database.list_budgets(self.path), [])
        self.assertFalse(app.exception)

    def test_dashboard_shows_budget_alert(self):
        from streamlit.testing.v1 import AppTest

        def dashboard(path):
            from modules.dashboard import render
            render(path)

        today = config.today()
        database.add_budget(self.path, clean_budget(None, today.month, today.year, "100"))
        self.spend("150", day=today)
        app = AppTest.from_function(dashboard, args=(self.path,), default_timeout=30).run()
        self.assertFalse(app.exception)
        self.assertIn("exceeded", app.error[0].value)
        self.assertIn("Monthly budget", [m.label for m in app.metric])


if __name__ == "__main__":
    unittest.main()
