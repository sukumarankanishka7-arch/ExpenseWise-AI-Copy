# ExpenseWise AI: Intelligent Personal Expense Analyzer

A Streamlit web app that records personal expenses in SQLite, tracks monthly
budgets and turns spending data into charts, statistical insights and reports.

## Problem and objectives
Everyday spending is easy to record badly and hard to analyse. The project aims to:

- keep accurate, persistent expense records,
- show patterns by month and category,
- warn when a budget is nearly used or exceeded,
- explain changes without overstating what the data supports, and
- demonstrate Python, SQL, data analysis, visualisation and testing in one app.

## Features
| Phase | Delivered |
|---|---|
| 1. Foundation | Project structure, navigation, theme |
| 2. Expense management | Add, view, edit, delete, search and filter |
| 3. Dashboard | KPIs, monthly and category charts, recent transactions |
| 4. Categories | Custom categories with safe rename and delete |
| 5. Budgets | Overall and category budgets, progress bars, alerts |
| 6. AI insights | Month comparison, unusual and recurring expenses, suggestions |
| 7. Release | Reports, CSV and Excel export, database backup and restore |

## How the insights work
The insights are calculated with **statistics and fixed rules**, not a trained
machine-learning model.

- An unfinished month is compared with the same days of the previous month.
- An expense is flagged when it has at least 8 earlier expenses in its category,
  a z-score of 2.5 or more and at least 1.5 times the earlier average.
- A recurring pattern needs similar amounts in 3 different months.

The optional Gemini feature only rewords calculated facts.

## Technology
Python, Streamlit, SQLite, Pandas, NumPy, Plotly, openpyxl, Pytest.

## Architecture
```mermaid
flowchart LR
    U[User] --> M["modules/ (screens)"]
    M --> C["utils/ (rules and calculations)"]
    M --> D["database.py (all SQL)"]
    D --> S[(SQLite)]
    M -. optional .-> G[Gemini API]
```

## Folder structure
```
app.py              navigation
config.py           settings and thresholds
database.py         all SQL, backup and restore
restore_backup.py   restore command
modules/            one screen per page
utils/              validation, calculations, exports, AI call
tests/              automated tests
assets/ .streamlit/ styling and theme
docs/               project overview and screenshots
data/               local database (ignored by Git)
```

## Installation and running
```bash
git clone https://github.com/YOUR-GITHUB-USERNAME/ExpenseWise-AI.git
cd ExpenseWise-AI
pip install -r requirements.txt
streamlit run app.py
```

### Google Colab
Use Colab to install and test:
```python
!git clone https://github.com/YOUR-GITHUB-USERNAME/ExpenseWise-AI.git
%cd ExpenseWise-AI
!pip install -q -r requirements.txt
!python -m pytest -v -p no:cacheprovider
```
Free Colab is not meant for hosting web interfaces. To open the app in a browser,
run it on your computer or deploy `app.py` on
[Streamlit Community Cloud](https://share.streamlit.io).

## Database
SQLite, created automatically at `data/expensewise.db`.

| Table | Holds |
|---|---|
| `expenses` | description, amount in paise, date, category, payment method, notes |
| `categories` | name, type, icon, description, system flag |
| `budgets` | month, amount in paise, category (empty for the overall budget) |

Money is stored as integers to avoid rounding errors. SQL values are
parameterised, and triggers protect the link between expenses and categories.

**Backup and restore:** download a backup on the Reports page. To restore, stop
the app and run `python restore_backup.py path/to/backup.db`. The current
database is copied first.

## Optional Gemini configuration
The app works without it. Set these as environment variables, or in
`.streamlit/secrets.toml` (see `secrets.toml.example`):
```toml
GEMINI_API_KEY = "your-key"
GEMINI_MODEL = "a-current-model-id-from-Google-AI-Studio"
```
Only the calculated facts (totals, percentages and category names) are sent.
Never commit a real key.

## Testing
```bash
python -m pytest
```
Last reported result (Google Colab, December 2026): **66 tests and 44 subtests
passed**. They use temporary databases, not your records.

## Screenshots
_To be added; see [docs/screenshots](docs/screenshots)._

| Page | Screenshot |
|---|---|
| Dashboard | _placeholder_ |
| Expense Management | _placeholder_ |
| Categories | _placeholder_ |
| Budget Management | _placeholder_ |
| AI Insights | _placeholder_ |
| Reports | _placeholder_ |

## Limitations
- No user accounts: everyone who can open a deployment shares and can download its data.
- Community Cloud does not guarantee local files, so use demo data there.
- Expenses only; income is not recorded.

## Future improvements
User sign-in, a hosted database, CSV import, demo-data generator, income
tracking, on-screen threshold settings.

## Documentation
[Project overview](docs/PROJECT_OVERVIEW.md) · [Contributing](CONTRIBUTING.md)

## Author
**YOUR NAME** · [@YOUR-GITHUB-USERNAME](https://github.com/YOUR-GITHUB-USERNAME)
