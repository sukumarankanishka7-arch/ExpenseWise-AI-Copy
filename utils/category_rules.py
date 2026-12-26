"""Input rules for categories."""
import config
from utils.validators import ValidationError


def clean_name(name: str) -> str:
    """Trim and collapse repeated spaces."""
    return " ".join((name or "").split())


def name_key(name: str) -> str:
    """'  food ' and 'FOOD' give the same key, so they count as duplicates."""
    return clean_name(name).casefold()


def clean_category(name, description="", category_type="Expense", icon="") -> dict:
    name = clean_name(name)
    description = (description or "").strip()
    icon = (icon or "").strip() or config.DEFAULT_ICON
    errors = []
    if not name:
        errors.append("Category name cannot be empty.")
    if len(name) > config.MAX_CATEGORY_NAME_LENGTH:
        errors.append("Category name is too long.")
    if name_key(name) == "all":
        errors.append("'All' is reserved for filters.")
    if len(description) > config.MAX_CATEGORY_DESCRIPTION_LENGTH:
        errors.append("Description is too long.")
    if category_type not in config.CATEGORY_TYPES:
        errors.append("Type must be Expense or Income.")
    if len(icon) > 8:
        errors.append("Use a single emoji as the icon.")
    if errors:
        raise ValidationError(errors)
    return {"name": name, "description": description,
            "type": category_type, "icon": icon}
