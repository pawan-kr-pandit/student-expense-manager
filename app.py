import csv
import io
import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import click
import sqlalchemy as sa
from dotenv import load_dotenv
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    Response,
    g,
    session,
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
from storage import make_engine, schema, users, entries, budgets, save_budget, snapshots

load_dotenv()
app = Flask(__name__)
production = os.getenv("APP_ENV") == "production" or bool(os.getenv("RENDER"))
url = os.getenv("DATABASE_URL", "")
key = os.getenv("SECRET_KEY", "")
if production and (
    len(key) < 32
    or not url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://"))
):
    raise RuntimeError(
        "Production requires PostgreSQL DATABASE_URL and a random SECRET_KEY of at least 32 characters"
    )
if os.getenv("RENDER"):
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)
app.config.update(
    SECRET_KEY=key or secrets.token_hex(32),
    SESSION_COOKIE_SECURE=production,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=65536,
)
engine = make_engine(url, app.instance_path)
CSRFProtect(app)
CATEGORIES = [
    "Food",
    "Rent",
    "Travel",
    "Education",
    "Shopping",
    "Bills",
    "Health",
    "Entertainment",
    "Other",
]


@app.cli.command("init-db")
def init_db():
    schema.create_all(engine)
    click.echo("Database ready.")


@app.get("/service-worker.js")
def worker():
    return app.send_static_file("service-worker.js")


@app.before_request
def authenticate():
    if request.endpoint in (None, "static", "worker", "login", "signup"):
        return
    uid = session.get("uid")
    if uid is not None:
        with engine.connect() as conn:
            g.user = conn.execute(
                sa.select(users.c.id, users.c.email).where(users.c.id == uid)
            ).first()
        if g.user:
            return
    session.clear()
    return redirect(url_for("login"))


@app.after_request
def private(response):
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/signup", methods=["GET", "POST"], endpoint="signup")
@app.route("/login", methods=["GET", "POST"], endpoint="login")
def account():
    signup = request.endpoint == "signup"
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if len(email) > 254 or not re.fullmatch(
            r"[^@\s\x00]+@[^@\s\x00]+\.[^@\s\x00]+", email
        ):
            flash("Enter a valid email address.", "error")
        elif signup and not 10 <= len(password) <= 128:
            flash("Use 10 to 128 characters for your password.", "error")
        elif signup and password != request.form.get("confirm"):
            flash("Passwords do not match.", "error")
        else:
            uid = None
            if signup:
                digest = generate_password_hash(password)
                try:
                    with engine.begin() as conn:
                        uid = conn.execute(
                            users.insert().values(email=email, password_hash=digest)
                        ).inserted_primary_key[0]
                except sa.exc.IntegrityError:
                    flash("This email is already registered. Please sign in.", "error")
            else:
                with engine.connect() as conn:
                    user = conn.execute(
                        sa.select(users).where(users.c.email == email)
                    ).first()
                if (
                    user
                    and len(password) <= 128
                    and check_password_hash(user.password_hash, password)
                ):
                    uid = user.id
                else:
                    flash("Incorrect email or password.", "error")
            if uid is not None:
                session.clear()
                session["uid"] = uid
                return redirect(url_for("dashboard"))
    return render_template("account.html", signup=signup)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def current_month():
    return date.today().strftime("%Y-%m")


def valid_month(month):
    try:
        return (
            len(month) == 7
            and date.fromisoformat(month + "-01").isoformat()[:7] == month
        )
    except ValueError:
        return False


def parse_amount(raw, allow_zero=False):
    try:
        if not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", raw):
            return None
        value = Decimal(raw)
        if value <= 1000000000 and (allow_zero or value > 0):
            return value
    except (InvalidOperation, TypeError):
        pass
    return None


def month_rows():
    month = request.args.get("month", "")
    if not valid_month(month):
        month = current_month()
    query = sa.select(entries).where(
        entries.c.user_id == g.user.id,
        entries.c.txn_date.between(month + "-01", month + "-31"),
    )
    return month, query


@app.get("/settings")
def settings():
    return render_template("settings.html", categories=CATEGORIES, today=date.today().isoformat())


@app.post("/accounts")
def account_balance():
    name = request.form.get("name", "").strip()
    kind = request.form.get("kind")
    day = request.form.get("day", "")
    amount = parse_amount(request.form.get("amount", ""), True)
    try:
        valid = date.fromisoformat(day).isoformat() == day
    except ValueError:
        valid = False
    if (not valid or not 1 <= len(name) <= 48 or "\x00" in name
            or amount is None or kind not in ("asset", "liability")):
        flash("Check the balance, date and account name.", "error")
        return redirect(url_for("settings"))
    with engine.begin() as conn:
        conn.execute(snapshots.insert().values(
            user_id=g.user.id, name=name, kind=kind, day=day, amount=amount))
    return redirect(url_for("report"))


@app.post("/accounts/<int:item>/remove")
def remove_balance(item):
    with engine.begin() as conn:
        conn.execute(snapshots.delete().where(
            snapshots.c.user_id == g.user.id, snapshots.c.id == item))
    return redirect(url_for("report"))


@app.get("/report")
def report():
    period = sa.func.substr(entries.c.txn_date, 1, 7)
    with engine.connect() as conn:
        balances = conn.execute(sa.select(snapshots).where(
            snapshots.c.user_id == g.user.id
        ).order_by(snapshots.c.day.desc(), snapshots.c.id.desc())).all()
        flow = conn.execute(sa.select(period, entries.c.kind, sa.func.sum(entries.c.amount))
            .where(entries.c.user_id == g.user.id)
            .group_by(period, entries.c.kind).order_by(period.desc())).all()
    years = sorted({r.day[:4] for r in balances} | {m[:4] for m, _, _ in flow}, reverse=True)
    year = request.args.get("year", "")
    if year not in years:
        year = ""
    latest = {}
    for row in balances:
        if not year or row.day[:4] <= year:
            latest.setdefault((row.kind, row.name.casefold()), row)
    assets = sum(r.amount for r in latest.values() if r.kind == "asset")
    debts = sum(r.amount for r in latest.values() if r.kind == "liability")
    months = {}
    for month, kind, amount in flow:
        if month.startswith(year):
            months.setdefault(month, {"income": 0, "expense": 0})[kind] = amount
    return render_template("report.html", years=years, year=year, accounts=latest.values(),
                           assets=assets, debts=debts, months=months)


@app.get("/backup")
def backup():
    import json
    data = {}
    with engine.connect() as conn:
        for table in (entries, budgets, snapshots):
            rows = conn.execute(sa.select(table).where(table.c.user_id == g.user.id))
            data[table.name] = [dict(row) for row in rows.mappings()]
    return Response(json.dumps(data, default=str), mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=expenses.json"})


@app.get("/")
@app.get("/stats", endpoint="stats")
def dashboard():
    month, query = month_rows()
    with engine.connect() as conn:
        rows = conn.execute(
            query.order_by(entries.c.txn_date.desc(), entries.c.id.desc())
        ).all()
        budget = (
            conn.scalar(
                sa.select(budgets.c.amount).where(
                    budgets.c.user_id == g.user.id, budgets.c.month == month
                )
            )
            or 0
        )
    income = expenses = 0
    totals = {}
    for row in rows:
        if row.kind == "income":
            income += row.amount
        else:
            expenses += row.amount
            totals[row.category] = totals.get(row.category, 0) + row.amount
    categories = [
        dict(category=k, total=float(v))
        for k, v in sorted(totals.items(), key=lambda item: -item[1])
    ]
    return render_template(
        "stats.html" if request.endpoint == "stats" else "index.html",
        month=month,
        transactions=rows[:8],
        income=income,
        expenses=expenses,
        balance=income - expenses,
        budget=budget,
        budget_left=budget - expenses,
        category_rows=categories,
        categories=CATEGORIES,
    )


@app.post("/transaction")
def add_transaction():
    kind = request.form.get("kind", "")
    title = request.form.get("title", "").replace("\x00", "").strip()
    category = request.form.get("category", "Other")
    amount = parse_amount(request.form.get("amount", ""))
    txn_date = request.form.get("txn_date", "")
    notes = request.form.get("notes", "").replace("\x00", "").strip()[:250]

    try:
        datetime.strptime(txn_date, "%Y-%m-%d")
        valid_date = len(txn_date) == 10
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
        with engine.begin() as conn:
            conn.execute(
                entries.insert().values(
                    user_id=g.user.id,
                    kind=kind,
                    title=title,
                    category=category,
                    amount=amount,
                    txn_date=txn_date,
                    notes=notes,
                )
            )
        flash("Transaction added successfully.", "success")
    return redirect(
        url_for("dashboard", month=txn_date[:7] if valid_date else current_month())
    )


@app.post("/transaction/<int:transaction_id>/delete")
def delete_transaction(transaction_id):
    with engine.begin() as conn:
        day = conn.scalar(
            entries.delete()
            .where(entries.c.id == transaction_id, entries.c.user_id == g.user.id)
            .returning(entries.c.txn_date)
        )
    if day:
        flash("Transaction deleted.", "success")
        return redirect(url_for("dashboard", month=day[:7]))
    flash("Transaction not found.", "error")
    return redirect(url_for("dashboard"))


@app.post("/budget")
def set_budget():
    month = request.form.get("month", current_month())
    amount = parse_amount(request.form.get("amount", ""), True)
    if not valid_month(month) or amount is None:
        flash("Enter a valid month and budget (zero or more).", "error")
        return redirect(url_for("dashboard"))
    with engine.begin() as conn:
        save_budget(conn, g.user.id, month, amount)
    flash("Monthly budget saved.", "success")
    return redirect(url_for("dashboard", month=month))


def csv_text(value):
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


@app.get("/export")
def export_csv():
    month, query = month_rows()
    with engine.connect() as conn:
        rows = (
            conn.execute(query.order_by(entries.c.txn_date, entries.c.id))
            .mappings()
            .all()
        )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Type", "Title", "Category", "Amount (INR)", "Notes"])
    for row in rows:
        writer.writerow(
            [
                row["txn_date"],
                row["kind"],
                csv_text(row["title"]),
                row["category"],
                f'{row["amount"]:.2f}',
                csv_text(row["notes"]),
            ]
        )
    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=student-expenses-{month}.csv"
        },
    )


@app.cli.command("import-legacy")
@click.argument("source", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--email", prompt=True)
@click.password_option(confirmation_prompt=False)
def import_legacy(source, email, password):
    """Copy the original single-user SQLite records into an empty account."""
    with closing(
        sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
    ) as old, engine.begin() as conn:
        user = conn.execute(
            sa.select(users)
            .where(users.c.email == email.strip().lower())
            .with_for_update()
        ).first()
        if not user or not check_password_hash(user.password_hash, password):
            raise click.ClickException("Incorrect account or password.")
        if any(
            conn.scalar(
                sa.select(table.c.user_id).where(table.c.user_id == user.id).limit(1)
            )
            for table in (entries, budgets)
        ):
            raise click.ClickException("Use an empty account to prevent duplicates.")
        old.row_factory = sqlite3.Row
        for row in old.execute(
            "SELECT kind,title,category,amount,txn_date,notes FROM transactions ORDER BY id"
        ):
            conn.execute(entries.insert().values(user_id=user.id, **dict(row)))
        for month, amount in old.execute("SELECT month,amount FROM budgets"):
            save_budget(conn, user.id, month, amount)
    click.echo("Import complete.")


if __name__ == "__main__":
    schema.create_all(engine)
    app.run()
