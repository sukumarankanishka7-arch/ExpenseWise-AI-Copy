"""Insight calculations, the optional AI call and the page."""
import io
import json
import tempfile
import unittest
import urllib.error
from datetime import date
from importlib.util import find_spec
from itertools import count
from pathlib import Path

import config
import database
from utils.budget_rules import clean_budget
from utils.insights import (analyse, find_anomalies, find_recurring, observations,
                            percent_change, recommendations, repeat_overspending)
from utils.llm import LLMError, generate_summary

IDS = count(1)
TODAY = date(2026, 3, 10)


def row(rupees, day, category="Food", description="Meal"):
    return {"id": next(IDS), "amount_paise": rupees * 100, "expense_date": day,
            "category": category, "description": description}


def budget(limit, spent, month, category=None):
    return {"amount_paise": limit, "spent_paise": spent, "month": month,
            "category": category}


def page(path):
    from modules.ai_insights import render
    render(path)


class InsightTests(unittest.TestCase):
    def test_current_month_compares_the_same_days(self):
        rows = [row(1500, "2026-03-05"), row(1000, "2026-02-05"), row(9000, "2026-02-25")]
        report = analyse(rows, [], "2026-03", TODAY)
        self.assertEqual((report["total"], report["previous_total"]), (150000, 100000))
        self.assertEqual(report["change"], 50)
        self.assertIn("50% more", " ".join(observations(report)))

    def test_completed_month_uses_all_days_across_years(self):
        rows = [row(100, "2026-01-31"), row(200, "2025-12-31")]
        report = analyse(rows, [], "2026-01", TODAY)
        self.assertEqual((report["total"], report["previous_total"]), (10000, 20000))
        self.assertEqual(report["change"], -50)

    def test_categories_shares_and_frequency(self):
        rows = [row(300, "2026-03-01", "Travel"), row(50, "2026-03-02"),
                row(50, "2026-03-03")]
        report = analyse(rows, [], "2026-03", TODAY)
        self.assertEqual(report["categories"][0]["name"], "Travel")
        self.assertEqual(report["categories"][0]["share"], 75)
        self.assertEqual(report["most_used"], "Food")
        self.assertIsNone(report["categories"][0]["change"])
        self.assertIsNone(percent_change(0, 100))

    def test_anomaly_needs_history_and_a_real_jump(self):
        usual = [row(100, f"2026-01-{d:02d}") for d in range(1, 9)]
        self.assertEqual(len(find_anomalies(usual + [row(900, "2026-02-01")])), 1)
        self.assertEqual(find_anomalies(usual + [row(120, "2026-02-01")]), [])
        self.assertEqual(find_anomalies(usual[:7] + [row(900, "2026-02-01")]), [])

    def test_recurring_needs_three_months(self):
        rows = [row(500, f"2026-0{m}-01", "Bills", "Internet") for m in (1, 2)]
        self.assertEqual(find_recurring(rows), [])
        rows.append(row(510, "2026-03-01", "Bills", " internet "))
        self.assertEqual(find_recurring(rows)[0]["months"], 3)

    def test_budget_warnings_and_advice(self):
        rows = [row(90, "2026-03-01")]
        report = analyse(rows, [budget(10000, 9000, "2026-03")], "2026-03", TODAY)
        self.assertEqual(report["budgets"][0]["level"], "near")
        self.assertEqual(report["budgets"][0]["remaining"], 1000)
        self.assertTrue(any("a day" in tip for _, tip in recommendations(report)))
        over = analyse(rows, [budget(5000, 9000, "2026-03")], "2026-03", TODAY)
        self.assertTrue(any("over by" in saw for saw, _ in recommendations(over)))

    def test_repeat_overspending_needs_three_completed_months(self):
        history = [budget(100, 200, "2025-12"), budget(100, 200, "2026-01")]
        self.assertEqual(repeat_overspending(history, "2026-03", TODAY), [])
        history.append(budget(100, 50, "2026-02"))
        self.assertEqual(repeat_overspending(history, "2026-03", TODAY), ["Overall budget"])

    def test_empty_and_invalid_data(self):
        bad = [row(10, "not a date"), row(0, "2026-03-01")]
        report = analyse(bad, [], "2026-03", TODAY)
        self.assertEqual((report["total"], report["skipped_rows"]), (0, 2))
        self.assertIsNone(report["change"])
        self.assertEqual(recommendations(report), [])
        self.assertIn("no expenses", observations(report)[0])

    def test_descriptions_are_not_in_the_facts(self):
        report = analyse([row(10, "2026-03-01", description="Private")], [], "2026-03", TODAY)
        self.assertNotIn("Private", " ".join(observations(report)))


class LLMTests(unittest.TestCase):
    def test_reads_text_and_keeps_key_out_of_url(self):
        def opener(request, timeout):
            self.assertNotIn("secret", request.full_url)
            reply = {"candidates": [{"content": {"parts": [{"text": "Summary"}]}}]}
            return io.BytesIO(json.dumps(reply).encode())
        self.assertEqual(generate_summary(["fact"], "secret", "m", opener), "Summary")

    def test_failures_become_safe_messages(self):
        def offline(request, timeout):
            raise urllib.error.URLError("secret")

        def empty(request, timeout):
            return io.BytesIO(b"{}")

        for opener in (offline, empty):
            with self.assertRaises(LLMError) as caught:
                generate_summary(["fact"], "secret", "m", opener)
            self.assertNotIn("secret", str(caught.exception))


@unittest.skipUnless(find_spec("streamlit") and find_spec("plotly"),
                     "Streamlit and Plotly are not installed")
class InsightPageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "insights.db"
        database.init_db(self.path)

    def open_page(self):
        from streamlit.testing.v1 import AppTest
        return AppTest.from_function(page, args=(self.path,), default_timeout=30).run()

    def test_empty_database(self):
        app = self.open_page()
        self.assertFalse(app.exception)
        self.assertIn("No expenses yet", app.info[0].value)

    def test_charts_and_refresh_leave_data_unchanged(self):
        today = config.today()
        database.add_expense(self.path, {
            "description": "Meal", "amount_paise": 9000, "category": "Food",
            "expense_date": today.isoformat(), "payment_method": "UPI", "notes": ""})
        database.add_budget(self.path, clean_budget(None, today.month, today.year, "100"))
        before = database.list_expenses(self.path)
        app = self.open_page()
        next(b for b in app.button if b.label == "Refresh insights").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.get("plotly_chart")), 5)
        self.assertEqual(database.list_expenses(self.path), before)


if __name__ == "__main__":
    unittest.main()
