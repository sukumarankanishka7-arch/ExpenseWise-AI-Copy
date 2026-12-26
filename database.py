"""The only file that talks to SQLite.

Every function takes the database path, so real, demo and test data stay apart.
"""
import logging
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import config
from utils.category_rules import name_key

FIELDS = ("description", "amount_paise", "expense_date",
          "category", "payment_method", "notes")

SCHEMA = """
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    description TEXT NOT NULL CHECK (length(trim(description)) > 0),
    amount_paise INTEGER NOT NULL
        CHECK (typeof(amount_paise) = 'integer' AND amount_paise > 0),
    expense_date TEXT NOT NULL CHECK (date(expense_date) IS NOT NULL),
    category TEXT NOT NULL,
    payment_method TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    submission_token TEXT UNIQUE
)
"""


# Added in Phase 4. Only CREATE statements: the expenses table is never rebuilt.
# The triggers act as a foreign key between expenses.category and categories.
CATEGORY_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        name_key TEXT NOT NULL UNIQUE,
        description TEXT NOT NULL DEFAULT '',
        type TEXT NOT NULL CHECK (type IN ('Expense', 'Income')),
        icon TEXT NOT NULL,
        is_default INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL)""",
    *(f"""CREATE TRIGGER IF NOT EXISTS expense_category_{event}
        BEFORE {event.upper()} ON expenses
        WHEN NOT EXISTS (SELECT 1 FROM categories
                         WHERE name = NEW.category AND type = 'Expense')
        BEGIN SELECT RAISE(ABORT, 'unknown expense category'); END"""
      for event in ("insert", "update")),
    """CREATE TRIGGER IF NOT EXISTS category_rename
        AFTER UPDATE OF name ON categories
        BEGIN UPDATE expenses SET category = NEW.name
              WHERE category = OLD.name; END""",
    """CREATE TRIGGER IF NOT EXISTS category_in_use
        BEFORE DELETE ON categories
        WHEN OLD.is_default = 1
             OR EXISTS (SELECT 1 FROM expenses WHERE category = OLD.name)
        BEGIN SELECT RAISE(ABORT, 'category is protected or in use'); END""",
)


# Added in Phase 5. A NULL category_id is the overall budget. The unique index
# uses IFNULL because SQLite treats every NULL as different.
BUDGET_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS budgets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category_id INTEGER REFERENCES categories(id) ON DELETE RESTRICT,
        month TEXT NOT NULL CHECK (month GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'),
        amount_paise INTEGER NOT NULL
            CHECK (typeof(amount_paise) = 'integer' AND amount_paise > 0),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS one_budget_per_month
        ON budgets (month, IFNULL(category_id, 0))""",
)


class DatabaseError(Exception):
    """A database problem the UI can show to the user."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _connect(path: Path):
    """Open a connection, commit or roll back, and always close it."""
    connection = None
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        with connection:
            yield connection
    except (sqlite3.Error, OSError) as error:
        # Log only the error type: messages can contain paths or typed text.
        logging.getLogger(__name__).error("Database error: %s", type(error).__name__)
        raise DatabaseError("The database could not complete that action. "
                            "Your saved data was not changed.") from error
    finally:
        if connection is not None:
            connection.close()


def init_db(path: Path) -> None:
    """Create missing tables and categories. Existing rows are never changed."""
    with _connect(path) as db:
        db.execute(SCHEMA)
        for statement in CATEGORY_SCHEMA + BUDGET_SCHEMA:
            db.execute(statement)
        for name in config.SYSTEM_CATEGORIES:
            _insert_category(db, name, "", "Expense",
                             config.CATEGORY_ICONS[name], 1)
        # Keep any category name that old expenses already use.
        for row in db.execute("SELECT DISTINCT category FROM expenses").fetchall():
            exists = db.execute("SELECT 1 FROM categories WHERE name = ?",
                                (row[0],)).fetchone()
            if not exists:
                _insert_category(db, row[0], "", "Expense", config.DEFAULT_ICON, 0)


def _insert_category(db, name, description, category_type, icon, is_default):
    return db.execute(
        "INSERT OR IGNORE INTO categories (name, name_key, description, type,"
        " icon, is_default, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (name, name_key(name), description, category_type, icon, is_default, _now()))


def list_categories(path: Path) -> list[dict]:
    """All categories with how many expenses use them and their total."""
    with _connect(path) as db:
        return [dict(row) for row in db.execute(
            "SELECT c.*, COUNT(e.id) AS expense_count,"
            " COALESCE(SUM(e.amount_paise), 0) AS total_paise"
            " FROM categories c LEFT JOIN expenses e ON e.category = c.name"
            " GROUP BY c.id ORDER BY c.is_default DESC, c.name_key")]


def category_names(path: Path) -> list[str]:
    """Names that an expense may use."""
    return [c["name"] for c in list_categories(path) if c["type"] == "Expense"]


def add_category(path: Path, record: dict) -> bool:
    """Return False if the name is already taken."""
    with _connect(path) as db:
        cursor = _insert_category(db, record["name"], record["description"],
                                  record["type"], record["icon"], 0)
        return cursor.rowcount == 1


def _get_category(db, category_id: int):
    row = db.execute("SELECT * FROM categories WHERE id = ?",
                     (category_id,)).fetchone()
    if row is None:
        raise DatabaseError("That category no longer exists.")
    return row


def update_category(path: Path, category_id: int, record: dict) -> None:
    with _connect(path) as db:
        old = _get_category(db, category_id)
        if old["is_default"] and (record["name"], record["type"]) != (old["name"], old["type"]):
            raise DatabaseError("System categories cannot be renamed or change type.")
        if record["type"] != old["type"] and db.execute(
                "SELECT 1 FROM expenses WHERE category = ?", (old["name"],)).fetchone():
            raise DatabaseError("This category has expenses, so its type cannot change.")
        if record["type"] != "Expense" and _budget_count(db, category_id):
            raise DatabaseError("This category has budgets, so it must stay an Expense.")
        clash = db.execute("SELECT 1 FROM categories WHERE name_key = ? AND id != ?",
                           (name_key(record["name"]), category_id)).fetchone()
        if clash:
            raise DatabaseError("A category with this name already exists.")
        # The rename trigger moves linked expenses in the same transaction.
        db.execute(
            "UPDATE categories SET name = ?, name_key = ?, description = ?,"
            " type = ?, icon = ? WHERE id = ?",
            (record["name"], name_key(record["name"]), record["description"],
             record["type"], record["icon"], category_id))


def delete_category(path: Path, category_id: int, move_to: str | None = None) -> int:
    """Delete a custom category. Return how many expenses were moved first."""
    with _connect(path) as db:
        old = _get_category(db, category_id)
        if old["is_default"]:
            raise DatabaseError("System categories cannot be deleted.")
        if _budget_count(db, category_id):
            raise DatabaseError("Delete this category's budgets on the Budget page first.")
        used = db.execute("SELECT COUNT(*) FROM expenses WHERE category = ?",
                          (old["name"],)).fetchone()[0]
        if used:
            if not move_to or move_to == old["name"]:
                raise DatabaseError(
                    f"{used} expense(s) use this category. Choose where to move them.")
            db.execute("UPDATE expenses SET category = ?, updated_at = ?"
                       " WHERE category = ?", (move_to, _now(), old["name"]))
        db.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        return used


def add_expense(path: Path, record: dict, token: str | None = None) -> int | None:
    """Insert a record. Return its ID, or None if this token was already saved."""
    now = _now()
    values = [record[field] for field in FIELDS] + [now, now, token]
    with _connect(path) as db:
        cursor = db.execute(
            "INSERT INTO expenses (description, amount_paise, expense_date,"
            " category, payment_method, notes, created_at, updated_at,"
            " submission_token) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(submission_token) DO NOTHING",
            values,
        )
        return cursor.lastrowid if cursor.rowcount else None


def list_expenses(path: Path, search: str = "", category: str | None = None,
                  payment_method: str | None = None,
                  start_date=None, end_date=None) -> list[dict]:
    """Return matching expenses, newest first. All filters combine."""
    conditions, values = [], []
    filters = (
        ("instr(lower(description), lower(?)) > 0", search.strip()),
        ("category = ?", category),
        ("payment_method = ?", payment_method),
        ("expense_date >= ?", start_date.isoformat() if start_date else None),
        ("expense_date <= ?", end_date.isoformat() if end_date else None),
    )
    for condition, value in filters:
        if value:
            conditions.append(condition)
            values.append(value)
    # Only the fixed text above is joined into the SQL. User values go in "?".
    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    query = f"SELECT * FROM expenses{where} ORDER BY expense_date DESC, id DESC"
    with _connect(path) as db:
        return [dict(row) for row in db.execute(query, values)]


def update_expense(path: Path, expense_id: int, record: dict) -> bool:
    """Update one row. Return False if it no longer exists."""
    values = [record[field] for field in FIELDS] + [_now(), expense_id]
    with _connect(path) as db:
        cursor = db.execute(
            "UPDATE expenses SET description = ?, amount_paise = ?,"
            " expense_date = ?, category = ?, payment_method = ?, notes = ?,"
            " updated_at = ? WHERE id = ?",
            values,
        )
        return cursor.rowcount == 1


def delete_expense(path: Path, expense_id: int) -> bool:
    """Delete one row. Return False if it no longer exists."""
    with _connect(path) as db:
        cursor = db.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        return cursor.rowcount == 1


def _budget_count(db, category_id: int) -> int:
    return db.execute("SELECT COUNT(*) FROM budgets WHERE category_id = ?",
                      (category_id,)).fetchone()[0]


def _check_budget_category(db, category_id) -> None:
    if category_id is not None and _get_category(db, category_id)["type"] != "Expense":
        raise DatabaseError("Budgets can only use Expense categories.")


def add_budget(path: Path, record: dict) -> bool:
    """Return False if that category already has a budget for the month."""
    now = _now()
    with _connect(path) as db:
        _check_budget_category(db, record["category_id"])
        cursor = db.execute(
            "INSERT OR IGNORE INTO budgets (category_id, month, amount_paise,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (record["category_id"], record["month"], record["amount_paise"], now, now))
        return cursor.rowcount == 1


def update_budget(path: Path, budget_id: int, record: dict) -> bool:
    """Return False if the change would duplicate another budget."""
    with _connect(path) as db:
        _check_budget_category(db, record["category_id"])
        if not db.execute("SELECT 1 FROM budgets WHERE id = ?", (budget_id,)).fetchone():
            raise DatabaseError("That budget no longer exists.")
        cursor = db.execute(
            "UPDATE OR IGNORE budgets SET category_id = ?, month = ?,"
            " amount_paise = ?, updated_at = ? WHERE id = ?",
            (record["category_id"], record["month"], record["amount_paise"],
             _now(), budget_id))
        return cursor.rowcount == 1


def delete_budget(path: Path, budget_id: int) -> bool:
    with _connect(path) as db:
        return db.execute("DELETE FROM budgets WHERE id = ?",
                          (budget_id,)).rowcount == 1


def list_budgets(path: Path, month: str | None = None) -> list[dict]:
    """Budgets with actual spending. category is None for the overall budget."""
    where = " WHERE b.month = ?" if month else ""
    query = (
        "SELECT b.*, c.name AS category,"
        " COALESCE(SUM(e.amount_paise), 0) AS spent_paise"
        " FROM budgets b LEFT JOIN categories c ON c.id = b.category_id"
        " LEFT JOIN expenses e ON substr(e.expense_date, 1, 7) = b.month"
        " AND (b.category_id IS NULL OR e.category = c.name)"
        f"{where} GROUP BY b.id"
        " ORDER BY b.month DESC, b.category_id IS NOT NULL, c.name")
    with _connect(path) as db:
        return [dict(row) for row in db.execute(query, (month,) if month else ())]


def backup_bytes(path: Path) -> bytes:
    """A consistent copy of the whole database, using SQLite's backup API."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "backup.db"
        _copy_database(path, copy)
        return copy.read_bytes()


def _copy_database(source_path: Path, target_path: Path) -> None:
    with _connect(source_path) as source, _connect(target_path) as target:
        source.backup(target)


def _check_backup(path: Path) -> None:
    """Refuse anything that is not a healthy ExpenseWise database."""
    needed = {"expenses": {"id", "submission_token", *FIELDS},
              "categories": {"id", "name", "type"},
              "budgets": {"id", "category_id", "month", "amount_paise"}}
    try:
        connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            healthy = connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            for table, columns in needed.items():
                found = {r[1] for r in connection.execute(f"PRAGMA table_info({table})")}
                healthy = healthy and columns <= found
        finally:
            connection.close()
    except sqlite3.Error:
        healthy = False
    if not healthy:
        raise DatabaseError("That file is not a valid ExpenseWise backup.")


def restore_database(backup: Path, target: Path) -> Path | None:
    """Replace target with a checked backup. Return the safety copy's path."""
    backup, target = Path(backup), Path(target)
    _check_backup(backup)
    safety = None
    if target.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        safety = target.with_name(f"{target.stem}-before-restore-{stamp}.db")
        _copy_database(target, safety)
    _copy_database(backup, target)
    return safety
