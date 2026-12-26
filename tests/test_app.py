"""Headless tests of the real Expenses page (needs Streamlit installed)."""
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

import database


def page(path):
    from modules.expense_manager import render
    render(path)


def by_label(widgets, label):
    return next(w for w in widgets if w.label == label)


@unittest.skipUnless(find_spec("streamlit"), "Streamlit is not installed")
class ExpensePageTests(unittest.TestCase):
    def test_add_edit_and_delete_through_the_page(self):
        from streamlit.testing.v1 import AppTest

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ui.db"
            app = AppTest.from_function(page, args=(path,), default_timeout=30).run()

            app.radio[0].set_value("Add").run()
            by_label(app.text_input, "Description").input("Tea")
            by_label(app.number_input, "Amount (₹)").set_value(20.0)
            by_label(app.button, "Save expense").click().run()
            self.assertEqual(database.list_expenses(path)[0]["amount_paise"], 2000)

            app.radio[0].set_value("Edit").run()
            by_label(app.text_input, "Description").input("Coffee")
            by_label(app.button, "Save changes").click().run()
            self.assertEqual(database.list_expenses(path)[0]["description"], "Coffee")

            app.radio[0].set_value("Delete").run()
            by_label(app.button, "Delete expense").click().run()
            by_label(app.button, "Cancel").click().run()
            self.assertEqual(len(database.list_expenses(path)), 1)
            by_label(app.button, "Delete expense").click().run()
            by_label(app.button, "Yes, delete").click().run()
            self.assertEqual(database.list_expenses(path), [])
            self.assertFalse(app.exception)


if __name__ == "__main__":
    unittest.main()
