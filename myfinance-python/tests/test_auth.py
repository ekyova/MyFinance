import hashlib
import json
import os
import re
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from app import ANIMAL_AVATARS, BANK_PROVIDERS, PROVIDER_LOGO_FILES, app, init_db
from werkzeug.security import generate_password_hash


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database = app.config["DATABASE"]
        app.config["DATABASE"] = os.path.join(self.temp_dir.name, "test.db")
        app.config["TESTING"] = True
        init_db()
        self.client = app.test_client()

    def tearDown(self):
        app.config["DATABASE"] = self.original_database
        app.config["TESTING"] = False
        self.temp_dir.cleanup()

    def csrf_token(self, client):
        with client.session_transaction() as session:
            return session["_csrf_token"]

    def register(self, client, email):
        response = client.get("/register")
        token = re.search(
            rb'name="csrf_token" value="([^"]+)"', response.data
        ).group(1).decode()
        response = client.post(
            "/register",
            data={
                "csrf_token": token,
                "email": email,
                "password": "secure-pass-123",
                "password_confirmation": "secure-pass-123",
            },
            follow_redirects=True,
        )
        if b'name="account_name"' in response.data:
            client.post(
                "/accounts",
                data={
                    "csrf_token": self.csrf_token(client),
                    "provider_type": "other",
                    "provider": "__custom__",
                    "custom_provider": "Test account",
                    "account_name": "Akun tes",
                    "opening_balance": "0",
                    "make_default": "1",
                },
                follow_redirects=True,
            )
        return client.get("/")

    def test_first_account_links_legacy_transactions_without_double_counting(self):
        conn = sqlite3.connect(app.config["DATABASE"])
        conn.execute(
            "INSERT INTO transactions "
            "(user_id, title, date, category, type, amount) "
            "VALUES (NULL, 'Saldo lama', ?, 'Pemasukan', 'income', 45000)",
            (date.today().isoformat(),),
        )
        conn.commit()
        conn.close()

        response = self.client.get("/register")
        token = re.search(
            rb'name="csrf_token" value="([^"]+)"', response.data
        ).group(1).decode()
        setup_page = self.client.post(
            "/register",
            data={
                "csrf_token": token,
                "email": "legacy@example.com",
                "password": "secure-pass-123",
                "password_confirmation": "secure-pass-123",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Hubungkan histori lama", setup_page.data)
        setup = self.client.post(
            "/accounts",
            data={
                "csrf_token": self.csrf_token(self.client),
                "provider_type": "bank",
                "provider": "Bank Central Asia (BCA)",
                "account_name": "BCA utama",
                "opening_balance": "0",
                "make_default": "1",
            },
            follow_redirects=True,
        )
        self.assertIn(b"1 transaksi lama sudah dihubungkan", setup.data)
        self.assertEqual(
            setup.data.count(b'data-carousel-slide role="group"'),
            1,
        )
        self.assertNotIn(b'data-carousel-controls>', setup.data)

        conn = sqlite3.connect(app.config["DATABASE"])
        transaction = conn.execute(
            "SELECT account_id FROM transactions WHERE title = 'Saldo lama'"
        ).fetchone()
        account = conn.execute(
            "SELECT opening_balance FROM financial_accounts"
        ).fetchone()
        conn.close()
        self.assertIsNotNone(transaction[0])
        self.assertEqual(account[0], 0)
        dashboard = self.client.get("/api/dashboard").get_json()
        self.assertEqual(dashboard["accounts"][0]["balance"], 45000)

    def test_mandiri_taspen_bank_account_includes_provider_mark(self):
        self.register(self.client, "taspen@example.com")
        response = self.client.post(
            "/accounts",
            data={
                "csrf_token": self.csrf_token(self.client),
                "provider_type": "bank",
                "provider": "Mandiri Taspen",
                "account_name": "Mandiri Taspen",
                "opening_balance": "0",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Rekening berhasil ditambahkan", response.data)

        accounts = self.client.get("/api/dashboard").get_json()["accounts"]
        account = next(
            account for account in accounts
            if account["provider"] == "Mandiri Taspen"
        )
        self.assertEqual(account["provider_type"], "bank")
        self.assertEqual(account["logo_mark"], "MT")
        self.assertEqual(account["logo_file"], "mandiri-taspen.svg")
        self.assertGreaterEqual(account["logo_hue"], 0)
        self.assertLess(account["logo_hue"], 360)
        account_page = self.client.get("/accounts")
        self.assertEqual(account_page.status_code, 200)
        self.assertIn(b"css/style.css?v=19", account_page.data)
        self.assertIn(b"js/account-carousel.js?v=2", account_page.data)
        self.assertEqual(
            account_page.data.count(b'data-carousel-slide role="group"'),
            2,
        )
        self.assertIn(b'data-carousel-controls', account_page.data)
        logo_response = self.client.get(
            "/static/logos/providers/mandiri-taspen.svg"
        )
        self.assertEqual(logo_response.status_code, 200)

    def test_every_bank_provider_has_a_local_logo_asset(self):
        logo_directory = os.path.join(
            app.static_folder, "logos", "providers"
        )
        for provider in BANK_PROVIDERS:
            with self.subTest(provider=provider):
                logo_file = PROVIDER_LOGO_FILES.get(provider)
                self.assertIsNotNone(logo_file)
                self.assertTrue(
                    os.path.isfile(os.path.join(logo_directory, logo_file))
                )

    def test_account_balances_and_internal_transfers_do_not_change_totals(self):
        self.register(self.client, "accounts@example.com")
        dashboard = self.client.get("/api/dashboard").get_json()
        source_id = dashboard["accounts"][0]["id"]
        second_account = self.client.post(
            "/accounts",
            data={
                "csrf_token": self.csrf_token(self.client),
                "provider_type": "bank",
                "provider": "Bank Mandiri",
                "account_name": "Mandiri",
                "opening_balance": "0",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Rekening berhasil ditambahkan", second_account.data)
        account_page = self.client.get("/accounts")
        self.assertEqual(
            account_page.data.count(b'data-carousel-slide role="group"'),
            2,
        )
        self.assertIn(b'data-carousel-controls', account_page.data)
        conn = sqlite3.connect(app.config["DATABASE"])
        destination_id = conn.execute(
            "SELECT id FROM financial_accounts WHERE provider = 'Bank Mandiri'"
        ).fetchone()[0]
        conn.close()

        income = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": self.csrf_token(self.client)},
            json={
                "title": "Gaji",
                "type": "income",
                "category": "Pemasukan",
                "amount": 100000,
                "date": date.today().isoformat(),
                "account_id": source_id,
            },
        )
        self.assertEqual(income.status_code, 201)
        transfer = self.client.post(
            "/accounts/transfers",
            headers={"X-CSRF-Token": self.csrf_token(self.client)},
            json={
                "from_account_id": str(source_id),
                "to_account_id": str(destination_id),
                "amount": "30000",
                "transfer_date": date.today().isoformat(),
                "note": "Pindah saldo",
            },
        )
        self.assertEqual(transfer.status_code, 201)
        self.assertIn("Transfer berhasil dicatat", transfer.get_json()["message"])
        invalid_transfer = self.client.post(
            "/accounts/transfers",
            headers={"X-CSRF-Token": self.csrf_token(self.client)},
            json={
                "from_account_id": str(source_id),
                "to_account_id": str(source_id),
                "amount": "1000",
                "transfer_date": date.today().isoformat(),
            },
        )
        self.assertEqual(invalid_transfer.status_code, 400)

        expense = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": self.csrf_token(self.client)},
            json={
                "title": "Makan",
                "type": "expense",
                "category": "Makan & Minum",
                "amount": 5000,
                "date": date.today().isoformat(),
                "account_id": destination_id,
            },
        )
        self.assertEqual(expense.status_code, 201)
        dashboard = self.client.get("/api/dashboard").get_json()
        balances = {account["id"]: account["balance"] for account in dashboard["accounts"]}
        self.assertEqual(balances[source_id], 70000)
        self.assertEqual(balances[destination_id], 25000)
        self.assertEqual(dashboard["summary"]["total_balance"], 95000)
        self.assertEqual(dashboard["summary"]["total_income"], 100000)
        self.assertEqual(dashboard["summary"]["total_expense"], 5000)
        conn = sqlite3.connect(app.config["DATABASE"])
        self.assertEqual(
            conn.execute("SELECT COUNT(*) FROM financial_transfers").fetchone()[0],
            1,
        )
        self.assertEqual(
            conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],
            2,
        )
        conn.close()
        changed_default = self.client.post(
            f"/accounts/{destination_id}/default",
            data={"csrf_token": self.csrf_token(self.client)},
            follow_redirects=True,
        )
        self.assertIn(b"Akun utama untuk transaksi otomatis berhasil diubah", changed_default.data)
        default_income = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": self.csrf_token(self.client)},
            json={
                "title": "Bonus",
                "type": "income",
                "category": "Pemasukan",
                "amount": 1000,
                "date": date.today().isoformat(),
            },
        )
        self.assertEqual(default_income.status_code, 201)
        conn = sqlite3.connect(app.config["DATABASE"])
        self.assertEqual(
            conn.execute(
                "SELECT account_id FROM transactions WHERE title = 'Bonus'"
            ).fetchone()[0],
            destination_id,
        )
        conn.close()

    def test_account_opening_balance_is_recorded_as_income_on_creation_date(self):
        self.register(self.client, "opening-balance@example.com")
        created_on = date.today().isoformat()
        response = self.client.post(
            "/accounts",
            data={
                "csrf_token": self.csrf_token(self.client),
                "provider_type": "wallet",
                "provider": "GoPay",
                "account_name": "Dompet utama",
                "opening_balance": "125000",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Rekening berhasil ditambahkan", response.data)

        conn = sqlite3.connect(app.config["DATABASE"])
        transaction = conn.execute(
            "SELECT title, date, category, type, amount, account_id "
            "FROM transactions WHERE title = 'Saldo awal: GoPay'"
        ).fetchone()
        self.assertIsNotNone(transaction)
        opening_balance = conn.execute(
            "SELECT opening_balance FROM financial_accounts WHERE id = ?",
            (transaction[5],),
        ).fetchone()[0]
        conn.close()

        self.assertEqual(
            transaction[:5],
            ("Saldo awal: GoPay", created_on, "Pemasukan", "income", 125000),
        )
        self.assertIsNotNone(transaction[5])
        self.assertEqual(opening_balance, 0)
        dashboard = self.client.get("/api/dashboard").get_json()
        self.assertEqual(dashboard["summary"]["all_time_income"], 125000)
        self.assertEqual(dashboard["summary"]["total_income"], 125000)
        self.assertEqual(dashboard["summary"]["total_balance"], 125000)

    def test_account_can_be_archived_at_zero_balance_while_history_is_preserved(self):
        self.register(self.client, "delete-account@example.com")
        source_id = self.client.get("/api/dashboard").get_json()["accounts"][0]["id"]
        self.client.post(
            "/accounts",
            data={
                "csrf_token": self.csrf_token(self.client),
                "provider_type": "wallet",
                "provider": "GoPay",
                "account_name": "Dompet harian",
                "opening_balance": "0",
            },
        )
        conn = sqlite3.connect(app.config["DATABASE"])
        destination_id = conn.execute(
            "SELECT id FROM financial_accounts WHERE provider = 'GoPay'"
        ).fetchone()[0]
        conn.close()
        token = self.csrf_token(self.client)
        today = date.today().isoformat()
        income = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json={
                "title": "Saldo GoPay",
                "type": "income",
                "category": "Pemasukan",
                "amount": 1000,
                "date": today,
                "account_id": destination_id,
            },
        )
        self.assertEqual(income.status_code, 201)

        rejected_delete = self.client.post(
            f"/accounts/{destination_id}/delete",
            data={"csrf_token": token},
            follow_redirects=True,
        )
        self.assertIn(b"Saldo akun harus Rp 0", rejected_delete.data)

        expense = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json={
                "title": "Belanja GoPay",
                "type": "expense",
                "category": "Belanja",
                "amount": 1000,
                "date": today,
                "account_id": destination_id,
            },
        )
        self.assertEqual(expense.status_code, 201)
        source_income = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json={
                "title": "Saldo sumber",
                "type": "income",
                "category": "Pemasukan",
                "amount": 5000,
                "date": today,
                "account_id": source_id,
            },
        )
        self.assertEqual(source_income.status_code, 201)
        for from_id, to_id, note in (
            (source_id, destination_id, "Masuk GoPay"),
            (destination_id, source_id, "Keluar GoPay"),
        ):
            transfer = self.client.post(
                "/accounts/transfers",
                headers={"X-CSRF-Token": token},
                json={
                    "from_account_id": str(from_id),
                    "to_account_id": str(to_id),
                    "amount": "1000",
                    "transfer_date": today,
                    "note": note,
                },
            )
            self.assertEqual(transfer.status_code, 201)
        default_response = self.client.post(
            f"/accounts/{destination_id}/default",
            data={"csrf_token": token},
        )
        self.assertEqual(default_response.status_code, 302)
        deleted = self.client.post(
            f"/accounts/{destination_id}/delete",
            data={"csrf_token": token},
            follow_redirects=True,
        )
        self.assertIn(b"Histori transaksi dan transfer tetap tersimpan", deleted.data)

        dashboard = self.client.get("/api/dashboard").get_json()
        self.assertEqual(len(dashboard["accounts"]), 1)
        self.assertTrue(dashboard["accounts"][0]["is_default"])
        self.assertEqual(dashboard["accounts"][0]["id"], source_id)
        history = self.client.get(
            f"/transactions?start_date={today}&end_date={today}"
        )
        self.assertIn(b"Saldo GoPay", history.data)
        self.assertIn(b"Belanja GoPay", history.data)
        self.assertIn(b"Masuk GoPay", history.data)
        self.assertIn(b"Keluar GoPay", history.data)
        new_transaction = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json={
                "title": "Tidak boleh tercatat",
                "type": "income",
                "category": "Pemasukan",
                "amount": 100,
                "date": today,
                "account_id": destination_id,
            },
        )
        self.assertEqual(new_transaction.status_code, 404)
        archived_transfer = self.client.post(
            "/accounts/transfers",
            headers={"X-CSRF-Token": token},
            json={
                "from_account_id": str(source_id),
                "to_account_id": str(destination_id),
                "amount": "100",
                "transfer_date": today,
            },
        )
        self.assertEqual(archived_transfer.status_code, 404)
        conn = sqlite3.connect(app.config["DATABASE"])
        self.assertIsNotNone(
            conn.execute(
                "SELECT deleted_at FROM financial_accounts WHERE id = ?",
                (destination_id,),
            ).fetchone()[0]
        )
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) FROM transactions WHERE account_id = ?",
                (destination_id,),
            ).fetchone()[0],
            2,
        )
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) FROM financial_transfers "
                "WHERE from_account_id = ? OR to_account_id = ?",
                (destination_id, destination_id),
            ).fetchone()[0],
            2,
        )
        conn.close()

    def test_transfers_appear_in_transaction_history_and_exports(self):
        self.register(self.client, "transfer-history@example.com")
        source_id = self.client.get("/api/dashboard").get_json()["accounts"][0]["id"]
        self.client.post(
            "/accounts",
            data={
                "csrf_token": self.csrf_token(self.client),
                "provider_type": "wallet",
                "provider": "GoPay",
                "account_name": "Dompet harian",
                "opening_balance": "0",
            },
        )
        conn = sqlite3.connect(app.config["DATABASE"])
        destination_id = conn.execute(
            "SELECT id FROM financial_accounts WHERE provider = 'GoPay'"
        ).fetchone()[0]
        conn.close()
        token = self.csrf_token(self.client)
        today = date.today().isoformat()
        income = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json={
                "title": "Saldo untuk transfer",
                "type": "income",
                "category": "Pemasukan",
                "amount": 50000,
                "date": today,
                "account_id": source_id,
            },
        )
        self.assertEqual(income.status_code, 201)
        transfer = self.client.post(
            "/accounts/transfers",
            headers={"X-CSRF-Token": token},
            json={
                "from_account_id": str(source_id),
                "to_account_id": str(destination_id),
                "amount": "20000",
                "transfer_date": today,
                "note": "Pindah saldo harian",
            },
        )
        self.assertEqual(transfer.status_code, 201)

        history = self.client.get(
            f"/transactions?start_date={today}&end_date={today}"
        )
        self.assertIn(b"Pindah saldo harian", history.data)
        self.assertIn(b"Test account", history.data)
        self.assertIn(b"GoPay", history.data)
        dashboard = self.client.get("/api/dashboard").get_json()
        self.assertTrue(
            any(
                item["type"] == "transfer"
                and item["title"] == "Pindah saldo harian"
                for item in dashboard["transactions"]
            )
        )
        self.assertEqual(dashboard["summary"]["total_income"], 50000)
        self.assertEqual(dashboard["summary"]["total_expense"], 0)

        csv_response = self.client.get(
            "/api/transactions/export?format=csv"
            f"&start_date={today}&end_date={today}"
        )
        csv_text = csv_response.data.decode("utf-8-sig")
        self.assertIn("Pindah saldo harian", csv_text)
        self.assertIn("Transfer", csv_text)
        self.assertIn("Test account · Akun tes → GoPay · Dompet harian", csv_text)
        pdf_response = self.client.get(
            "/api/transactions/export?format=pdf"
            f"&start_date={today}&end_date={today}"
        )
        self.assertEqual(pdf_response.status_code, 200)
        self.assertTrue(pdf_response.data.startswith(b"%PDF-"))

    def test_expense_that_exceeds_account_balance_is_rejected(self):
        self.register(self.client, "negative-balance@example.com")
        account_id = self.client.get("/api/dashboard").get_json()["accounts"][0]["id"]
        response = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": self.csrf_token(self.client)},
            json={
                "title": "Pengeluaran saldo minus",
                "type": "expense",
                "category": "Lainnya",
                "amount": 2000,
                "date": date.today().isoformat(),
                "account_id": account_id,
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Saldo rekening tidak cukup", response.get_json()["error"])
        self.assertIn("Tersedia: Rp 0", response.get_json()["error"])
        account = self.client.get("/api/dashboard").get_json()["accounts"][0]
        self.assertEqual(account["balance"], 0)
        conn = sqlite3.connect(app.config["DATABASE"])
        transaction_count = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE account_id = ?",
            (account_id,),
        ).fetchone()[0]
        conn.close()
        self.assertEqual(transaction_count, 0)

    def test_dashboard_total_income_combines_accounts_and_all_dates(self):
        self.register(self.client, "income-total@example.com")
        source_id = self.client.get("/api/dashboard").get_json()["accounts"][0]["id"]
        self.client.post(
            "/accounts",
            data={
                "csrf_token": self.csrf_token(self.client),
                "provider_type": "wallet",
                "provider": "GoPay",
                "account_name": "GoPay utama",
                "opening_balance": "0",
            },
        )
        conn = sqlite3.connect(app.config["DATABASE"])
        wallet_id = conn.execute(
            "SELECT id FROM financial_accounts WHERE provider = 'GoPay'"
        ).fetchone()[0]
        conn.close()
        csrf = self.csrf_token(self.client)
        for title, account_id, amount, transaction_date in (
            ("Pemasukan lama", source_id, 200000, date.today() - timedelta(days=40)),
            ("Pemasukan dompet", wallet_id, 50000, date.today()),
        ):
            response = self.client.post(
                "/api/transactions",
                headers={"X-CSRF-Token": csrf},
                json={
                    "title": title,
                    "type": "income",
                    "category": "Pemasukan",
                    "amount": amount,
                    "date": transaction_date.isoformat(),
                    "account_id": account_id,
                },
            )
            self.assertEqual(response.status_code, 201)

        summary = self.client.get("/api/dashboard").get_json()["summary"]
        self.assertEqual(summary["total_income"], 50000)
        self.assertEqual(summary["all_time_income"], 250000)

    def create_shared_savings(self, client, name="Liburan", target=100000):
        response = client.post(
            "/shared-savings",
            data={
                "csrf_token": self.csrf_token(client),
                "name": name,
                "target_amount": str(target),
            },
        )
        self.assertEqual(response.status_code, 302)
        match = re.search(r"/shared-savings/(\d+)$", response.location)
        self.assertIsNotNone(match)
        return int(match.group(1))

    def create_shared_savings_invite(self, client, group_id):
        response = client.post(
            f"/shared-savings/{group_id}/invite",
            data={"csrf_token": self.csrf_token(client)},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        match = re.search(
            rb'id="sharedSavingsInviteLink" type="text" readonly value="([^"]+)"',
            response.data,
        )
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def test_registration_login_and_protected_dashboard(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.location)
        self.assertEqual(self.client.get("/ai-assistant").status_code, 302)
        self.assertEqual(self.client.get("/transactions").status_code, 302)

        self.register(self.client, "first@example.com")
        dashboard = self.client.get("/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"first@example.com", dashboard.data)
        self.assertIn(
            f'id="txDate" value="{date.today().isoformat()}" '
            f'max="{date.today().isoformat()}"'.encode(),
            dashboard.data,
        )
        self.assertIn(b'openExportModal()', dashboard.data)
        self.assertIn(b'href="/transactions"', dashboard.data)
        self.assertIn(b"Lihat semua", dashboard.data)
        self.assertIn("Histori Transaksi".encode(), dashboard.data)
        self.assertNotIn("Transaksi Terbaru".encode(), dashboard.data)
        self.assertNotIn("+ Tambah →".encode(), dashboard.data)
        self.assertIn(b'id="exportFormat"', dashboard.data)
        self.assertIn(b'id="exportRangeButton"', dashboard.data)
        self.assertIn(b'id="exportStartDate"', dashboard.data)
        self.assertIn(b'id="exportEndDate"', dashboard.data)
        self.assertIn(b'<option value="transfer">Transfer antar-akun</option>', dashboard.data)
        self.assertIn(b'id="txTransferFromId"', dashboard.data)
        self.assertIn(b'id="txTransferToId"', dashboard.data)
        self.assertIn(b'id="goalReminderForm"', dashboard.data)
        self.assertIn(b'class="sidebar-toggle"', dashboard.data)
        self.assertIn(b'class="sidebar-theme-toggle', dashboard.data)
        self.assertNotIn(b'id="goalMonthlyContribution"', dashboard.data)
        self.assertNotIn(b'id="aiChatForm"', dashboard.data)
        self.assertNotIn(b'id="settingsModal"', dashboard.data)
        self.assertIn(b'href="/account-settings"', dashboard.data)
        self.assertIn(b'aria-label="Profil dan pengaturan akun"', dashboard.data)
        self.assertNotIn("Pengaturan Akun".encode(), dashboard.data)
        ai_page = self.client.get("/ai-assistant")
        self.assertEqual(ai_page.status_code, 200)
        self.assertIn(b'id="aiChatForm"', ai_page.data)
        self.assertIn(b'class="sidebar-toggle"', ai_page.data)
        self.assertIn(b'class="sidebar-theme-toggle', ai_page.data)
        self.assertIn(b'href="/account-settings"', ai_page.data)
        self.assertIn(b'aria-label="Profil dan pengaturan akun"', ai_page.data)
        transactions_page = self.client.get("/transactions")
        self.assertIn(b'aria-label="Profil dan pengaturan akun"', transactions_page.data)
        self.assertNotIn("Pengaturan Akun".encode(), transactions_page.data)
        settings_page = self.client.get("/account-settings")
        self.assertEqual(settings_page.status_code, 200)
        self.assertIn("<h2".encode(), settings_page.data)
        self.assertIn(">Profil</h2>".encode(), settings_page.data)
        self.assertIn(b"js/account-settings.js?v=3", settings_page.data)
        self.assertIn(b"css/style.css?v=18", settings_page.data)
        self.assertIn(b'aria-current="page" aria-label="Profil dan pengaturan akun"', settings_page.data)
        self.assertIn(b'id="accountNameForm"', settings_page.data)
        self.assertEqual(settings_page.data.count(b'data-animal-avatar='), len(ANIMAL_AVATARS))
        self.assertIn(b'id="animalAvatarForm"', settings_page.data)
        self.assertIn(b'id="salaryAllocationForm"', settings_page.data)
        self.assertIn(b'id="accountPasswordForm"', settings_page.data)
        self.assertIn(b'id="deleteAccountDataForm"', settings_page.data)
        self.assertIn(b'id="deleteAccountForm"', settings_page.data)

        token = self.csrf_token(self.client)
        self.client.post("/logout", data={"csrf_token": token})
        login_page = self.client.get("/login")
        login_token = re.search(
            rb'name="csrf_token" value="([^"]+)"', login_page.data
        ).group(1).decode()
        response = self.client.post(
            "/login",
            data={
                "csrf_token": login_token,
                "email": "FIRST@example.com",
                "password": "secure-pass-123",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get("/api/dashboard").status_code, 200)

    def test_login_accepts_username_identifier(self):
        conn = sqlite3.connect(app.config["DATABASE"])
        conn.execute(
            "INSERT INTO users (email, password_hash, name) VALUES (?, ?, ?)",
            ("admin", generate_password_hash("admin123"), "admin"),
        )
        conn.commit()
        conn.close()

        login_page = self.client.get("/login")
        self.assertIn(b'Username atau email', login_page.data)
        self.assertIn(b'type="text"', login_page.data)
        response = self.client.post(
            "/login",
            data={
                "csrf_token": self.csrf_token(self.client),
                "email": "admin",
                "password": "admin123",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get("/api/dashboard").status_code, 200)

    def test_wsgi_initializes_database_and_provisions_admin(self):
        with patch.dict(
            os.environ,
            {"ADMIN_USERNAME": "admin", "ADMIN_PASSWORD": "secure-pass-123"},
        ):
            import importlib
            import wsgi

            importlib.reload(wsgi)

        login_page = self.client.get("/login")
        token = re.search(
            rb'name="csrf_token" value="([^"]+)"', login_page.data
        ).group(1).decode()
        response = self.client.post(
            "/login",
            data={
                "csrf_token": token,
                "email": "admin",
                "password": "secure-pass-123",
            },
        )

        self.assertEqual(response.status_code, 302)
        conn = sqlite3.connect(app.config["DATABASE"])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0], 1)
        conn.close()

    def test_animal_avatar_can_be_saved_and_invalid_choices_are_rejected(self):
        self.register(self.client, "avatar@example.com")
        settings_page = self.client.get("/account-settings")
        self.assertEqual(settings_page.data.count(b'data-animal-avatar='), len(ANIMAL_AVATARS))
        token = self.csrf_token(self.client)

        response = self.client.post(
            "/api/settings/avatar",
            headers={"X-CSRF-Token": token},
            json={"avatar": "fox"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["avatar"], "fox")
        settings_page = self.client.get("/account-settings")
        self.assertRegex(
            settings_page.data,
            rb'data-animal-avatar="fox"\s+aria-pressed="true"',
        )
        self.assertIn(
            'aria-label="Avatar hewan Rubah"'.encode(),
            self.client.get("/").data,
        )
        self.assertIn("🦊".encode(), self.client.get("/").data)

        invalid_response = self.client.post(
            "/api/settings/avatar",
            headers={"X-CSRF-Token": token},
            json={"avatar": "dragon"},
        )
        self.assertEqual(invalid_response.status_code, 400)
        conn = sqlite3.connect(app.config["DATABASE"])
        saved_avatar = conn.execute(
            "SELECT avatar FROM users WHERE email = ?",
            ("avatar@example.com",),
        ).fetchone()[0]
        conn.close()
        self.assertEqual(saved_avatar, "fox")

    def test_legacy_user_table_migrates_avatar_column(self):
        legacy_database = os.path.join(self.temp_dir.name, "legacy.db")
        conn = sqlite3.connect(legacy_database)
        conn.execute(
            "CREATE TABLE users ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "email TEXT NOT NULL COLLATE NOCASE UNIQUE, "
            "password_hash TEXT NOT NULL, "
            "name TEXT NOT NULL DEFAULT '')"
        )
        conn.execute(
            "INSERT INTO users (email, password_hash, name) VALUES (?, ?, ?)",
            ("legacy-avatar@example.com", "hash", "Legacy"),
        )
        conn.commit()
        conn.close()

        original_database = app.config["DATABASE"]
        app.config["DATABASE"] = legacy_database
        try:
            init_db()
        finally:
            app.config["DATABASE"] = original_database

        conn = sqlite3.connect(legacy_database)
        avatar = conn.execute(
            "SELECT avatar FROM users WHERE email = ?",
            ("legacy-avatar@example.com",),
        ).fetchone()[0]
        conn.close()
        self.assertEqual(avatar, "cat")

    def test_pwa_manifest_worker_and_page_metadata(self):
        manifest_response = self.client.get("/static/manifest.webmanifest")
        self.assertEqual(manifest_response.status_code, 200)
        self.assertEqual(manifest_response.mimetype, "application/manifest+json")
        manifest = json.loads(manifest_response.data)
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["start_url"], "/")
        for icon in manifest["icons"]:
            icon_response = self.client.get(icon["src"])
            self.assertEqual(icon_response.status_code, 200)
            self.assertTrue(icon_response.data.startswith(b"\x89PNG\r\n\x1a\n"))
            icon_response.close()
        manifest_response.close()

        service_worker = self.client.get("/service-worker.js")
        self.assertEqual(service_worker.status_code, 200)
        self.assertIn("no-cache", service_worker.headers["Cache-Control"])
        self.assertIn(b'addEventListener("fetch"', service_worker.data)
        self.assertIn(b'myfinance-static-v19', service_worker.data)
        service_worker.close()

        login_page = self.client.get("/login")
        self.assertIn(b'rel="manifest"', login_page.data)
        self.assertIn(b"js/pwa.js", login_page.data)
        self.register(self.client, "pwa-user@example.com")
        dashboard = self.client.get("/")
        self.assertIn(b'data-pwa-install', dashboard.data)
        self.assertIn(b"dashboard-mobile-actions", dashboard.data)
        self.assertIn(b"dashboardTotalBalance", dashboard.data)
        self.assertIn(b"dashboard-welcome-avatar", dashboard.data)
        self.assertIn(b"css/style.css?v=18", dashboard.data)
        self.assertIn(b"Transaksi Terakhir", dashboard.data)
        self.assertIn(b"dashboardTransactionSheetHandle", dashboard.data)
        self.assertIn(b"openTxModal('income')", dashboard.data)
        self.assertNotIn(b"dashboardAccountSection", dashboard.data)
        self.assertNotIn(b"financialAccountsOverview", dashboard.data)
        self.assertIn(b"js/dashboard.js?v=12", dashboard.data)

    def test_accounts_cannot_read_each_others_transactions(self):
        first_client = app.test_client()
        self.register(first_client, "first@example.com")
        first_client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": self.csrf_token(first_client)},
            json={
                "title": "Private transaction",
                "type": "income",
                "category": "Pemasukan",
                "amount": 50000,
                "date": "2026-12-01",
            },
        )

        second_client = app.test_client()
        self.register(second_client, "second@example.com")
        data = second_client.get("/api/dashboard").get_json()
        self.assertEqual(data["transactions"], [])
        self.assertEqual(data["summary"]["total_expense"], 0)

    def test_api_requires_login_and_csrf_token(self):
        self.assertEqual(self.client.get("/api/dashboard").status_code, 401)
        self.register(self.client, "first@example.com")
        response = self.client.post(
            "/api/transactions",
            json={"title": "No CSRF", "amount": 10},
        )
        self.assertEqual(response.status_code, 400)

    def test_account_name_and_password_can_be_updated(self):
        self.register(self.client, "first@example.com")
        token = self.csrf_token(self.client)

        response = self.client.post(
            "/api/settings/name",
            headers={"X-CSRF-Token": token},
            json={"name": "Nama Baru"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Halo, Nama Baru!", self.client.get("/").data)
        self.assertEqual(
            self.client.post(
                "/api/settings/name",
                headers={"X-CSRF-Token": token},
                json={"name": " "},
            ).status_code,
            400,
        )

        response = self.client.post(
            "/api/settings/password",
            headers={"X-CSRF-Token": token},
            json={
                "current_password": "wrong-password",
                "new_password": "new-secure-pass-456",
                "password_confirmation": "new-secure-pass-456",
            },
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            "/api/settings/password",
            headers={"X-CSRF-Token": token},
            json={
                "current_password": "secure-pass-123",
                "new_password": "new-secure-pass-456",
                "password_confirmation": "new-secure-pass-456",
            },
        )
        self.assertEqual(response.status_code, 200)

        self.client.post("/logout", data={"csrf_token": token})
        login_page = self.client.get("/login")
        login_token = re.search(
            rb'name="csrf_token" value="([^"]+)"', login_page.data
        ).group(1).decode()
        login_response = self.client.post(
            "/login",
            data={
                "csrf_token": login_token,
                "email": "first@example.com",
                "password": "new-secure-pass-456",
            },
        )
        self.assertEqual(login_response.status_code, 302)

    def test_clear_financial_data_requires_confirmation_and_is_account_scoped(self):
        first_client = app.test_client()
        self.register(first_client, "first@example.com")
        first_token = self.csrf_token(first_client)
        first_client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": first_token},
            json={
                "title": "First account income",
                "type": "income",
                "category": "Pemasukan",
                "amount": 100000,
                "date": date.today().isoformat(),
            },
        )
        first_client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": first_token},
            json={
                "title": "First account expense",
                "type": "expense",
                "category": "Lainnya",
                "amount": 50000,
                "date": date.today().isoformat(),
            },
        )
        first_client.post(
            "/api/goals",
            headers={"X-CSRF-Token": first_token},
            json={"name": "First goal", "current_amount": 0, "target_amount": 100000},
        )
        first_client.post(
            "/accounts",
            data={
                "csrf_token": first_token,
                "provider_type": "bank",
                "provider": "Bank Mandiri",
                "account_name": "Mandiri",
                "opening_balance": "0",
            },
        )
        conn = sqlite3.connect(app.config["DATABASE"])
        account_ids = conn.execute(
            "SELECT id FROM financial_accounts WHERE user_id = "
            "(SELECT id FROM users WHERE email = ?) ORDER BY id",
            ("first@example.com",),
        ).fetchall()
        conn.close()
        transfer = first_client.post(
            "/accounts/transfers",
            data={
                "csrf_token": first_token,
                "from_account_id": str(account_ids[0][0]),
                "to_account_id": str(account_ids[1][0]),
                "amount": "10000",
                "transfer_date": date.today().isoformat(),
            },
        )
        self.assertEqual(transfer.status_code, 302)

        second_client = app.test_client()
        self.register(second_client, "second@example.com")
        second_token = self.csrf_token(second_client)
        second_client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": second_token},
            json={
                "title": "Second account funds",
                "type": "income",
                "category": "Pemasukan",
                "amount": 75000,
                "date": date.today().isoformat(),
            },
        )
        second_client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": second_token},
            json={
                "title": "Second account expense",
                "type": "expense",
                "category": "Lainnya",
                "amount": 75000,
                "date": date.today().isoformat(),
            },
        )

        rejected = first_client.post(
            "/api/settings/data",
            headers={"X-CSRF-Token": first_token},
            json={"current_password": "secure-pass-123", "confirmation": "hapus"},
        )
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(
            len(first_client.get("/api/dashboard").get_json()["transactions"]), 3
        )
        wrong_password = first_client.post(
            "/api/settings/data",
            headers={"X-CSRF-Token": first_token},
            json={"current_password": "wrong-password", "confirmation": "HAPUS"},
        )
        self.assertEqual(wrong_password.status_code, 400)
        self.assertEqual(
            len(first_client.get("/api/dashboard").get_json()["transactions"]), 3
        )

        cleared = first_client.post(
            "/api/settings/data",
            headers={"X-CSRF-Token": first_token},
            json={"current_password": "secure-pass-123", "confirmation": "HAPUS"},
        )
        self.assertEqual(cleared.status_code, 200)
        self.assertIn("rekening bank/dompet digital", cleared.get_json()["message"])
        self.assertEqual(
            first_client.get("/api/dashboard").get_json()["transactions"], []
        )
        self.assertEqual(
            second_client.get("/api/dashboard").get_json()["transactions"][0]["title"],
            "Second account expense",
        )
        self.assertEqual(
            len(first_client.get("/api/dashboard").get_json()["goals"]), 0
        )
        conn = sqlite3.connect(app.config["DATABASE"])
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) FROM financial_accounts "
                "WHERE user_id = (SELECT id FROM users WHERE email = ?)",
                ("first@example.com",),
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) FROM financial_accounts "
                "WHERE user_id = (SELECT id FROM users WHERE email = ?)",
                ("second@example.com",),
            ).fetchone()[0],
            1,
        )
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) FROM financial_transfers WHERE user_id = "
                "(SELECT id FROM users WHERE email = ?)",
                ("first@example.com",),
            ).fetchone()[0],
            0,
        )
        conn.close()

    def test_account_deletion_requires_password_confirmation_and_removes_account(self):
        self.register(self.client, "delete@example.com")
        token = self.csrf_token(self.client)
        self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json={
                "title": "Funds to spend",
                "type": "income",
                "category": "Pemasukan",
                "amount": 5000,
                "date": date.today().isoformat(),
            },
        )
        self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json={
                "title": "Expense to delete",
                "type": "expense",
                "category": "Lainnya",
                "amount": 5000,
                "date": date.today().isoformat(),
            },
        )
        self.client.post(
            "/api/goals",
            headers={"X-CSRF-Token": token},
            json={"name": "Goal to delete", "current_amount": 0, "target_amount": 100000},
        )

        invalid_confirmation = self.client.post(
            "/api/settings/account",
            headers={"X-CSRF-Token": token},
            json={
                "current_password": "secure-pass-123",
                "confirmation": "HAPUS",
            },
        )
        self.assertEqual(invalid_confirmation.status_code, 400)
        wrong_password = self.client.post(
            "/api/settings/account",
            headers={"X-CSRF-Token": token},
            json={
                "current_password": "wrong-password",
                "confirmation": "HAPUS AKUN",
            },
        )
        self.assertEqual(wrong_password.status_code, 400)
        self.assertEqual(self.client.get("/").status_code, 200)

        deleted = self.client.post(
            "/api/settings/account",
            headers={"X-CSRF-Token": token},
            json={
                "current_password": "secure-pass-123",
                "confirmation": "HAPUS AKUN",
            },
        )
        self.assertEqual(deleted.status_code, 200)
        self.assertIn("berhasil dihapus".encode(), deleted.data)
        with self.client.session_transaction() as session:
            self.assertNotIn("user_id", session)
        self.assertEqual(self.client.get("/").status_code, 302)

        conn = sqlite3.connect(app.config["DATABASE"])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0], 0)
        self.assertEqual(
            conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0], 0
        )
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM goals").fetchone()[0], 0)
        self.assertEqual(
            conn.execute("SELECT COUNT(*) FROM salary_allocations").fetchone()[0],
            0,
        )
        conn.close()

    def test_account_deletion_is_blocked_while_in_shared_savings(self):
        self.register(self.client, "group-member@example.com")
        group_id = self.create_shared_savings(
            self.client, "Grup yang aktif", 100000
        )
        response = self.client.post(
            "/api/settings/account",
            headers={"X-CSRF-Token": self.csrf_token(self.client)},
            json={
                "current_password": "secure-pass-123",
                "confirmation": "HAPUS AKUN",
            },
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn("Grup yang aktif", response.get_json()["error"])
        self.assertEqual(
            self.client.get(f"/shared-savings/{group_id}").status_code, 200
        )

    def test_account_deletion_preserves_legacy_shared_savings_history(self):
        self.register(self.client, "deleted-member@example.com")
        owner = app.test_client()
        self.register(owner, "history-owner@example.com")
        group_id = self.create_shared_savings(owner, "Riwayat bersama", 100000)

        conn = sqlite3.connect(app.config["DATABASE"])
        deleted_user_id = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            ("deleted-member@example.com",),
        ).fetchone()[0]
        owner_user_id = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            ("history-owner@example.com",),
        ).fetchone()[0]
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("DROP TABLE shared_savings_contributions")
        conn.execute("DROP TABLE shared_savings_withdrawals")
        conn.executescript("""
            CREATE TABLE shared_savings_contributions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shared_savings_id INTEGER NOT NULL
                    REFERENCES shared_savings(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id),
                transaction_id INTEGER UNIQUE REFERENCES transactions(id),
                amount INTEGER NOT NULL,
                contributed_on TEXT NOT NULL
            );
            CREATE TABLE shared_savings_withdrawals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shared_savings_id INTEGER NOT NULL
                    REFERENCES shared_savings(id) ON DELETE CASCADE,
                requested_by_user_id INTEGER NOT NULL REFERENCES users(id),
                amount INTEGER NOT NULL CHECK(amount > 0),
                status TEXT NOT NULL
                    CHECK(status IN ('pending', 'approved', 'rejected', 'cancelled')),
                requested_at TEXT NOT NULL,
                resolved_by_user_id INTEGER REFERENCES users(id),
                resolved_at TEXT,
                transaction_id INTEGER UNIQUE REFERENCES transactions(id)
            );
        """)
        conn.execute(
            "INSERT INTO transactions "
            "(user_id, title, date, category, type, amount) "
            "VALUES (?, 'Setoran lama', ?, 'Tabungan Bersama', 'expense', 5000)",
            (deleted_user_id, date.today().isoformat()),
        )
        contribution_transaction_id = conn.execute(
            "SELECT last_insert_rowid()"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO transactions "
            "(user_id, title, date, category, type, amount) "
            "VALUES (?, 'Penarikan lama', ?, 'Pemasukan', 'income', 2000)",
            (deleted_user_id, date.today().isoformat()),
        )
        withdrawal_transaction_id = conn.execute(
            "SELECT last_insert_rowid()"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO shared_savings_contributions "
            "(shared_savings_id, user_id, transaction_id, amount, contributed_on) "
            "VALUES (?, ?, ?, 5000, ?)",
            (
                group_id,
                deleted_user_id,
                contribution_transaction_id,
                date.today().isoformat(),
            ),
        )
        conn.execute(
            "INSERT INTO shared_savings_withdrawals "
            "(shared_savings_id, requested_by_user_id, amount, status, requested_at, "
            "resolved_by_user_id, resolved_at, transaction_id) "
            "VALUES (?, ?, 2000, 'approved', ?, ?, ?, ?)",
            (
                group_id,
                deleted_user_id,
                date.today().isoformat(),
                owner_user_id,
                date.today().isoformat(),
                withdrawal_transaction_id,
            ),
        )
        conn.commit()
        conn.close()

        init_db()

        deleted = self.client.post(
            "/api/settings/account",
            headers={"X-CSRF-Token": self.csrf_token(self.client)},
            json={
                "current_password": "secure-pass-123",
                "confirmation": "HAPUS AKUN",
            },
        )
        self.assertEqual(deleted.status_code, 200)

        conn = sqlite3.connect(app.config["DATABASE"])
        contribution = conn.execute(
            "SELECT user_id, contributor_name, transaction_id, amount "
            "FROM shared_savings_contributions WHERE shared_savings_id = ?",
            (group_id,),
        ).fetchone()
        withdrawal = conn.execute(
            "SELECT requested_by_user_id, requester_name, transaction_id, amount, status "
            "FROM shared_savings_withdrawals WHERE shared_savings_id = ?",
            (group_id,),
        ).fetchone()
        group_balance = conn.execute(
            "SELECT "
            "(SELECT COALESCE(SUM(amount), 0) FROM shared_savings_contributions "
            "WHERE shared_savings_id = ?) - "
            "(SELECT COALESCE(SUM(amount), 0) FROM shared_savings_withdrawals "
            "WHERE shared_savings_id = ? AND status = 'approved')",
            (group_id, group_id),
        ).fetchone()[0]
        foreign_key_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
        conn.close()

        self.assertEqual(contribution, (None, "Akun dihapus", None, 5000))
        self.assertEqual(
            withdrawal, (None, "Akun dihapus", None, 2000, "approved")
        )
        self.assertEqual(foreign_key_errors, [])
        self.assertEqual(group_balance, 3000)

    def test_salary_allocation_categories_icons_and_total_are_customizable(self):
        first_client = app.test_client()
        self.register(first_client, "first@example.com")
        first_token = self.csrf_token(first_client)
        custom_allocations = [
            {"label": "Rumah", "percentage": 60, "icon": "🏠"},
            {"label": "Pendidikan", "percentage": 40, "icon": "🎓"},
        ]
        settings_page = first_client.get("/account-settings")
        self.assertGreaterEqual(
            settings_page.data.count(b"data-salary-allocation-icon-option"),
            15,
        )
        response = first_client.post(
            "/api/settings/salary-allocation",
            headers={"X-CSRF-Token": first_token},
            json={"allocations": custom_allocations},
        )
        self.assertEqual(response.status_code, 200)

        invalid = [
            {"label": "Rumah", "percentage": 60, "icon": "🏠"},
            {"label": "Pendidikan", "percentage": 39, "icon": "🎓"},
        ]
        response = first_client.post(
            "/api/settings/salary-allocation",
            headers={"X-CSRF-Token": first_token},
            json={"allocations": invalid},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("tepat 100%", response.get_json()["error"])
        first_client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": first_token},
            json={
                "title": "Income",
                "type": "income",
                "category": "Pemasukan",
                "amount": 1_000_000,
                "date": date.today().isoformat(),
            },
        )
        first_items = first_client.get("/api/dashboard").get_json()["summary"][
            "salary_allocation"
        ]["items"]
        self.assertEqual(
            [
                (item["label"], item["icon"], item["amount"])
                for item in first_items
            ],
            [("Rumah", "🏠", 600_000), ("Pendidikan", "🎓", 400_000)],
        )

        second_client = app.test_client()
        self.register(second_client, "second@example.com")
        second_token = self.csrf_token(second_client)
        second_client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": second_token},
            json={
                "title": "Income",
                "type": "income",
                "category": "Pemasukan",
                "amount": 1_000_000,
                "date": date.today().isoformat(),
            },
        )
        second_items = second_client.get("/api/dashboard").get_json()["summary"][
            "salary_allocation"
        ]["items"]
        self.assertEqual(
            [item["amount"] for item in second_items],
            [25_000, 500_000, 200_000, 100_000, 175_000],
        )

    def test_goal_reminder_notifies_once_per_month_without_recording_deposit(self):
        self.register(self.client, "first@example.com")
        token = self.csrf_token(self.client)
        self.client.post(
            "/api/goals",
            headers={"X-CSRF-Token": token},
            json={
                "name": "Laptop",
                "current_amount": 0,
                "target_amount": 10_000_000,
                "monthly_contribution": 400_000,
                "deposit_day": 10,
            },
        )
        goal = self.client.get("/api/dashboard").get_json()["goals"][0]
        self.assertEqual(goal["monthly_contribution"], 400_000)
        self.assertEqual(goal["deposit_day"], 10)
        invalid_schedule = self.client.post(
            f"/api/goals/{goal['id']}/schedule",
            headers={"X-CSRF-Token": token},
            json={"monthly_contribution": 500_000, "deposit_day": 32},
        )
        self.assertEqual(invalid_schedule.status_code, 400)
        response = self.client.post(
            f"/api/goals/{goal['id']}/schedule",
            headers={"X-CSRF-Token": token},
            json={"monthly_contribution": 500_000, "deposit_day": 10},
        )
        self.assertEqual(response.status_code, 200)

        with patch("app.date") as mocked_date:
            mocked_date.today.return_value = date(2026, 12, 9)
            self.assertEqual(
                self.client.get("/api/notifications").get_json()["notifications"], []
            )
            mocked_date.today.return_value = date(2026, 12, 10)
            notification = self.client.get("/api/notifications").get_json()[
                "notifications"
            ]
            self.assertEqual(len(notification), 1)
            self.assertEqual(notification[0]["amount"], 500_000)
            self.assertEqual(
                self.client.get("/api/notifications").get_json()["notifications"], []
            )
            mocked_date.today.return_value = date(2027, 1, 10)
            self.assertEqual(
                len(self.client.get("/api/notifications").get_json()["notifications"]),
                1,
            )

        updated_goal = self.client.get("/api/dashboard").get_json()["goals"][0]
        self.assertEqual(updated_goal["current_amount"], 0)

    def test_custom_goal_deposit_updates_goal_and_transaction_history(self):
        self.register(self.client, "first@example.com")
        token = self.csrf_token(self.client)
        income = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json={
                "title": "Gaji",
                "type": "income",
                "category": "Pemasukan",
                "amount": 30_000_000,
                "date": date.today().isoformat(),
            },
        )
        self.assertEqual(income.status_code, 201)
        self.client.post(
            "/api/goals",
            headers={"X-CSRF-Token": token},
            json={
                "name": "Laptop",
                "current_amount": 0,
                "target_amount": 30_000_000,
            },
        )
        goal = self.client.get("/api/dashboard").get_json()["goals"][0]
        deposit_date = date.today().isoformat()
        response = self.client.post(
            f"/api/goals/{goal['id']}/save",
            headers={"X-CSRF-Token": token},
            json={"amount": 25_000_000, "date": deposit_date},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["current_amount"], 25_000_000)

        dashboard = self.client.get("/api/dashboard").get_json()
        self.assertEqual(dashboard["goals"][0]["current_amount"], 25_000_000)
        self.assertEqual(dashboard["summary"]["total_income"], 30_000_000)
        self.assertEqual(dashboard["summary"]["total_expense"], 25_000_000)
        self.assertEqual(dashboard["summary"]["balance"], 5_000_000)
        self.assertEqual(dashboard["category_totals"]["Tabungan"], 25_000_000)
        transaction = dashboard["transactions"][0]
        self.assertEqual(transaction["title"], "Setoran tujuan: Laptop")
        self.assertEqual(transaction["date"], deposit_date)
        self.assertEqual(transaction["type"], "expense")
        self.assertEqual(transaction["category"], "Tabungan")
        self.assertEqual(transaction["amount"], 25_000_000)

        too_large = self.client.post(
            f"/api/goals/{goal['id']}/save",
            headers={"X-CSRF-Token": token},
            json={"amount": 5_000_001, "date": deposit_date},
        )
        future_date = self.client.post(
            f"/api/goals/{goal['id']}/save",
            headers={"X-CSRF-Token": token},
            json={
                "amount": 1,
                "date": (date.today() + timedelta(days=1)).isoformat(),
            },
        )
        self.assertEqual(too_large.status_code, 400)
        self.assertEqual(future_date.status_code, 400)
        self.assertEqual(
            len(self.client.get("/api/dashboard").get_json()["transactions"]), 2
        )

    def test_existing_goal_balance_is_recorded_as_initial_savings_transaction(self):
        self.register(self.client, "first@example.com")
        token = self.csrf_token(self.client)
        goal_data = {
            "name": "PC",
            "current_amount": 10_000_000,
            "target_amount": 20_000_000,
        }
        missing_date = self.client.post(
            "/api/goals",
            headers={"X-CSRF-Token": token},
            json=goal_data,
        )
        self.assertEqual(missing_date.status_code, 400)

        initial_date = date.today().isoformat()
        goal_data["current_amount_date"] = initial_date
        self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json={
                "title": "Gaji",
                "type": "income",
                "category": "Pemasukan",
                "amount": 10_000_000,
                "date": initial_date,
            },
        )
        response = self.client.post(
            "/api/goals",
            headers={"X-CSRF-Token": token},
            json=goal_data,
        )
        self.assertEqual(response.status_code, 201)

        dashboard = self.client.get("/api/dashboard").get_json()
        self.assertEqual(dashboard["goals"][0]["current_amount"], 10_000_000)
        initial_transaction = next(
            transaction for transaction in dashboard["transactions"]
            if transaction["title"] == "Setoran awal tujuan: PC"
        )
        self.assertEqual(initial_transaction["date"], initial_date)
        self.assertEqual(initial_transaction["type"], "expense")
        self.assertEqual(initial_transaction["category"], "Tabungan")
        self.assertEqual(initial_transaction["amount"], 10_000_000)
        self.assertEqual(dashboard["summary"]["balance"], 0)

    def test_goal_with_zero_initial_balance_needs_no_income_and_deposits_need_funds(self):
        self.register(self.client, "first@example.com")
        token = self.csrf_token(self.client)
        goal_response = self.client.post(
            "/api/goals",
            headers={"X-CSRF-Token": token},
            json={"name": "Laptop", "current_amount": 0, "target_amount": 100_000},
        )
        self.assertEqual(goal_response.status_code, 201)
        goal = self.client.get("/api/dashboard").get_json()["goals"][0]

        no_funds = self.client.post(
            f"/api/goals/{goal['id']}/save",
            headers={"X-CSRF-Token": token},
            json={"amount": 1, "date": date.today().isoformat()},
        )
        self.assertEqual(no_funds.status_code, 400)
        self.assertIn("Saldo tersedia: Rp 0", no_funds.get_json()["error"])
        self.assertEqual(
            self.client.get("/api/dashboard").get_json()["goals"][0]["current_amount"],
            0,
        )

        self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json={
                "title": "Uang masuk",
                "type": "income",
                "category": "Pemasukan",
                "amount": 10_000,
                "date": date.today().isoformat(),
            },
        )
        too_much_for_balance = self.client.post(
            "/api/goals",
            headers={"X-CSRF-Token": token},
            json={
                "name": "Target mahal",
                "current_amount": 20_000,
                "target_amount": 30_000,
                "current_amount_date": date.today().isoformat(),
            },
        )
        self.assertEqual(too_much_for_balance.status_code, 400)
        self.assertIn(
            "Saldo tersedia: Rp 10.000",
            too_much_for_balance.get_json()["error"],
        )
        self.assertEqual(
            len(self.client.get("/api/dashboard").get_json()["goals"]), 1
        )

    def test_transactions_reject_future_and_invalid_dates(self):
        self.register(self.client, "first@example.com")
        token = self.csrf_token(self.client)
        payload = {
            "title": "Gaji",
            "type": "income",
            "category": "Pemasukan",
            "amount": 1_000_000,
            "date": (date.today() + timedelta(days=1)).isoformat(),
        }
        future_date = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json=payload,
        )
        self.assertEqual(future_date.status_code, 400)
        self.assertIn("masa depan", future_date.get_json()["error"])

        payload["date"] = "2026-02-30"
        invalid_date = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json=payload,
        )
        self.assertEqual(invalid_date.status_code, 400)
        self.assertEqual(
            self.client.get("/api/dashboard").get_json()["transactions"], []
        )

    def test_dashboard_shows_only_five_latest_transactions(self):
        self.register(self.client, "first@example.com")
        token = self.csrf_token(self.client)
        today = date.today()
        funding_date = today - timedelta(days=6)
        funding = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json={
                "title": "Opening funds",
                "type": "income",
                "category": "Pemasukan",
                "amount": 700,
                "date": funding_date.isoformat(),
            },
        )
        self.assertEqual(funding.status_code, 201)
        for days_ago in range(6, -1, -1):
            response = self.client.post(
                "/api/transactions",
                headers={"X-CSRF-Token": token},
                json={
                    "title": f"Transaction {days_ago}",
                    "type": "expense",
                    "category": "Lainnya",
                    "amount": 100,
                    "date": (today - timedelta(days=days_ago)).isoformat(),
                },
            )
            self.assertEqual(response.status_code, 201)

        transactions = self.client.get("/api/dashboard").get_json()["transactions"]
        self.assertEqual(len(transactions), 5)
        self.assertEqual(
            [transaction["title"] for transaction in transactions],
            [f"Transaction {days_ago}" for days_ago in range(5)],
        )

    def test_transaction_history_filters_custom_date_range(self):
        self.register(self.client, "first@example.com")
        token = self.csrf_token(self.client)
        today = date.today()
        older_date = today - timedelta(days=10)
        recent_date = today - timedelta(days=2)
        funding = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": self.csrf_token(self.client)},
            json={
                "title": "Earlier funds",
                "type": "income",
                "category": "Pemasukan",
                "amount": 200,
                "date": (older_date - timedelta(days=1)).isoformat(),
            },
        )
        self.assertEqual(funding.status_code, 201)
        transactions = (
            ("Older transaction", older_date),
            ("Recent transaction", recent_date),
        )
        for title, transaction_date in transactions:
            response = self.client.post(
                "/api/transactions",
                headers={"X-CSRF-Token": token},
                json={
                    "title": title,
                    "type": "expense",
                    "category": "Lainnya",
                    "amount": 100,
                    "date": transaction_date.isoformat(),
                },
            )
            self.assertEqual(response.status_code, 201)

        default_page = self.client.get("/transactions")
        self.assertEqual(default_page.status_code, 200)
        self.assertIn(b"Recent transaction", default_page.data)
        self.assertNotIn(b"Older transaction", default_page.data)
        self.assertIn(
            f'value="{(today - timedelta(days=6)).isoformat()}"'.encode(),
            default_page.data,
        )
        self.assertIn(
            f'value="{today.isoformat()}"'.encode(), default_page.data
        )
        self.assertIn(b'id="transactionStartDate"', default_page.data)
        self.assertIn(b'id="transactionEndDate"', default_page.data)

        other_client = app.test_client()
        self.register(other_client, "second@example.com")
        self.assertNotIn(
            b"Recent transaction",
            other_client.get("/transactions").data,
        )

        selected_range = self.client.get(
            f"/transactions?start_date={older_date.isoformat()}"
            f"&end_date={recent_date.isoformat()}"
        )
        self.assertEqual(selected_range.status_code, 200)
        self.assertIn(b"Older transaction", selected_range.data)
        self.assertIn(b"Recent transaction", selected_range.data)

        self.assertEqual(
            self.client.get("/transactions?start_date=invalid").status_code,
            400,
        )
        self.assertEqual(
            self.client.get(
                "/transactions?start_date=2026-02-30&end_date=2026-03-01"
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.get(
                f"/transactions?start_date={recent_date.isoformat()}"
                f"&end_date={older_date.isoformat()}"
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.get(
                f"/transactions?start_date={today.isoformat()}"
                f"&end_date={(today + timedelta(days=1)).isoformat()}"
            ).status_code,
            400,
        )

    def test_shared_savings_creation_and_pages_render(self):
        self.register(self.client, "owner@example.com")
        group_id = self.create_shared_savings(
            self.client, "Laptop bersama", 2500000
        )

        detail = self.client.get(f"/shared-savings/{group_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b'aria-label="Profil dan pengaturan akun"', detail.data)
        self.assertNotIn("Pengaturan Akun".encode(), detail.data)
        self.assertIn("Laptop bersama".encode(), detail.data)
        self.assertIn("Rp 2.500.000".encode(), detail.data)
        self.assertIn("Buat tautan undangan".encode(), detail.data)
        self.assertIn(b'id="deleteSharedSavingsConfirmation"', detail.data)

        listing = self.client.get("/shared-savings")
        self.assertEqual(listing.status_code, 200)
        self.assertIn(b'aria-label="Profil dan pengaturan akun"', listing.data)
        self.assertNotIn("Pengaturan Akun".encode(), listing.data)
        self.assertNotIn(b'id="deleteSharedSavingsConfirmation"', listing.data)
        self.assertIn(b'href="/shared-savings"', listing.data)
        self.assertIn("Tabungan Bersama".encode(), listing.data)
        self.assertIn(
            f'href="/shared-savings/{group_id}"'.encode(), listing.data
        )
        for page in (
            self.client.get("/"),
            self.client.get("/ai-assistant"),
            self.client.get("/transactions"),
        ):
            self.assertIn(b'href="/shared-savings"', page.data)

    def test_shared_savings_deletion_refunds_contributors_proportionally(self):
        owner = app.test_client()
        self.register(owner, "delete-group-owner@example.com")
        group_id = self.create_shared_savings(owner, "Grup untuk dihapus", 100000)
        invite_url = self.create_shared_savings_invite(owner, group_id)

        member = app.test_client()
        self.register(member, "delete-group-member@example.com")
        member.post(
            invite_url,
            data={"csrf_token": self.csrf_token(member)},
        )
        member_page = member.get(f"/shared-savings/{group_id}")
        self.assertEqual(member_page.status_code, 200)
        self.assertNotIn(b'id="deleteSharedSavingsConfirmation"', member_page.data)

        conn = sqlite3.connect(app.config["DATABASE"])
        owner_id = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            ("delete-group-owner@example.com",),
        ).fetchone()[0]
        member_id = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            ("delete-group-member@example.com",),
        ).fetchone()[0]
        group_transactions = []
        for user_id, title, transaction_type, amount in (
            (
                owner_id,
                "Setoran tabungan bersama: Grup untuk dihapus",
                "expense",
                7000,
            ),
            (
                member_id,
                "Setoran tabungan bersama: Grup untuk dihapus",
                "expense",
                4000,
            ),
            (
                member_id,
                "Penarikan tabungan bersama: Grup untuk dihapus",
                "income",
                2000,
            ),
        ):
            cursor = conn.execute(
                "INSERT INTO transactions "
                "(user_id, title, date, category, type, amount) "
                "VALUES (?, ?, ?, 'Tabungan Bersama', ?, ?)",
                (user_id, title, date.today().isoformat(), transaction_type, amount),
            )
            group_transactions.append(cursor.lastrowid)
        unrelated_cursor = conn.execute(
            "INSERT INTO transactions "
            "(user_id, title, date, category, type, amount) "
            "VALUES (?, 'Transaksi pribadi', ?, 'Lainnya', 'expense', 1234)",
            (member_id, date.today().isoformat()),
        )
        unrelated_transaction_id = unrelated_cursor.lastrowid
        conn.execute(
            "INSERT INTO shared_savings_contributions "
            "(shared_savings_id, user_id, contributor_name, transaction_id, amount, contributed_on) "
            "VALUES (?, ?, 'Pemilik', ?, 7000, ?)",
            (group_id, owner_id, group_transactions[0], date.today().isoformat()),
        )
        conn.execute(
            "INSERT INTO shared_savings_contributions "
            "(shared_savings_id, user_id, contributor_name, transaction_id, amount, contributed_on) "
            "VALUES (?, ?, 'Anggota', ?, 4000, ?)",
            (group_id, member_id, group_transactions[1], date.today().isoformat()),
        )
        conn.execute(
            "INSERT INTO shared_savings_withdrawals "
            "(shared_savings_id, requested_by_user_id, requester_name, amount, status, "
            "requested_at, resolved_by_user_id, resolved_at, transaction_id) "
            "VALUES (?, ?, 'Anggota', 2000, 'approved', ?, ?, ?, ?)",
            (
                group_id,
                member_id,
                date.today().isoformat(),
                owner_id,
                date.today().isoformat(),
                group_transactions[2],
            ),
        )
        conn.execute(
            "INSERT INTO shared_savings_withdrawals "
            "(shared_savings_id, requested_by_user_id, requester_name, amount, status, requested_at) "
            "VALUES (?, ?, 'Anggota', 1000, 'pending', ?)",
            (group_id, member_id, date.today().isoformat()),
        )
        conn.commit()
        conn.close()

        member_delete = member.post(
            f"/shared-savings/{group_id}/delete",
            data={
                "csrf_token": self.csrf_token(member),
                "confirmation": "HAPUS GRUP",
            },
        )
        self.assertEqual(member_delete.status_code, 403)

        wrong_confirmation = owner.post(
            f"/shared-savings/{group_id}/delete",
            data={
                "csrf_token": self.csrf_token(owner),
                "confirmation": "HAPUS",
            },
            follow_redirects=True,
        )
        self.assertIn("Ketik HAPUS GRUP".encode(), wrong_confirmation.data)
        self.assertEqual(owner.get(f"/shared-savings/{group_id}").status_code, 200)

        deleted = owner.post(
            f"/shared-savings/{group_id}/delete",
            data={
                "csrf_token": self.csrf_token(owner),
                "confirmation": "HAPUS GRUP",
            },
        )
        self.assertEqual(deleted.status_code, 302)
        self.assertEqual(deleted.location, "/shared-savings")
        self.assertEqual(member.get(f"/shared-savings/{group_id}").status_code, 404)

        conn = sqlite3.connect(app.config["DATABASE"])
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) FROM shared_savings WHERE id = ?", (group_id,)
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) FROM transactions WHERE id IN (?, ?, ?)",
                group_transactions,
            ).fetchone()[0],
            3,
        )
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) FROM transactions "
                "WHERE id IN (?, ?, ?) AND category = ?",
                (*group_transactions, "Transfer tabungan bersama"),
            ).fetchone()[0],
            3,
        )
        refunds = conn.execute(
            "SELECT user_id, title, category, type, amount FROM transactions "
            "WHERE title = ? ORDER BY user_id",
            ("Pengembalian setoran tabungan bersama: Grup untuk dihapus",),
        ).fetchall()
        self.assertEqual(
            refunds,
            [
                (
                    owner_id,
                    "Pengembalian setoran tabungan bersama: Grup untuk dihapus",
                    "Transfer tabungan bersama",
                    "income",
                    5727,
                ),
                (
                    member_id,
                    "Pengembalian setoran tabungan bersama: Grup untuk dihapus",
                    "Transfer tabungan bersama",
                    "income",
                    3273,
                ),
            ],
        )
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) FROM transactions WHERE id = ?",
                (unrelated_transaction_id,),
            ).fetchone()[0],
            1,
        )
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) FROM shared_savings_invites WHERE shared_savings_id = ?",
                (group_id,),
            ).fetchone()[0],
            0,
        )
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        conn.close()

        owner_dashboard = owner.get("/api/dashboard").get_json()
        owner_transfers = [
            row for row in owner_dashboard["transactions"]
            if row["type"] == "transfer"
        ]
        self.assertEqual(
            {row["title"] for row in owner_transfers},
            {
                "Setoran tabungan bersama: Grup untuk dihapus",
                "Pengembalian setoran tabungan bersama: Grup untuk dihapus",
            },
        )
        self.assertEqual(owner_dashboard["summary"]["total_income"], 0)
        self.assertEqual(owner_dashboard["summary"]["total_expense"], 0)

        member_dashboard = member.get("/api/dashboard").get_json()
        member_transfers = [
            row for row in member_dashboard["transactions"]
            if row["type"] == "transfer"
        ]
        self.assertEqual(
            {row["title"] for row in member_transfers},
            {
                "Setoran tabungan bersama: Grup untuk dihapus",
                "Penarikan tabungan bersama: Grup untuk dihapus",
                "Pengembalian setoran tabungan bersama: Grup untuk dihapus",
            },
        )
        self.assertEqual(member_dashboard["summary"]["total_income"], 0)
        self.assertEqual(member_dashboard["summary"]["total_expense"], 1234)

    def test_shared_savings_invite_registration_and_single_use(self):
        owner = app.test_client()
        self.register(owner, "owner@example.com")
        group_id = self.create_shared_savings(owner)
        invite_url = self.create_shared_savings_invite(owner, group_id)
        token = urlsplit(invite_url).path.rsplit("/", 1)[-1]

        conn = sqlite3.connect(app.config["DATABASE"])
        stored_hash = conn.execute(
            "SELECT token_hash FROM shared_savings_invites "
            "WHERE shared_savings_id = ?",
            (group_id,),
        ).fetchone()[0]
        conn.close()
        self.assertEqual(
            stored_hash, hashlib.sha256(token.encode("utf-8")).hexdigest()
        )
        self.assertNotEqual(stored_hash, token)

        joining_client = app.test_client()
        login_redirect = joining_client.get(invite_url)
        self.assertEqual(login_redirect.status_code, 302)
        self.assertTrue(login_redirect.location.startswith("/login?next="))
        next_path = parse_qs(urlsplit(login_redirect.location).query)["next"][0]
        register_page = joining_client.get(
            f"/register?next={next_path}"
        )
        self.assertEqual(register_page.status_code, 200)
        next_input = re.search(
            rb'name="next" value="([^"]+)"', register_page.data
        ).group(1).decode()
        registration = joining_client.post(
            "/register",
            data={
                "csrf_token": self.csrf_token(joining_client),
                "email": "member@example.com",
                "password": "secure-pass-123",
                "password_confirmation": "secure-pass-123",
                "next": next_input,
            },
        )
        self.assertEqual(registration.status_code, 302)
        self.assertEqual(urlsplit(registration.location).path, urlsplit(invite_url).path)

        invite_page = joining_client.get(invite_url)
        self.assertEqual(invite_page.status_code, 200)
        self.assertIn(b"Gabung ke tabungan ini", invite_page.data)
        joined = joining_client.post(
            invite_url,
            data={"csrf_token": self.csrf_token(joining_client)},
            follow_redirects=True,
        )
        self.assertEqual(joined.status_code, 200)
        self.assertIn("berhasil bergabung".encode(), joined.data)

        outsider = app.test_client()
        self.register(outsider, "outsider@example.com")
        self.assertEqual(outsider.get(invite_url).status_code, 404)
        self.assertEqual(
            outsider.get(f"/shared-savings/{group_id}").status_code, 404
        )

        forbidden_invite = joining_client.post(
            f"/shared-savings/{group_id}/invite",
            data={"csrf_token": self.csrf_token(joining_client)},
        )
        self.assertEqual(forbidden_invite.status_code, 403)

    def test_shared_savings_expired_invite_is_not_usable(self):
        owner = app.test_client()
        self.register(owner, "owner@example.com")
        group_id = self.create_shared_savings(owner)
        invite_url = self.create_shared_savings_invite(owner, group_id)

        conn = sqlite3.connect(app.config["DATABASE"])
        conn.execute(
            "UPDATE shared_savings_invites "
            "SET expires_at = '2000-01-01T00:00:00+00:00' "
            "WHERE shared_savings_id = ?",
            (group_id,),
        )
        conn.commit()
        conn.close()

        member = app.test_client()
        self.register(member, "member@example.com")
        self.assertEqual(member.get(invite_url).status_code, 404)

    def test_shared_savings_contribution_is_a_transfer_not_an_expense(self):
        owner = app.test_client()
        self.register(owner, "owner@example.com")
        group_id = self.create_shared_savings(
            owner, "Dana perjalanan", 50000
        )
        invite_url = self.create_shared_savings_invite(owner, group_id)

        member = app.test_client()
        self.register(member, "member@example.com")
        member_csrf = self.csrf_token(member)
        member.post(
            "/accounts",
            data={
                "csrf_token": member_csrf,
                "provider_type": "wallet",
                "provider": "GoPay",
                "account_name": "Dompet harian",
                "opening_balance": "0",
            },
        )
        conn = sqlite3.connect(app.config["DATABASE"])
        member_wallet_id = conn.execute(
            "SELECT a.id FROM financial_accounts a JOIN users u "
            "ON u.id = a.user_id WHERE u.email = ? AND a.provider = 'GoPay'",
            ("member@example.com",),
        ).fetchone()[0]
        owner_account_id = conn.execute(
            "SELECT a.id FROM financial_accounts a JOIN users u "
            "ON u.id = a.user_id WHERE u.email = ?",
            ("owner@example.com",),
        ).fetchone()[0]
        conn.close()
        joined = member.post(
            invite_url,
            data={"csrf_token": member_csrf},
            follow_redirects=True,
        )
        self.assertEqual(joined.status_code, 200)
        csrf = member_csrf
        income = member.post(
            "/api/transactions",
            headers={"X-CSRF-Token": csrf},
            json={
                "title": "Gaji",
                "type": "income",
                "category": "Gaji",
                "amount": 100000,
                "date": date.today().isoformat(),
                "account_id": member_wallet_id,
            },
        )
        self.assertEqual(income.status_code, 201)
        balance_before_contribution = member.get(
            "/api/dashboard"
        ).get_json()["summary"]["total_balance"]

        contribution = member.post(
            f"/shared-savings/{group_id}/contributions",
            data={
                "csrf_token": csrf,
                "amount": "30000",
                "account_id": str(member_wallet_id),
            },
            follow_redirects=True,
        )
        self.assertEqual(contribution.status_code, 200)
        self.assertIn("Rp 30.000".encode(), contribution.data)

        conn = sqlite3.connect(app.config["DATABASE"])
        transactions = conn.execute(
            "SELECT title, type, category, amount, account_id FROM transactions "
            "WHERE title = ?",
            ("Setoran tabungan bersama: Dana perjalanan",),
        ).fetchall()
        contributions = conn.execute(
            "SELECT amount, transaction_id, financial_account_id "
            "FROM shared_savings_contributions "
            "WHERE shared_savings_id = ?",
            (group_id,),
        ).fetchall()
        conn.close()
        self.assertEqual(
            transactions,
            [
                (
                    "Setoran tabungan bersama: Dana perjalanan",
                    "expense",
                    "Transfer tabungan bersama",
                    30000,
                    member_wallet_id,
                )
            ],
        )
        self.assertEqual(len(contributions), 1)
        self.assertEqual(contributions[0][0], 30000)
        self.assertIsNotNone(contributions[0][1])
        self.assertEqual(contributions[0][2], member_wallet_id)
        member_dashboard = member.get("/api/dashboard").get_json()
        self.assertEqual(member_dashboard["summary"]["total_income"], 100000)
        self.assertEqual(member_dashboard["summary"]["total_expense"], 0)
        self.assertEqual(member_dashboard["summary"]["balance"], 100000)
        self.assertEqual(
            member_dashboard["summary"]["total_balance"],
            balance_before_contribution,
        )
        self.assertEqual(member_dashboard["summary"]["total_balance"], 100000)
        self.assertTrue(
            any(
                row["type"] == "transfer"
                and row["title"] == "Setoran tabungan bersama: Dana perjalanan"
                for row in member_dashboard["transactions"]
            )
        )
        self.assertIn(
            b'id="sharedContributionAccount" name="account_id"', contribution.data
        )
        self.assertIn(
            b'id="sharedWithdrawalAccount" name="account_id"', contribution.data
        )
        self.assertIn(
            b'class="financial-account-card ',
            member.get("/accounts").data,
        )
        foreign_account = member.post(
            f"/shared-savings/{group_id}/contributions",
            data={
                "csrf_token": csrf,
                "amount": "1000",
                "account_id": str(owner_account_id),
            },
            follow_redirects=True,
        )
        self.assertIn(b"milikmu yang masih aktif", foreign_account.data)

        over_target = member.post(
            f"/shared-savings/{group_id}/contributions",
            data={
                "csrf_token": csrf,
                "amount": "20001",
                "account_id": str(member_wallet_id),
            },
            follow_redirects=True,
        )
        self.assertIn(b"melebihi sisa target", over_target.data)
        insufficient_balance = member.post(
            f"/shared-savings/{group_id}/contributions",
            data={
                "csrf_token": csrf,
                "amount": "70001",
                "account_id": str(member_wallet_id),
            },
            follow_redirects=True,
        )
        self.assertIn(b"Saldo bulan ini tidak cukup", insufficient_balance.data)

        owner_csrf = self.csrf_token(owner)
        unauthorized_update = member.post(
            f"/shared-savings/{group_id}/settings",
            data={
                "csrf_token": csrf,
                "name": "Target diubah",
                "target_amount": "50000",
            },
        )
        self.assertEqual(unauthorized_update.status_code, 403)
        lower_target = owner.post(
            f"/shared-savings/{group_id}/settings",
            data={
                "csrf_token": owner_csrf,
                "name": "Dana perjalanan",
                "target_amount": "29999",
            },
            follow_redirects=True,
        )
        self.assertIn(b"tidak boleh lebih kecil", lower_target.data)
        conn = sqlite3.connect(app.config["DATABASE"])
        member_user_id = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            ("member@example.com",),
        ).fetchone()[0]
        conn.close()
        cannot_remove_member = owner.post(
            f"/shared-savings/{group_id}/members/{member_user_id}/remove",
            data={"csrf_token": owner_csrf},
            follow_redirects=True,
        )
        self.assertIn(b"tidak dapat dikeluarkan", cannot_remove_member.data)

    def test_shared_savings_withdrawal_is_a_transfer_not_income(self):
        owner = app.test_client()
        self.register(owner, "owner@example.com")
        group_id = self.create_shared_savings(owner, "Dana bersama", 100000)
        owner_csrf = self.csrf_token(owner)
        owner_income = owner.post(
            "/api/transactions",
            headers={"X-CSRF-Token": owner_csrf},
            json={
                "title": "Gaji pemilik",
                "type": "income",
                "category": "Gaji",
                "amount": 100000,
                "date": date.today().isoformat(),
            },
        )
        self.assertEqual(owner_income.status_code, 201)
        owner_deposit = owner.post(
            f"/shared-savings/{group_id}/contributions",
            data={"csrf_token": owner_csrf, "amount": "50000"},
        )
        self.assertEqual(owner_deposit.status_code, 302)
        owner.post(
            "/accounts",
            data={
                "csrf_token": owner_csrf,
                "provider_type": "wallet",
                "provider": "GoPay",
                "account_name": "Dompet penarikan",
                "opening_balance": "0",
            },
        )
        conn = sqlite3.connect(app.config["DATABASE"])
        owner_wallet_id = conn.execute(
            "SELECT a.id FROM financial_accounts a JOIN users u "
            "ON u.id = a.user_id WHERE u.email = ? AND a.provider = 'GoPay'",
            ("owner@example.com",),
        ).fetchone()[0]
        conn.close()

        member = app.test_client()
        self.register(member, "member@example.com")
        member.post(
            "/accounts",
            data={
                "csrf_token": self.csrf_token(member),
                "provider_type": "wallet",
                "provider": "GoPay",
                "account_name": "Dompet penarikan",
                "opening_balance": "0",
            },
        )
        conn = sqlite3.connect(app.config["DATABASE"])
        member_wallet_id = conn.execute(
            "SELECT a.id FROM financial_accounts a JOIN users u "
            "ON u.id = a.user_id WHERE u.email = ? AND a.provider = 'GoPay'",
            ("member@example.com",),
        ).fetchone()[0]
        conn.close()
        invite_url = self.create_shared_savings_invite(owner, group_id)
        joined = member.post(
            invite_url,
            data={"csrf_token": self.csrf_token(member)},
            follow_redirects=True,
        )
        self.assertEqual(joined.status_code, 200)
        member_balance_before_withdrawal = member.get(
            "/api/dashboard"
        ).get_json()["summary"]["total_balance"]

        member_csrf = self.csrf_token(member)
        request_response = member.post(
            f"/shared-savings/{group_id}/withdrawals",
            data={
                "csrf_token": member_csrf,
                "amount": "20000",
                "account_id": str(member_wallet_id),
            },
            follow_redirects=True,
        )
        self.assertIn(b"menunggu persetujuan", request_response.data)
        self.assertIn(b"Rp 20.000", request_response.data)

        conn = sqlite3.connect(app.config["DATABASE"])
        withdrawal_id, status, withdrawal_account_id = conn.execute(
            "SELECT id, status, financial_account_id FROM shared_savings_withdrawals "
            "WHERE shared_savings_id = ?",
            (group_id,),
        ).fetchone()
        member_user_id = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            ("member@example.com",),
        ).fetchone()[0]
        member_income_count = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id = ? AND type = 'income'",
            (member_user_id,),
        ).fetchone()[0]
        conn.close()
        self.assertEqual(status, "pending")
        self.assertEqual(withdrawal_account_id, member_wallet_id)
        self.assertEqual(member_income_count, 0)

        unauthorized_approval = member.post(
            f"/shared-savings/{group_id}/withdrawals/{withdrawal_id}/approve",
            data={"csrf_token": member_csrf},
        )
        self.assertEqual(unauthorized_approval.status_code, 403)
        pending_removal = owner.post(
            f"/shared-savings/{group_id}/members/{member_user_id}/remove",
            data={"csrf_token": owner_csrf},
            follow_redirects=True,
        )
        self.assertIn(b"menunggu persetujuan", pending_removal.data)

        approved = owner.post(
            f"/shared-savings/{group_id}/withdrawals/{withdrawal_id}/approve",
            data={"csrf_token": owner_csrf},
            follow_redirects=True,
        )
        self.assertIn(b"dicatat sebagai transfer pemohon", approved.data)
        member_dashboard = member.get("/api/dashboard").get_json()
        self.assertEqual(
            member_dashboard["summary"]["total_balance"],
            member_balance_before_withdrawal,
        )
        owner_page = owner.get(f"/shared-savings/{group_id}")
        self.assertIn(b"Rp 30.000", owner_page.data)

        conn = sqlite3.connect(app.config["DATABASE"])
        member_income = conn.execute(
            "SELECT title, category, amount, account_id FROM transactions "
            "WHERE user_id = ? AND type = 'income'",
            (member_user_id,),
        ).fetchall()
        conn.close()
        self.assertEqual(
            member_income,
            [
                (
                    "Penarikan tabungan bersama: Dana bersama",
                    "Transfer tabungan bersama",
                    20000,
                    member_wallet_id,
                )
            ],
        )
        member_dashboard = member.get("/api/dashboard").get_json()
        self.assertEqual(member_dashboard["summary"]["total_income"], 0)
        self.assertEqual(member_dashboard["summary"]["total_expense"], 0)
        self.assertEqual(member_dashboard["summary"]["total_balance"], 50000)
        member_history = member.get("/transactions")
        self.assertIn(b"Penarikan tabungan bersama: Dana bersama", member_history.data)
        self.assertIn(b"Transfer tabungan bersama", member_history.data)
        self.assertIn(b"\xe2\x86\x94 Rp 20.000", member_history.data)

        too_much = member.post(
            f"/shared-savings/{group_id}/withdrawals",
            data={"csrf_token": member_csrf, "amount": "30001"},
            follow_redirects=True,
        )
        self.assertIn(b"Saldo yang dapat ditarik tidak cukup", too_much.data)

        owner_withdrawal = owner.post(
            f"/shared-savings/{group_id}/withdrawals",
            data={
                "csrf_token": owner_csrf,
                "amount": "10000",
                "account_id": str(owner_wallet_id),
            },
            follow_redirects=True,
        )
        self.assertIn(b"Penarikan berhasil dicatat sebagai transfer", owner_withdrawal.data)
        owner_dashboard = owner.get("/api/dashboard").get_json()
        self.assertEqual(owner_dashboard["summary"]["total_income"], 100000)
        self.assertEqual(owner_dashboard["summary"]["total_expense"], 0)
        self.assertEqual(owner_dashboard["summary"]["total_balance"], 80000)
        owner_page = owner.get(f"/shared-savings/{group_id}")
        self.assertIn(b"Rp 20.000", owner_page.data)
        owner_list = owner.get("/shared-savings")
        self.assertIn(b"Rp 20.000", owner_list.data)
        conn = sqlite3.connect(app.config["DATABASE"])
        owner_user_id = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            ("owner@example.com",),
        ).fetchone()[0]
        owner_income = conn.execute(
            "SELECT title, category, amount, account_id FROM transactions "
            "WHERE user_id = ? AND type = 'income' "
            "AND title LIKE 'Penarikan tabungan bersama:%'",
            (owner_user_id,),
        ).fetchall()
        conn.close()
        self.assertEqual(
            owner_income,
            [
                (
                    "Penarikan tabungan bersama: Dana bersama",
                    "Transfer tabungan bersama",
                    10000,
                    owner_wallet_id,
                )
            ],
        )

    def test_shared_savings_withdrawal_can_be_cancelled_or_rejected(self):
        owner = app.test_client()
        self.register(owner, "owner@example.com")
        group_id = self.create_shared_savings(owner, "Dana bersama", 100000)
        owner_csrf = self.csrf_token(owner)
        owner.post(
            "/api/transactions",
            headers={"X-CSRF-Token": owner_csrf},
            json={
                "title": "Gaji pemilik",
                "type": "income",
                "category": "Gaji",
                "amount": 50000,
                "date": date.today().isoformat(),
            },
        )
        owner.post(
            f"/shared-savings/{group_id}/contributions",
            data={"csrf_token": owner_csrf, "amount": "50000"},
        )
        member = app.test_client()
        self.register(member, "member@example.com")
        invite_url = self.create_shared_savings_invite(owner, group_id)
        member.post(
            invite_url,
            data={"csrf_token": self.csrf_token(member)},
        )
        member_csrf = self.csrf_token(member)

        member.post(
            f"/shared-savings/{group_id}/withdrawals",
            data={"csrf_token": member_csrf, "amount": "40000"},
        )
        conn = sqlite3.connect(app.config["DATABASE"])
        first_request_id = conn.execute(
            "SELECT id FROM shared_savings_withdrawals "
            "WHERE shared_savings_id = ?",
            (group_id,),
        ).fetchone()[0]
        conn.close()
        over_reserved = member.post(
            f"/shared-savings/{group_id}/withdrawals",
            data={"csrf_token": member_csrf, "amount": "20000"},
            follow_redirects=True,
        )
        self.assertIn(b"Saldo yang dapat ditarik tidak cukup", over_reserved.data)
        self.assertIn(b"Bisa ditarik: Rp 10.000", owner.get(f"/shared-savings/{group_id}").data)
        cancelled = member.post(
            f"/shared-savings/{group_id}/withdrawals/{first_request_id}/cancel",
            data={"csrf_token": member_csrf},
            follow_redirects=True,
        )
        self.assertIn(b"berhasil dibatalkan", cancelled.data)

        member.post(
            f"/shared-savings/{group_id}/withdrawals",
            data={"csrf_token": member_csrf, "amount": "20000"},
        )
        conn = sqlite3.connect(app.config["DATABASE"])
        second_request_id = conn.execute(
            "SELECT id FROM shared_savings_withdrawals "
            "WHERE shared_savings_id = ? ORDER BY id DESC LIMIT 1",
            (group_id,),
        ).fetchone()[0]
        conn.close()
        rejected = owner.post(
            f"/shared-savings/{group_id}/withdrawals/{second_request_id}/reject",
            data={"csrf_token": owner_csrf},
            follow_redirects=True,
        )
        self.assertIn(b"Permintaan penarikan ditolak", rejected.data)

        conn = sqlite3.connect(app.config["DATABASE"])
        statuses = conn.execute(
            "SELECT status FROM shared_savings_withdrawals "
            "WHERE shared_savings_id = ? ORDER BY id",
            (group_id,),
        ).fetchall()
        income_count = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE type = 'income' "
            "AND title LIKE 'Penarikan tabungan bersama:%'",
        ).fetchone()[0]
        conn.close()
        self.assertEqual(statuses, [("cancelled",), ("rejected",)])
        self.assertEqual(income_count, 0)
        self.assertIn(b"Bisa ditarik: Rp 50.000", owner.get(f"/shared-savings/{group_id}").data)

    def test_transaction_exports_only_include_the_last_30_days(self):
        self.register(self.client, "first@example.com")
        token = self.csrf_token(self.client)
        today = date.today()
        transactions = (
            ("Today", today),
            ("Yesterday", today - timedelta(days=1)),
            ("Oldest included", today - timedelta(days=29)),
            ("Too old", today - timedelta(days=30)),
        )
        funding = self.client.post(
            "/api/transactions",
            headers={"X-CSRF-Token": token},
            json={
                "title": "Earlier funds",
                "type": "income",
                "category": "Pemasukan",
                "amount": 400,
                "date": (today - timedelta(days=31)).isoformat(),
            },
        )
        self.assertEqual(funding.status_code, 201)
        for title, transaction_date in transactions:
            response = self.client.post(
                "/api/transactions",
                headers={"X-CSRF-Token": token},
                json={
                    "title": title,
                    "type": "expense",
                    "category": "Lainnya",
                    "amount": 100,
                    "date": transaction_date.isoformat(),
                },
            )
            self.assertEqual(response.status_code, 201)

        csv_response = self.client.get("/api/transactions/export?format=csv")
        self.assertEqual(csv_response.status_code, 200)
        self.assertIn("text/csv", csv_response.content_type)
        csv_text = csv_response.data.decode("utf-8-sig")
        self.assertIn("Today", csv_text)
        self.assertIn("Yesterday", csv_text)
        self.assertIn("Oldest included", csv_text)
        self.assertNotIn("Too old", csv_text)

        selected_range = self.client.get(
            "/api/transactions/export?format=csv"
            f"&start_date={(today - timedelta(days=1)).isoformat()}"
            f"&end_date={today.isoformat()}"
        )
        selected_text = selected_range.data.decode("utf-8-sig")
        self.assertIn("Today", selected_text)
        self.assertIn("Yesterday", selected_text)
        self.assertNotIn("Oldest included", selected_text)

        too_old_range = self.client.get(
            "/api/transactions/export?format=csv"
            f"&start_date={(today - timedelta(days=30)).isoformat()}"
            f"&end_date={today.isoformat()}"
        )
        future_range = self.client.get(
            "/api/transactions/export?format=csv"
            f"&start_date={today.isoformat()}"
            f"&end_date={(today + timedelta(days=1)).isoformat()}"
        )
        reversed_range = self.client.get(
            "/api/transactions/export?format=csv"
            f"&start_date={today.isoformat()}"
            f"&end_date={(today - timedelta(days=1)).isoformat()}"
        )
        self.assertEqual(too_old_range.status_code, 400)
        self.assertEqual(future_range.status_code, 400)
        self.assertEqual(reversed_range.status_code, 400)

        pdf_response = self.client.get("/api/transactions/export?format=pdf")
        self.assertEqual(pdf_response.status_code, 200)
        self.assertIn("application/pdf", pdf_response.content_type)
        self.assertTrue(pdf_response.data.startswith(b"%PDF-"))

        invalid_format = self.client.get(
            "/api/transactions/export?format=xlsx"
        )
        self.assertEqual(invalid_format.status_code, 400)

        other_client = app.test_client()
        self.register(other_client, "second@example.com")
        other_export = other_client.get("/api/transactions/export?format=csv")
        self.assertNotIn("Today", other_export.data.decode("utf-8-sig"))

    def test_existing_goal_deposit_transactions_are_migrated_to_expense(self):
        self.register(self.client, "first@example.com")
        conn = sqlite3.connect(app.config["DATABASE"])
        conn.execute(
            "INSERT INTO transactions "
            "(user_id, title, date, category, type, amount) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                1,
                "Setoran tujuan: Laptop",
                date.today().isoformat(),
                "Tabungan",
                "income",
                500_000,
            ),
        )
        conn.execute(
            "INSERT INTO transactions "
            "(user_id, title, date, category, type, amount) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                1,
                "Belanja",
                date.today().isoformat(),
                "Tabungan",
                "expense",
                100_000,
            ),
        )
        conn.commit()
        conn.close()

        init_db()
        transactions = self.client.get("/api/dashboard").get_json()["transactions"]
        types_by_title = {item["title"]: item["type"] for item in transactions}
        self.assertEqual(types_by_title["Setoran tujuan: Laptop"], "expense")
        self.assertEqual(types_by_title["Belanja"], "expense")

    def test_first_account_claims_existing_unowned_data(self):
        legacy_database = os.path.join(self.temp_dir.name, "legacy.db")
        app.config["DATABASE"] = legacy_database
        conn = sqlite3.connect(legacy_database)
        conn.executescript("""
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                date TEXT NOT NULL,
                category TEXT NOT NULL,
                type TEXT NOT NULL CHECK(type IN ('income', 'expense')),
                amount INTEGER NOT NULL
            );
            CREATE TABLE goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                icon TEXT DEFAULT '🎯',
                current_amount INTEGER NOT NULL,
                target_amount INTEGER NOT NULL
            );
        """)
        conn.execute(
            "INSERT INTO transactions (title, date, category, type, amount) "
            "VALUES (?, ?, ?, ?, ?)",
            ("Legacy transaction", date.today().isoformat(), "Lainnya", "expense", 20),
        )
        conn.commit()
        conn.close()
        init_db()

        self.register(self.client, "first@example.com")
        dashboard = self.client.get("/api/dashboard").get_json()
        self.assertEqual(dashboard["transactions"][0]["title"], "Legacy transaction")


if __name__ == "__main__":
    unittest.main()
