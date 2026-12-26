"""Database, validation and calculation tests. Each uses a temporary folder."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import config
import database
from utils.calculations import format_inr, summarize
from utils.validators import ValidationError, clean_expense


def record(**changes) -> dict:
    data = {"description": "Test lunch", "amount": "120.50",
            "expense_date": date(2026, 3, 10), "category": "Food",
            "payment_method": "UPI", "notes": ""}
    data.update(changes)
    return clean_expense(**data)


class ExpenseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "data" / "test.db"
        database.init_db(self.path)

    def test_initialization_creates_file_and_keeps_data(self):
        database.add_expense(self.path, record())
        database.init_db(self.path)
        self.assertTrue(self.path.exists())
        self.assertEqual(len(database.list_expenses(self.path)), 1)

    def test_add_and_view_after_reopening(self):
        new_id = database.add_expense(self.path, record())
        # Every call opens a new connection, so this reads from disk.
        row = database.list_expenses(self.path)[0]
        self.assertEqual((row["id"], row["amount_paise"]), (new_id, 12050))

    def test_invalid_amounts(self):
        for amount in (0, -5, None, "abc", "nan", "inf", "1.005", 10**12):
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                record(amount=amount)

    def test_invalid_text_date_and_choices(self):
        bad = ({"description": "   "}, {"expense_date": None},
               {"expense_date": config.today() + timedelta(days=1)},
               {"category": "Pets"}, {"payment_method": "Barter"})
        for change in bad:
            with self.subTest(change=change), self.assertRaises(ValidationError):
                record(**change)

    def test_duplicate_submission_is_ignored(self):
        self.assertIsNotNone(database.add_expense(self.path, record(), "abc"))
        self.assertIsNone(database.add_expense(self.path, record(), "abc"))
        self.assertEqual(len(database.list_expenses(self.path)), 1)

    def test_edit_changes_only_the_chosen_row(self):
        first = database.add_expense(self.path, record())
        second = database.add_expense(self.path, record())
        self.assertTrue(database.update_expense(self.path, first, record(description="New")))
        names = {r["id"]: r["description"] for r in database.list_expenses(self.path)}
        self.assertEqual(names, {first: "New", second: "Test lunch"})
        self.assertFalse(database.update_expense(self.path, 999, record()))

    def test_delete_and_ids_not_reused(self):
        first = database.add_expense(self.path, record())
        self.assertTrue(database.delete_expense(self.path, first))
        self.assertFalse(database.delete_expense(self.path, first))
        self.assertGreater(database.add_expense(self.path, record()), first)

    def test_filters_combine_and_sort_newest_first(self):
        database.add_expense(self.path, record())
        database.add_expense(self.path, record(
            description="Bus pass", category="Transportation",
            payment_method="Cash", expense_date=date(2026, 4, 1)))
        rows = database.list_expenses(self.path)
        self.assertEqual(rows[0]["description"], "Bus pass")
        found = database.list_expenses(
            self.path, search="BUS", category="Transportation", payment_method="Cash",
            start_date=date(2026, 4, 1), end_date=date(2026, 4, 1))
        self.assertEqual(len(found), 1)
        self.assertEqual(database.list_expenses(self.path, search="bus", category="Food"), [])
        self.assertEqual(database.list_expenses(self.path, search="%"), [])

    def test_sql_text_is_stored_as_plain_text(self):
        text = "x'); DROP TABLE expenses;--"
        database.add_expense(self.path, record(description=text))
        self.assertEqual(database.list_expenses(self.path)[0]["description"], text)

    def test_demo_and_real_databases_stay_separate(self):
        real = self.folder / config.DATABASE_PATH.name
        demo = self.folder / config.DEMO_DATABASE_PATH.name
        database.init_db(real)
        database.init_db(demo)
        database.add_expense(demo, record())
        self.assertEqual(database.list_expenses(real), [])

    def test_unusable_path_raises_database_error(self):
        with self.assertRaises(database.DatabaseError):
            database.init_db(self.folder)

    def test_summary_and_rupee_format(self):
        rows = [{"amount_paise": 100}, {"amount_paise": 201}]
        self.assertEqual(summarize(rows),
                         {"count": 2, "total": 301, "average": 151, "highest": 201})
        self.assertEqual(summarize([])["average"], 0)
        self.assertEqual(format_inr(12345650), "₹1,23,456.50")
        self.assertEqual(format_inr(5), "₹0.05")


if __name__ == "__main__":
    unittest.main()
