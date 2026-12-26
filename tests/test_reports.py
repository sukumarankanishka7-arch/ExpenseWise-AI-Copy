"""Reports, exports, backup and restore, using temporary data only."""
import csv
import io
import tempfile
import unittest
from datetime import date
from importlib.util import find_spec
from pathlib import Path

from openpyxl import load_workbook

import database
from utils.budget_rules import clean_budget
from utils.reports import build_report, excel_report, expenses_csv


def page(module_name, path):
    from importlib import import_module
    import_module(f"modules.{module_name}").render(path)


class ReportTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "reports.db"
        database.init_db(self.path)

    def add(self, paise=12345, day="2026-03-10", text="Lunch", category="Food"):
        database.add_expense(self.path, {
            "description": text, "amount_paise": paise, "expense_date": day,
            "category": category, "payment_method": "UPI", "notes": ""})

    def report(self, start=date(2026, 3, 1), end=date(2026, 3, 31), categories=None):
        return build_report(database.list_expenses(self.path),
                            database.list_budgets(self.path), start, end, categories)


class ReportTests(ReportTestCase):
    def test_range_category_and_budget_totals(self):
        self.add()
        self.add(100, "2026-03-31", category="Travel")
        self.add(999, "2026-04-01")
        database.add_budget(self.path, clean_budget(None, 3, 2026, "200"))
        report = self.report()
        self.assertEqual(report["summary"]["total"], 12445)
        self.assertEqual(report["budgets"][0]["spent"], 12445)
        self.assertEqual(report["budgets"][0]["remaining"], 7555)
        self.assertEqual(self.report(categories=["Travel"])["summary"]["total"], 100)

    def test_empty_and_reversed_ranges(self):
        report = self.report()
        self.assertEqual(report["summary"]["count"], 0)
        self.assertTrue(excel_report(report))
        with self.assertRaises(ValueError):
            self.report(date(2026, 4, 1), date(2026, 3, 1))

    def test_csv_values_and_formula_protection(self):
        self.add(5, text="=1+1")
        text = expenses_csv(database.list_expenses(self.path)).decode("utf-8-sig")
        row = list(csv.DictReader(io.StringIO(text)))[0]
        self.assertEqual((row["Date"], row["Amount (INR)"], row["Description"]),
                         ("2026-03-10", "0.05", "'=1+1"))
        self.assertNotIn("submission_token", text)

    def test_excel_types_and_sheets(self):
        self.add(text="=HYPERLINK(1)\x01")
        book = load_workbook(io.BytesIO(excel_report(self.report())))
        self.assertEqual(book.sheetnames, ["Expenses", "Categories", "Months", "Budgets"])
        sheet = book["Expenses"]
        self.assertEqual(sheet["B2"].value.date(), date(2026, 3, 10))
        self.assertEqual(sheet["F2"].value, 123.45)
        self.assertEqual((sheet["C2"].value, sheet["C2"].data_type), ("=HYPERLINK(1)", "s"))


class BackupTests(ReportTestCase):
    def backup_file(self):
        target = self.folder / "my backup.db"
        target.write_bytes(database.backup_bytes(self.path))
        return target

    def test_backup_and_restore_keep_a_safety_copy(self):
        self.add(text="Original")
        backup = self.backup_file()
        self.add(text="Later")
        safety = database.restore_database(backup, self.path)
        self.assertEqual([r["description"] for r in database.list_expenses(self.path)],
                         ["Original"])
        self.assertEqual(len(database.list_expenses(safety)), 2)

    def test_invalid_backup_changes_nothing(self):
        self.add()
        junk = self.folder / "junk.db"
        junk.write_text("not a database")
        for bad in (junk, self.folder / "missing.db"):
            with self.subTest(file=bad.name), self.assertRaises(database.DatabaseError):
                database.restore_database(bad, self.path)
        self.assertEqual(len(database.list_expenses(self.path)), 1)

    def test_error_message_hides_paths(self):
        with self.assertRaises(database.DatabaseError) as caught:
            database.init_db(self.folder)
        self.assertNotIn(str(self.folder), str(caught.exception))


@unittest.skipUnless(find_spec("streamlit") and find_spec("plotly"),
                     "Streamlit and Plotly are not installed")
class AllPagesTests(ReportTestCase):
    def test_every_page_runs_with_and_without_data(self):
        from streamlit.testing.v1 import AppTest

        for filled in (False, True):
            if filled:
                self.add()
            for name in ("dashboard", "ai_insights", "expense_manager",
                         "category_manager", "budget_manager", "reports"):
                with self.subTest(page=name, filled=filled):
                    app = AppTest.from_function(
                        page, args=(name, self.path), default_timeout=30).run()
                    self.assertFalse(app.exception)


if __name__ == "__main__":
    unittest.main()
