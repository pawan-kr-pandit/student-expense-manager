import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app


class ExpenseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        database = patch.object(app, "DATABASE", str(Path(folder.name) / "test.db"))
        database.start()
        self.addCleanup(database.stop)
        self.client = app.app.test_client()

    def add(self, kind, title, amount):
        return self.client.post("/transaction", data=dict(
            kind=kind, title=title, amount=amount, category="Food",
            txn_date="2026-04-05"), follow_redirects=True)

    def test_dashboard_and_budget(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.client.post("/budget", data={"month": "2026-04", "amount": "600"})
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
        page = self.client.post("/transaction/9/delete", follow_redirects=True)
        self.assertNotIn("Meal 8", page.text)
        self.assertIn("Meal 0", page.text)

    def test_invalid_amounts(self):
        for value in ("-1", "0", "0.001", "NaN", "invalid"):
            self.assertIn("Enter a valid amount", self.add("expense", "Lunch", value).text)
