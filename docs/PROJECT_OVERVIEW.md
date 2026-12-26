# Project overview
ExpenseWise AI is a single-user personal finance app. A screen collects input,
a rules module checks it, `database.py` stores it, and calculation modules turn
stored rows into figures. Money stays in integer paise until it is displayed.

## Major modules
| Area | Screen (`modules/`) | Logic |
|---|---|---|
| Expenses | `expense_manager.py` | `utils/validators.py`, `utils/calculations.py` |
| Dashboard | `dashboard.py` | `utils/analytics.py` (Pandas grouping) |
| Categories | `category_manager.py` | `utils/category_rules.py` |
| Budgets | `budget_manager.py`, `budget_widgets.py` | `utils/budget_rules.py` |
| Insights | `ai_insights.py` | `utils/insights.py` (NumPy), `utils/llm.py` |
| Reports | `reports.py` | `utils/reports.py` |

## Development phases
1. **Foundation:** settings, navigation and theme.
2. **Expenses:** SQLite storage, validation and one-time tokens against double saves.
3. **Dashboard:** Pandas aggregation and Plotly charts.
4. **Categories:** a new table and triggers, added without rebuilding expenses.
5. **Budgets:** actual spending is calculated from expenses, never stored twice.
6. **Insights:** like-for-like comparisons, z-scores, pattern rules, optional AI text.
7. **Release:** exports, backup and restore, safer error messages, documentation.

## Design choices
- Calculations are separate from the interface, so they can be tested alone.
- Every database function receives a path, so tests never touch real data.
- Unusual-expense and pattern checks stay silent without enough history.
