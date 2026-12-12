# SpendWise – Personal Finance and Budget Tracker
Capstone Project 2026 · Team: Priti Kuntawar, Niharika Tummalapally · Instructor: Stephanos Mavromoustakos

SpendWise is a web application for students and young professionals to record income and expenses, set monthly
budgets per category, track savings goals, import bank statements and download monthly reports.

## How to run (Windows)
1. Install Python 3.10 or newer from python.org (tick **"Add python.exe to PATH"**).
2. Double-click **run.bat**. The first start installs the packages (1–2 minutes); the browser then opens at
   http://127.0.0.1:5000. Close the black window to stop the application.
3. Optional demo data: open a terminal in this folder and run `venv\Scripts\python seed_demo.py`, then log in with
   **demo@spendwise.app / demo1234**.

Manual way (any system): `python -m venv venv`, activate it, `pip install -r requirements.txt`, `python app.py`.

## Features
- Accounts: sign up, log in, log out; passwords stored as hashes; every user sees only their own data
- Transactions: add, edit, delete; filter by month, category and type; search in notes
- Categories: 8 default categories plus your own
- Budgets: monthly limit per category, warnings at 80% and 100%, copy from the previous month
- Savings goals: target amount and date, progress bar, amount to save per month
- Dashboard: income, expenses, balance, budget alerts and three charts
- Bank statement import (CSV) with preview, automatic category suggestions and duplicate detection
- Monthly reports as PDF and CSV, and a forecast of next month's spending

## Project structure
```
app.py            creates the application, registers the parts, error pages
config.py         settings (database file, secret key, warning level)
models.py         database tables and monthly totals
auth.py           sign up, log in, log out
transactions.py   transactions, categories, CSV import and category suggestions
budgets.py        budgets and savings goals
dashboard.py      dashboard, chart data, reports (PDF/CSV) and forecast
templates/        HTML pages (Jinja2)
static/           CSS, Chart.js and the dashboard script
seed_demo.py      creates the demo account
sample_data/      example bank statement for the import
tests/            20 automated tests
```

## Tests
`python -m unittest discover tests -v`  → 20 tests (accounts, transactions, privacy between users, budgets,
goals, dashboard data, CSV import, reports, forecast, error pages).
