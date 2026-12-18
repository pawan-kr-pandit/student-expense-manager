import csv
import io
import os
import re
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
import app


class ExpenseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        engine = app.make_engine(os.getenv("TEST_DATABASE_URL"), folder.name)
        self.addCleanup(engine.dispose)
        if engine.dialect.name == "postgresql":
            name = "test_" + uuid.uuid4().hex
            with engine.begin() as conn:
                conn.execute(app.sa.schema.CreateSchema(name))

            def cleanup():
                with engine.begin() as conn:
                    conn.execute(app.sa.schema.DropSchema(name, cascade=True))

            self.addCleanup(cleanup)
            engine = engine.execution_options(schema_translate_map={None: name})
        app.schema.create_all(engine)
        self.enterContext(patch.object(app, "engine", engine))
        self.enterContext(patch.dict(app.app.config, TESTING=True))
        self.client = app.app.test_client()
        self.password = "example-test-password"
        self.signup("one@example.org")

    def post(self, path, data=None, follow_redirects=True):
        page = self.client.get("/", follow_redirects=True)
        token = re.search('name="csrf_token" value="([^"]+)"', page.text)[1]
        return self.client.post(
            path,
            data={**(data or {}), "csrf_token": token},
            follow_redirects=follow_redirects,
        )

    def signup(self, email):
        return self.post(
            "/signup", dict(email=email, password=self.password, confirm=self.password)
        )

    def add(self, kind, title, amount):
        return self.post(
            "/transaction",
            data=dict(
                kind=kind,
                title=title,
                amount=amount,
                category="Food",
                txn_date="2026-04-05",
            ),
            follow_redirects=True,
        )

    def test_dashboard_and_budget(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.post("/budget", data={"month": "2026-04", "amount": "600"})
        self.add("income", "Allowance", "1000")
        page = self.add("expense", "Lunch", "250").get_data(as_text=True)
        self.assertIn("₹750.00", page)
        self.assertIn("₹350.00", page)
        self.assertNotIn("Lunch", self.client.get("/?month=2026-05").text)

    def test_export_and_delete(self):
        for i in range(9):
            self.add("expense", f"Meal {i}", "20")
        self.assertNotIn("Meal 0", self.client.get("/?month=2026-04").text)
        data = self.client.get("/export?month=2026-04").data.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(data)))
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[1][4], "20.00")
        page = self.post("/transaction/9/delete", follow_redirects=True)
        self.assertNotIn("Meal 8", page.text)
        self.assertIn("Meal 0", page.text)

    def test_invalid_amounts(self):
        for value in ("-1", "0", "0.001", "NaN", "invalid"):
            self.assertIn(
                "Enter a valid amount", self.add("expense", "Lunch", value).text
            )

    def test_account_isolation(self):
        self.add("expense", "Private meal", "25")
        self.post("/budget", dict(month="2026-04", amount="500"))
        self.post("/logout")
        self.signup("two@example.org")
        self.post("/budget", dict(month="2026-04", amount="200"))
        self.add("expense", "Other meal", "45")
        self.assertIn("Transaction not found", self.post("/transaction/1/delete").text)
        self.assertNotIn("Private meal", self.client.get("/?month=2026-04").text)
        self.assertNotIn("Private meal", self.client.get("/export?month=2026-04").text)
        self.post("/logout")
        self.post("/login", dict(email="ONE@example.org", password=self.password))
        page = self.client.get("/?month=2026-04").text
        self.assertIn("Private meal", page)
        self.assertIn("₹475.00", page)
        self.assertNotIn("Other meal", page)

    def test_auth_and_csrf(self):
        self.assertEqual(self.client.post("/logout").status_code, 400)
        self.post("/logout")
        for path in ("/", "/export"):
            self.assertEqual(self.client.get(path).location, "/login")
        self.assertIn("already registered", self.signup("ONE@example.org").text)
        self.assertIn(
            "Incorrect",
            self.post(
                "/login", dict(email="one@example.org", password="incorrect")
            ).text,
        )
        self.assertEqual(self.client.get("/").location, "/login")

    def test_mobile_reports(self):
        self.assertIn("Logout", self.client.get("/settings").text)
        self.assertNotIn("Sign out", self.client.get("/").text)
        self.add("expense", "Meal", "50")
        self.assertIn("Food", self.client.get("/stats?month=2026-04").text)
        for day, kind, amount in [("2025-01-01","asset","100"),
                                  ("2026-01-01","asset","200"),
                                  ("2026-01-02","liability","30")]:
            self.post("/accounts", dict(name=kind+" demo", kind=kind, day=day, amount=amount))
        self.assertIn("₹170.00", self.client.get("/report").text)
        self.assertIn("₹100.00", self.client.get("/report?year=2025").text)
        self.assertIn("asset demo", self.client.get("/backup").text)
        self.post("/logout")
        self.signup("second@example.org")
        self.post("/accounts/2/remove")
        for path in ("/report","/backup"):
            self.assertNotIn("asset demo", self.client.get(path).text)
        self.post("/logout")
        self.post("/login", dict(email="one@example.org", password=self.password))
        self.assertIn("₹170.00", self.client.get("/report").text)

    def test_import(self):
        path = self.folder / "expenses.db"
        db = sqlite3.connect(path)
        db.executescript("""
        CREATE TABLE transactions(id,kind,title,category,amount,txn_date,notes);
        INSERT INTO transactions VALUES(1,'expense','Old meal','Food',40,'2026-04-01','');
        CREATE TABLE budgets(month,amount);
        INSERT INTO budgets VALUES('2026-04',300);
        """)
        db.close()
        args = ["import-legacy", str(path), "--email", "one@example.org"]
        runner = app.app.test_cli_runner()
        result = runner.invoke(args=args, input=self.password + "\n")
        self.assertEqual(result.exit_code, 0, str(result.exception))
        self.assertIn("₹260.00", self.client.get("/?month=2026-04").text)
        self.assertNotEqual(
            runner.invoke(args=args, input=self.password + "\n").exit_code, 0
        )


class InstallTests(unittest.TestCase):
    def test_public_install_assets(self):
        import struct

        client = app.app.test_client()
        login = client.get("/login").text
        self.assertIn('id="install"', login)
        self.assertIn('/static/manifest.json', login)
        with client.get("/service-worker.js") as worker:
            self.assertEqual(worker.status_code, 200)
            self.assertIn("javascript", worker.mimetype)
        with client.get("/static/manifest.json") as response:
            manifest = response.get_json()
        self.assertEqual(manifest["display"], "standalone")
        for icon in manifest["icons"]:
            with client.get(icon["src"]) as response:
                self.assertEqual(response.mimetype, "image/png")
                w, h = struct.unpack(">II", response.data[16:24])
                self.assertEqual(icon["sizes"], f"{w}x{h}")
        with client.get("/static/offline.html") as response:
            self.assertIn("Connection lost", response.text)
