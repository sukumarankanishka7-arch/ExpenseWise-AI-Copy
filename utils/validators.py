"""Check and clean user input before it reaches the database."""
from datetime import date
from decimal import Decimal, InvalidOperation

import config


class ValidationError(ValueError):
    """Raised with one readable message per problem."""

    def __init__(self, messages: list[str]):
        super().__init__(" ".join(messages))
        self.messages = messages


def _to_paise(amount, errors: list[str]) -> int:
    try:
        value = Decimal(str(amount).strip())
    except InvalidOperation:
        errors.append("Enter an amount.")
        return 0
    if not value.is_finite() or value <= 0:
        errors.append("Amount must be greater than zero.")
    elif value > config.MAX_AMOUNT_RUPEES:
        errors.append("Amount is too large.")
    elif value != value.quantize(Decimal("0.01")):
        errors.append("Use at most two decimal places.")
    else:
        return int(value * 100)
    return 0


to_paise = _to_paise  # also used for budgets


def clean_expense(description, amount, expense_date, category,
                  payment_method, notes="",
                  categories=config.DEFAULT_CATEGORIES) -> dict:
    """Return a record ready to store, or raise ValidationError."""
    errors: list[str] = []
    description = (description or "").strip()
    notes = (notes or "").strip()
    if not description:
        errors.append("Description cannot be empty.")
    if len(description) > config.MAX_DESCRIPTION_LENGTH:
        errors.append("Description is too long.")
    if len(notes) > config.MAX_NOTES_LENGTH:
        errors.append("Notes are too long.")
    amount_paise = _to_paise(amount, errors)
    if not isinstance(expense_date, date):
        errors.append("Choose a valid date.")
    elif not config.EARLIEST_DATE <= expense_date <= config.today():
        errors.append("Date must be between 1 January 2000 and today.")
    if category not in categories:
        errors.append("Choose a category from the list.")
    if payment_method not in config.PAYMENT_METHODS:
        errors.append("Choose a payment method from the list.")
    if errors:
        raise ValidationError(errors)
    return {
        "description": description,
        "amount_paise": amount_paise,
        "expense_date": expense_date.strftime("%Y-%m-%d"),
        "category": category,
        "payment_method": payment_method,
        "notes": notes,
    }
