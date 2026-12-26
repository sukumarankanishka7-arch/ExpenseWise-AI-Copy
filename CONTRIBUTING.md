# Contributing
1. Open an issue describing the bug or idea.
2. Fork the repository and create a branch: `git checkout -b short-description`.
3. Install with `pip install -r requirements.txt`.
4. Keep SQL in `database.py`, calculations in `utils/`, screens in `modules/`.
5. Add tests, then run `python -m pytest`.
6. Open a pull request explaining what changed and why.

Never commit databases, exports, backups or API keys. Use made-up data in
issues, tests and screenshots.
