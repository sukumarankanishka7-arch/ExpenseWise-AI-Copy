"""Money formatting and expense totals. Amounts are integer paise."""


def format_inr(paise: int) -> str:
    """Format paise with Indian digit grouping: 12345650 -> ₹1,23,456.50."""
    sign = "-" if paise < 0 else ""
    rupees, remainder = divmod(abs(int(paise)), 100)
    digits = str(rupees)
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return f"{sign}₹{','.join(groups + [tail])}.{remainder:02d}"


def summarize(expenses: list[dict]) -> dict:
    """Count, total, average and highest amount (all money in paise)."""
    amounts = [item["amount_paise"] for item in expenses]
    count, total = len(amounts), sum(amounts)
    return {
        "count": count,
        "total": total,
        "average": (2 * total + count) // (2 * count) if count else 0,
        "highest": max(amounts, default=0),
    }
