from pathlib import Path
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql, sqlite

schema = sa.MetaData()
users = sa.Table(
    "users",
    schema,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("email", sa.String(254), nullable=False, unique=True),
    sa.Column("password_hash", sa.Text, nullable=False),
)
entries = sa.Table(
    "entries",
    schema,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("user_id", sa.ForeignKey("users.id"), nullable=False),
    sa.Column("kind", sa.String(7), nullable=False),
    sa.Column("title", sa.String(80), nullable=False),
    sa.Column("category", sa.String(32), nullable=False),
    sa.Column("amount", sa.Numeric(14, 2), nullable=False),
    sa.Column("txn_date", sa.String(10), nullable=False),
    sa.Column("notes", sa.Text, nullable=False),
    sa.Index("entries_owner_date", "user_id", "txn_date"),
)
budgets = sa.Table(
    "monthly_budgets",
    schema,
    sa.Column("user_id", sa.ForeignKey("users.id"), primary_key=True),
    sa.Column("month", sa.String(7), primary_key=True),
    sa.Column("amount", sa.Numeric(14, 2), nullable=False),
)


def make_engine(url, instance):
    if not url:
        Path(instance).mkdir(exist_ok=True, parents=True)
        url = sa.URL.create("sqlite", database=str(Path(instance) / "accounts.db"))
    else:
        url = sa.make_url(url)
        if url.get_backend_name() in ("postgres", "postgresql"):
            url = url.set(drivername="postgresql+psycopg")
    engine = sa.create_engine(url, pool_pre_ping=True)
    if engine.dialect.name == "sqlite":

        @sa.event.listens_for(engine, "connect")
        def foreign_keys(conn, record):
            conn.execute("PRAGMA foreign_keys=ON")

    return engine


def save_budget(conn, user_id, month, amount):
    insert = postgresql.insert if conn.dialect.name == "postgresql" else sqlite.insert
    stmt = insert(budgets).values(user_id=user_id, month=month, amount=amount)
    conn.execute(
        stmt.on_conflict_do_update(
            index_elements=["user_id", "month"], set_={"amount": stmt.excluded.amount}
        )
    )

# A dated balance replaces earlier snapshots for the same named account.
snapshots = sa.Table(
    "account_snapshots", schema,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("user_id", sa.ForeignKey("users.id"), nullable=False, index=True),
    sa.Column("name", sa.String(48), nullable=False),
    sa.Column("kind", sa.String(10), nullable=False),
    sa.Column("day", sa.String(10), nullable=False),
    sa.Column("amount", sa.Numeric(14, 2), nullable=False),
)
