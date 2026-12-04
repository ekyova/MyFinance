import os
import re
import tempfile
import unittest
from datetime import date
from unittest.mock import patch

from app import app, init_db


class DashboardPredictionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database = app.config["DATABASE"]
        app.config["DATABASE"] = os.path.join(self.temp_dir.name, "test.db")
        app.config["TESTING"] = True
        init_db()
        self.client = app.test_client()

        register_page = self.client.get("/register")
        csrf_token = re.search(
            rb'name="csrf_token" value="([^"]+)"', register_page.data
        ).group(1).decode()
        self.client.post(
            "/register",
            data={
                "csrf_token": csrf_token,
                "email": "forecast@example.com",
                "password": "secure-pass-123",
                "password_confirmation": "secure-pass-123",
            },
        )
        with self.client.session_transaction() as session:
            request_token = session["_csrf_token"]
        self.client.post(
            "/accounts",
            data={
                "csrf_token": request_token,
                "provider_type": "bank",
                "provider": "Bank Central Asia (BCA)",
                "account_name": "Akun prediksi",
                "opening_balance": "0",
                "make_default": "1",
            },
        )

        for title, tx_type, amount in (
            ("Monthly income", "income", 1_500_000),
            ("Early month expense", "expense", 650_000),
        ):
            self.client.post(
                "/api/transactions",
                headers={"X-CSRF-Token": request_token},
                json={
                    "title": title,
                    "type": tx_type,
                    "category": "Lainnya",
                    "amount": amount,
                    "date": "2026-12-01",
                },
            )

    def tearDown(self):
        app.config["DATABASE"] = self.original_database
        app.config["TESTING"] = False
        self.temp_dir.cleanup()

    def dashboard_on(self, day):
        with patch("app.date") as mocked_date:
            mocked_date.today.return_value = day
            return self.client.get("/api/dashboard").get_json()

    def test_forecast_waits_for_two_weeks_and_avoids_early_month_spike(self):
        early_month = self.dashboard_on(date(2026, 12, 1))["summary"]
        self.assertEqual(early_month["total_income"], 1_500_000)
        self.assertEqual(early_month["total_expense"], 650_000)
        self.assertIsNone(early_month["predicted_expense"])
        self.assertEqual(early_month["prediction_status"], "insufficient_data")
        allocation = early_month["salary_allocation"]
        self.assertEqual(
            [item["amount"] for item in allocation["items"]],
            [37_500, 750_000, 300_000, 150_000, 262_500],
        )
        self.assertEqual(
            sum(item["amount"] for item in allocation["items"]),
            allocation["income"],
        )

        mid_month = self.dashboard_on(date(2026, 12, 14))["summary"]
        self.assertEqual(mid_month["prediction_status"], "ready")
        self.assertEqual(mid_month["predicted_expense"], 1_439_286)


if __name__ == "__main__":
    unittest.main()
