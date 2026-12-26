"""Statistical insights. No Streamlit and no database writes: rows in, facts out."""
import calendar
from datetime import date

import numpy as np

import config
from utils.budget_rules import budget_status
from utils.calculations import format_inr


def previous_month(month: str) -> str:
    year, number = int(month[:4]), int(month[5:])
    return f"{year - 1}-12" if number == 1 else f"{year}-{number - 1:02d}"


def percent_change(old: int, new: int) -> float | None:
    """None when there is nothing to compare against."""
    return None if old == 0 else (new - old) / old * 100


def valid_rows(expenses: list[dict]) -> list[dict]:
    """Skip rows with a missing or unreadable date or amount."""
    good = []
    for row in expenses:
        try:
            date.fromisoformat(row["expense_date"])
            if row["amount_paise"] > 0:
                good.append(row)
        except (KeyError, TypeError, ValueError):
            continue
    return good


def find_anomalies(expenses: list[dict]) -> list[dict]:
    """Compare each expense with EARLIER ones in its category (z-score)."""
    history: dict[str, list[int]] = {}
    flagged = []
    for row in sorted(valid_rows(expenses), key=lambda r: (r["expense_date"], r["id"])):
        past = history.setdefault(row["category"], [])
        if len(past) >= config.ANOMALY_MIN_HISTORY:
            mean = float(np.mean(past))
            # The floor stops tiny changes being flagged when amounts barely vary.
            spread = max(float(np.std(past, ddof=1)), mean * 0.1)
            score = (row["amount_paise"] - mean) / spread
            if (score >= config.ANOMALY_Z_SCORE
                    and row["amount_paise"] >= mean * config.ANOMALY_MIN_RATIO):
                flagged.append({**row, "typical": round(mean), "z_score": round(score, 1)})
        past.append(row["amount_paise"])
    return flagged


def find_recurring(expenses: list[dict]) -> list[dict]:
    """Same description and category, similar amount, in 3 or more months."""
    groups: dict[tuple, list[dict]] = {}
    for row in expenses:
        key = (" ".join(row["description"].split()).casefold(), row["category"])
        groups.setdefault(key, []).append(row)
    found = []
    for rows in groups.values():
        typical = float(np.median([r["amount_paise"] for r in rows]))
        similar = [r for r in rows if abs(r["amount_paise"] - typical) <= typical * 0.1]
        months = {r["expense_date"][:7] for r in similar}
        if len(months) >= config.RECURRING_MIN_MONTHS:
            found.append({"description": similar[-1]["description"],
                          "category": similar[-1]["category"],
                          "typical": round(typical), "months": len(months)})
    return found


def repeat_overspending(budgets: list[dict], month: str, today: date) -> list[str]:
    """Over budget in 2 of the last 3 completed budget months."""
    groups: dict = {}
    for budget in budgets:
        if budget["month"] <= month and budget["month"] < f"{today:%Y-%m}":
            groups.setdefault(budget["category"] or "Overall budget", []).append(budget)
    names = []
    for name, items in groups.items():
        last = sorted(items, key=lambda b: b["month"], reverse=True)[:3]
        if len(last) == 3 and sum(b["spent_paise"] > b["amount_paise"] for b in last) >= 2:
            names.append(name)
    return names


def analyse(expenses: list[dict], budgets: list[dict], month: str, today: date) -> dict:
    """Everything the page shows for one month ('YYYY-MM')."""
    rows = valid_rows(expenses)
    is_current = month == f"{today:%Y-%m}"
    # An unfinished month is compared with the same days of the month before.
    cutoff = today.day if is_current else 31
    before = previous_month(month)

    def in_period(wanted):
        return [r for r in rows if r["expense_date"][:7] == wanted
                and int(r["expense_date"][8:10]) <= cutoff]

    now_rows, old_rows = in_period(month), in_period(before)
    total = sum(r["amount_paise"] for r in now_rows)
    old_total = sum(r["amount_paise"] for r in old_rows)
    categories = []
    for name in sorted({r["category"] for r in now_rows + old_rows}):
        current = [r["amount_paise"] for r in now_rows if r["category"] == name]
        previous = sum(r["amount_paise"] for r in old_rows if r["category"] == name)
        categories.append({
            "name": name, "current": sum(current), "previous": previous,
            "count": len(current), "change": percent_change(previous, sum(current)),
            "share": sum(current) / total * 100 if total else 0})
    categories.sort(key=lambda c: c["current"], reverse=True)
    history = [r for r in rows if r["expense_date"][:7] <= month]
    month_budgets = [
        {**b, **budget_status(b["amount_paise"], b["spent_paise"]),
         "name": b["category"] or "Overall budget"}
        for b in budgets if b["month"] == month]
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    return {
        "month": month, "is_current": is_current, "cutoff": cutoff,
        "total": total, "previous_total": old_total,
        "change": percent_change(old_total, total) if total else None,
        "count": len(now_rows),
        "average": round(total / len(now_rows)) if now_rows else 0,
        "categories": categories,
        "most_used": max(categories, key=lambda c: c["count"])["name"] if now_rows else None,
        "budgets": month_budgets,
        "days_left": days_in_month - today.day + 1 if is_current else 0,
        "repeat_overspending": repeat_overspending(budgets, month, today),
        "recurring": find_recurring(history),
        "anomalies": [a for a in find_anomalies(history) if a["expense_date"][:7] == month],
        "skipped_rows": len(expenses) - len(rows),
    }


def _big_increases(report: dict) -> list[dict]:
    return [c for c in report["categories"]
            if c["change"] is not None and c["change"] >= config.INCREASE_PERCENT
            and c["current"] - c["previous"] >= config.INCREASE_MIN_PAISE]


def observations(report: dict) -> list[str]:
    """Plain facts. They contain category names but never expense descriptions."""
    if not report["count"]:
        return ["There are no expenses for this month yet."]
    period = f"the first {report['cutoff']} days of " if report["is_current"] else ""
    top = report["categories"][0]
    lines = [f"You spent {format_inr(report['total'])} across {report['count']} "
             f"transactions, averaging {format_inr(report['average'])}."]
    if report["change"] is None:
        lines.append("There is no earlier data for this period, so no comparison is made.")
    else:
        word = "more" if report["change"] > 0 else "less"
        lines.append(
            "Spending is unchanged from the month before." if report["change"] == 0 else
            f"That is {abs(report['change']):.0f}% {word} than "
            f"{period or 'all of '}last month ({format_inr(report['previous_total'])}).")
    lines.append(f"{top['name']} is the highest category at {top['share']:.0f}% of spending.")
    lines.append(f"{report['most_used']} has the most transactions.")
    for item in _big_increases(report):
        lines.append(f"{item['name']} rose {item['change']:.0f}%, from "
                     f"{format_inr(item['previous'])} to {format_inr(item['current'])}.")
    return lines


def recommendations(report: dict) -> list[tuple[str, str]]:
    """(what the data shows, what you could try) pairs."""
    advice = []
    for budget in report["budgets"]:
        if budget["level"] == "over":
            advice.append((f"{budget['name']} is over by {format_inr(-budget['remaining'])}.",
                           "Check its latest expenses and decide what can wait."))
        elif budget["level"] == "near":
            tip = "Review this category before adding more to it."
            if report["days_left"]:
                daily = budget["remaining"] // report["days_left"]
                tip = (f"Keeping to about {format_inr(daily)} a day would stay "
                       "within it until month end.")
            advice.append((f"{budget['name']} has used {budget['percent']:.0f}%.", tip))
    for name in report["repeat_overspending"]:
        advice.append((f"{name} was exceeded in most of the last 3 budget months.",
                       "Consider whether the limit is realistic, or track it weekly."))
    for item in _big_increases(report):
        advice.append((f"{item['name']} spending went up.",
                       "Look for one-off purchases to separate them from a new habit."))
    top = report["categories"][0] if report["count"] else None
    if top and top["share"] >= config.LARGE_SHARE_PERCENT:
        advice.append((f"{top['name']} is {top['share']:.0f}% of this month's spending.",
                       "A category budget would make it easier to follow."))
    if report["change"] is not None and report["change"] < 0:
        advice.append(("Spending is lower than in the comparison period.",
                       "Note what changed, in case you want to keep doing it."))
    if report["count"] and not report["budgets"]:
        advice.append(("No budget is set for this month.",
                       "Set an overall budget on the Budget page."))
    return advice
