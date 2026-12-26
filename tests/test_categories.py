"""Category rules, database safety and integration, using temporary databases."""
import sqlite3
import tempfile
import unittest
from datetime import date
from importlib.util import find_spec
from pathlib import Path

import config
import database
from utils.analytics import category_totals
from utils.category_rules import clean_category
from utils.validators import ValidationError, clean_expense


def page(path):
    from modules.category_manager import render
    render(path)


class CategoryTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "categories.db"
        database.init_db(self.path)

    def category(self, name):
        return next(c for c in database.list_categories(self.path) if c["name"] == name)

    def add(self, name="Pets", kind="Expense"):
        record = clean_category(name, "", kind, "🐶")
        self.assertTrue(database.add_category(self.path, record))
        return self.category(record["name"])["id"]

    def spend(self, category):
        record = clean_expense("Test", "50", date(2026, 3, 1), category, "UPI",
                               categories=database.category_names(self.path))
        return database.add_expense(self.path, record)


class CategoryTests(CategoryTestCase):
    def test_defaults_are_not_duplicated_on_restart(self):
        database.init_db(self.path)
        rows = database.list_categories(self.path)
        self.assertEqual(len(rows), len(config.SYSTEM_CATEGORIES))
        self.assertTrue(all(c["is_default"] for c in rows))

    def test_create_persists_with_clean_name(self):
        self.add("  Pet   Care ")
        row = self.category("Pet Care")
        self.assertEqual((row["icon"], row["is_default"]), ("🐶", 0))
        self.assertTrue(row["created_at"])

    def test_duplicates_ignore_case_and_spaces(self):
        record = clean_category("  fOOd ")
        self.assertFalse(database.add_category(self.path, record))
        other = self.add()
        with self.assertRaises(database.DatabaseError):
            database.update_category(self.path, other, record)

    def test_invalid_input(self):
        for args in (("   ",), ("All",), ("x" * 41,), ("Pets", "", "Saving")):
            with self.subTest(args=args), self.assertRaises(ValidationError):
                clean_category(*args)

    def test_rename_keeps_expenses_and_dashboard_in_step(self):
        category_id = self.add()
        self.spend("Pets")
        database.update_category(self.path, category_id, clean_category("Animals"))
        rows = database.list_expenses(self.path)
        self.assertEqual(rows[0]["category"], "Animals")
        self.assertEqual(category_totals(rows)["category"].tolist(), ["Animals"])
        self.assertEqual(self.category("Animals")["total_paise"], 5000)

    def test_system_category_is_protected(self):
        food = self.category("Food")["id"]
        with self.assertRaises(database.DatabaseError):
            database.delete_category(self.path, food)
        with self.assertRaises(database.DatabaseError):
            database.update_category(self.path, food, clean_category("Meals"))

    def test_delete_unused(self):
        self.assertEqual(database.delete_category(self.path, self.add()), 0)
        self.assertNotIn("Pets", database.category_names(self.path))

    def test_used_category_needs_reassignment(self):
        category_id = self.add()
        self.spend("Pets")
        for target in (None, "Pets", "Nowhere"):
            with self.subTest(target=target), self.assertRaises(database.DatabaseError):
                database.delete_category(self.path, category_id, target)
        self.assertEqual(database.list_expenses(self.path)[0]["category"], "Pets")
        self.assertEqual(database.delete_category(self.path, category_id, "Others"), 1)
        self.assertEqual(database.list_expenses(self.path)[0]["category"], "Others")

    def test_expenses_reject_unknown_and_income_categories(self):
        self.add("Salary", "Income")
        self.assertNotIn("Salary", database.category_names(self.path))
        record = clean_expense("Test", "1", date(2026, 3, 1), "Food", "UPI")
        for name in ("Salary", "Nowhere"):
            with self.subTest(name=name), self.assertRaises(database.DatabaseError):
                database.add_expense(self.path, {**record, "category": name})

    def test_phase3_database_upgrades_without_changing_expenses(self):
        old = self.path.with_name("old.db")
        connection = sqlite3.connect(old)
        with connection:
            connection.execute(database.SCHEMA)
            connection.execute(
                "INSERT INTO expenses (description, amount_paise, expense_date,"
                " category, payment_method, created_at, updated_at)"
                " VALUES ('Old', 100, '2026-01-01', 'Legacy', 'Cash', 'x', 'x')")
        connection.close()
        before = database.list_expenses(old)
        database.init_db(old)
        self.assertEqual(database.list_expenses(old), before)
        self.assertIn("Legacy", database.category_names(old))


@unittest.skipUnless(find_spec("streamlit"), "Streamlit is not installed")
class CategoryPageTests(CategoryTestCase):
    def test_add_and_delete_through_the_page(self):
        from streamlit.testing.v1 import AppTest

        def button(label):
            return next(b for b in app.button if b.label == label)

        app = AppTest.from_function(page, args=(self.path,), default_timeout=30).run()
        app.radio[0].set_value("Add").run()
        next(t for t in app.text_input if t.label == "Name").input("Pets")
        button("Save category").click().run()
        self.assertIn("Pets", database.category_names(self.path))
        app.radio[0].set_value("Delete").run()
        button("Delete category").click().run()
        button("Yes, delete").click().run()
        self.assertNotIn("Pets", database.category_names(self.path))
        self.assertFalse(app.exception)


if __name__ == "__main__":
    unittest.main()
