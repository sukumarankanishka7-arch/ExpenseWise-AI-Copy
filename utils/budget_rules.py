"""Input rules and calculations for budgets. Money is integer paise."""
import config
from utils.validators import ValidationError, to_paise


def clean_budget(category_id, month, year, amount) -> dict:
    """category_id None means the overall monthly budget."""
    errors: list[str] = []
    last_year = config.today().year + config.BUDGET_YEARS_AHEAD
    if not isinstance(month, int) or not 1 <= month <= 12:
        errors.append("Choose a month.")
    if not isinstance(year, int) or not config.EARLIEST_DATE.year <= year <= last_year:
        errors.append("Choose a valid year.")
    amount_paise = to_paise(amount, errors)
    if errors:
        raise ValidationError(errors)
    return {"category_id": category_id, "month": f"{year}-{month:02d}",
            "amount_paise": amount_paise}


def budget_status(budget_paise: int, spent_paise: int) -> dict:
    """Remaining money, percent used and one level: ok, near or over."""
    if budget_paise <= 0:
        raise ValueError("Budget must be greater than zero.")
    if spent_paise > budget_paise:
        level = "over"
    # Whole-number comparison, so exactly 80% is never lost to rounding.
    elif spent_paise * 100 >= budget_paise * config.BUDGET_ALERT_PERCENT:
        level = "near"
    else:
        level = "ok"
    return {"remaining": budget_paise - spent_paise,
            # Rounded down, so 79.99% never displays as 80%.
            "percent": spent_paise * 1000 // budget_paise / 10,
            "level": level}
