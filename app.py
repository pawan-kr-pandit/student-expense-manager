import secrets
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import csv
import io
import sqlite3
from flask import Flask, render_template, request, redirect, url_for, flash, Response, g

app = Flask(__name__)
app.config["SECRET_KEY"] = secrets.token_hex(32)
DATABASE = "expenses.db"

CATEGORIES = ["Food", "Rent", "Travel", "Education", "Shopping", "Bills", "Health", "Entertainment", "Other"]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL CHECK(kind IN ('income', 'expense')),
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL CHECK(amount > 0),
            txn_date TEXT NOT NULL,
            notes TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS budgets (
            month TEXT PRIMARY KEY,
            amount REAL NOT NULL CHECK(amount >= 0)
        );
    """)
    db.commit()


def current_month():
    return date.today().strftime("%Y-%m")


def parse_amount(raw):
    try:
        amount = Decimal(raw)
        if not amount.is_finite() or amount <= 0 or amount > Decimal("1000000000"):
            return None
        return float(amount.quantize(Decimal("0.01"))) or None
    except (InvalidOperation, TypeError, ValueError):
        return None


@app.before_request
def setup_database():
    init_db()


@app.get("/")
def dashboard():
    db = get_db()
    month = request.args.get("month", current_month())
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError:
        month = current_month()

    rows = db.execute(
        "SELECT * FROM transactions WHERE substr(txn_date, 1, 7) = ? ORDER BY txn_date DESC, id DESC",
        (month,)
    ).fetchall()

    income = sum(row["amount"] for row in rows if row["kind"] == "income")
    expenses = sum(row["amount"] for row in rows if row["kind"] == "expense")
    budget_row = db.execute("SELECT amount FROM budgets WHERE month = ?", (month,)).fetchone()
    budget = budget_row["amount"] if budget_row else 0
    category_rows = db.execute(
        """SELECT category, ROUND(SUM(amount), 2) AS total
           FROM transactions WHERE kind='expense' AND substr(txn_date, 1, 7)=?
           GROUP BY category ORDER BY total DESC""", (month,)
    ).fetchall()
    recent = rows[:8]
    return render_template(
        "index.html", month=month, transactions=recent, income=income,
        expenses=expenses, balance=income-expenses, budget=budget,
        budget_left=budget-expenses, category_rows=category_rows,
        categories=CATEGORIES
    )


@app.post("/transaction")
def add_transaction():
    kind = request.form.get("kind", "")
    title = request.form.get("title", "").strip()
    category = request.form.get("category", "Other")
    amount = parse_amount(request.form.get("amount", ""))
    txn_date = request.form.get("txn_date", "")
    notes = request.form.get("notes", "").strip()[:250]

    try:
        datetime.strptime(txn_date, "%Y-%m-%d")
        valid_date = True
    except ValueError:
        valid_date = False

    if kind not in ("income", "expense"):
        flash("Please choose income or expense.", "error")
    elif not title or len(title) > 80:
        flash("Title is required and must be under 80 characters.", "error")
    elif category not in CATEGORIES:
        flash("Please choose a valid category.", "error")
    elif amount is None:
        flash("Enter a valid amount greater than zero.", "error")
    elif not valid_date:
        flash("Please choose a valid date.", "error")
    else:
        db = get_db()
        db.execute(
            "INSERT INTO transactions (kind, title, category, amount, txn_date, notes) VALUES (?, ?, ?, ?, ?, ?)",
            (kind, title, category, amount, txn_date, notes)
        )
        db.commit()
        flash("Transaction added successfully.", "success")
    return redirect(url_for("dashboard", month=txn_date[:7] if valid_date else current_month()))


@app.post("/transaction/<int:transaction_id>/delete")
def delete_transaction(transaction_id):
    db = get_db()
    row = db.execute("SELECT txn_date FROM transactions WHERE id = ?", (transaction_id,)).fetchone()
    if row:
        month = row["txn_date"][:7]
        db.execute("DELETE FROM transactions WHERE id = ?", (transaction_id,))
        db.commit()
        flash("Transaction deleted.", "success")
        return redirect(url_for("dashboard", month=month))
    flash("Transaction not found.", "error")
    return redirect(url_for("dashboard"))


@app.post("/budget")
def set_budget():
    month = request.form.get("month", current_month())
    raw = request.form.get("amount", "")
    try:
        datetime.strptime(month, "%Y-%m")
        amount = Decimal(raw)
        if not amount.is_finite() or amount < 0 or amount > Decimal("1000000000"):
            raise ValueError
    except (ValueError, InvalidOperation, TypeError):
        flash("Enter a valid month and budget (zero or more).", "error")
        return redirect(url_for("dashboard"))

    db = get_db()
    db.execute(
        "INSERT INTO budgets (month, amount) VALUES (?, ?) ON CONFLICT(month) DO UPDATE SET amount=excluded.amount",
        (month, float(amount.quantize(Decimal("0.01"))))
    )
    db.commit()
    flash("Monthly budget saved.", "success")
    return redirect(url_for("dashboard", month=month))


@app.get("/export")
def export_csv():
    month = request.args.get("month", current_month())
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError:
        month = current_month()
    rows = get_db().execute(
        "SELECT txn_date, kind, title, category, amount, notes FROM transactions WHERE substr(txn_date,1,7)=? ORDER BY txn_date",
        (month,)
    ).fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Type", "Title", "Category", "Amount (INR)", "Notes"])
    for row in rows:
        writer.writerow([row["txn_date"], row["kind"], row["title"], row["category"], f'{row["amount"]:.2f}', row["notes"]])
    return Response(
        "\ufeff" + output.getvalue(), mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=student-expenses-{month}.csv"}
    )


if __name__ == "__main__":
    app.run()
