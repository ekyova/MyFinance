import csv
import hashlib
import io
import math
import os
import re
import secrets
import sqlite3
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from html import escape as html_escape
from flask import (
    Flask, Response, abort, flash, g, jsonify, redirect, render_template,
    request, session, url_for,
)
from urllib.parse import urlsplit
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    DATABASE=os.environ.get(
        "DATABASE_PATH",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "myfinance.db"),
    ),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
)
MONTH_NAMES = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]
MIN_FORECAST_DAYS = 14
SALARY_ALLOCATION = (
    ("Infaq/Sedekah", 2.5, "🤲", "#10B981"),
    ("Kebutuhan", 50, "🧾", "#3B82F6"),
    ("Tabungan", 20, "🐖", "#6366F1"),
    ("Dana darurat", 10, "🛟", "#F59E0B"),
    ("Lainnya", 17.5, "📦", "#94A3B8"),
)
SALARY_ALLOCATION_ICON_OPTIONS = (
    {"icon": "🏠", "name": "Rumah"},
    {"icon": "🛒", "name": "Belanja"},
    {"icon": "🍽️", "name": "Makanan"},
    {"icon": "🚗", "name": "Transportasi"},
    {"icon": "💳", "name": "Kartu"},
    {"icon": "🏦", "name": "Bank"},
    {"icon": "💰", "name": "Uang"},
    {"icon": "🛡️", "name": "Proteksi"},
    {"icon": "🎓", "name": "Pendidikan"},
    {"icon": "🩺", "name": "Kesehatan"},
    {"icon": "💡", "name": "Tagihan"},
    {"icon": "📱", "name": "Digital"},
    {"icon": "✈️", "name": "Liburan"},
    {"icon": "🎁", "name": "Hadiah"},
    {"icon": "🤲", "name": "Donasi"},
    {"icon": "🐷", "name": "Tabungan"},
    {"icon": "🌱", "name": "Investasi"},
    {"icon": "📦", "name": "Lainnya"},
)
SALARY_ALLOCATION_ICON_VALUES = {
    option["icon"] for option in SALARY_ALLOCATION_ICON_OPTIONS
}
SALARY_ALLOCATION_COLORS = (
    "#10B981",
    "#3B82F6",
    "#6366F1",
    "#F59E0B",
    "#94A3B8",
)
DEFAULT_ANIMAL_AVATAR = "cat"
ANIMAL_AVATARS = (
    {"id": "cat", "name": "Kucing", "emoji": "🐱", "background": "#FCE7F3"},
    {"id": "dog", "name": "Anjing", "emoji": "🐶", "background": "#DBEAFE"},
    {"id": "fox", "name": "Rubah", "emoji": "🦊", "background": "#FFEDD5"},
    {"id": "rabbit", "name": "Kelinci", "emoji": "🐰", "background": "#EDE9FE"},
    {"id": "panda", "name": "Panda", "emoji": "🐼", "background": "#E2E8F0"},
    {"id": "frog", "name": "Katak", "emoji": "🐸", "background": "#DCFCE7"},
    {"id": "bear", "name": "Beruang", "emoji": "🐻", "background": "#FEF3C7"},
    {"id": "lion", "name": "Singa", "emoji": "🦁", "background": "#FEF9C3"},
    {"id": "tiger", "name": "Harimau", "emoji": "🐯", "background": "#FECACA"},
    {"id": "penguin", "name": "Penguin", "emoji": "🐧", "background": "#CFFAFE"},
    {"id": "koala", "name": "Koala", "emoji": "🐨", "background": "#E7E5E4"},
    {"id": "monkey", "name": "Monyet", "emoji": "🐵", "background": "#F5D0FE"},
)
ANIMAL_AVATARS_BY_ID = {avatar["id"]: avatar for avatar in ANIMAL_AVATARS}
BANK_PROVIDERS = (
    "Bank Central Asia (BCA)", "Bank Rakyat Indonesia (BRI)", "Bank Mandiri",
    "Mandiri Taspen",
    "Bank Negara Indonesia (BNI)", "Bank Tabungan Negara (BTN)",
    "Bank Syariah Indonesia (BSI)", "CIMB Niaga", "Danamon", "PermataBank",
    "OCBC Indonesia", "Maybank Indonesia", "Bank Panin", "Bank Mega",
    "UOB Indonesia", "DBS Indonesia", "HSBC Indonesia", "Bank Jago",
    "SeaBank Indonesia", "Bank Neo Commerce", "Allo Bank", "Jenius",
    "Bank Saqu", "Superbank", "Bank Raya Indonesia", "Bank Aceh Syariah",
    "Bank Banten", "Bank Bengkulu", "Bank BJB", "Bank BPD DIY", "Bank DKI",
    "Bank Jambi", "Bank Jateng", "Bank Jatim", "Bank Kalbar", "Bank Kalsel",
    "Bank Kalteng", "Bank Kaltimtara", "Bank Lampung", "Bank Maluku Malut",
    "Bank NTB Syariah", "Bank NTT", "Bank Papua", "Bank Nagari",
    "Bank Riau Kepri Syariah", "Bank Sulselbar", "Bank Sultra", "Bank Sulteng",
    "Bank SulutGo", "Bank Sumsel Babel", "Bank Sumut",
)
WALLET_PROVIDERS = (
    "GoPay", "OVO", "DANA", "ShopeePay", "LinkAja", "i.Saku", "Sakuku",
    "DOKU", "AstraPay", "blu by BCA",
)
PROVIDER_LOGO_MARKS = {
    "Bank Mandiri": "M",
    "Mandiri Taspen": "MT",
    "Bank Central Asia (BCA)": "BCA",
    "Bank Rakyat Indonesia (BRI)": "BRI",
    "Bank Negara Indonesia (BNI)": "BNI",
    "Bank Tabungan Negara (BTN)": "BTN",
    "Bank Syariah Indonesia (BSI)": "BSI",
    "Bank BJB": "BJB",
    "Bank BPD DIY": "DIY",
    "Bank DKI": "DKI",
    "GoPay": "GPAY",
    "OVO": "OVO",
    "DANA": "DANA",
    "ShopeePay": "SPAY",
    "LinkAja": "LINK",
    "i.Saku": "ISAKU",
    "Sakuku": "SAKU",
    "DOKU": "DOKU",
    "AstraPay": "ASTRA",
    "blu by BCA": "blu",
}
PROVIDER_LOGO_FILES = {
    "Bank Central Asia (BCA)": "bca.svg",
    "Bank Rakyat Indonesia (BRI)": "bri.svg",
    "Bank Mandiri": "mandiri.svg",
    "Mandiri Taspen": "mandiri-taspen.svg",
    "Bank Negara Indonesia (BNI)": "bni.svg",
    "Bank Tabungan Negara (BTN)": "btn.svg",
    "Bank Syariah Indonesia (BSI)": "bsi.svg",
    "CIMB Niaga": "cimb-niaga.svg",
    "Danamon": "danamon.svg",
    "PermataBank": "permata.svg",
    "OCBC Indonesia": "ocbc-nisp.svg",
    "Maybank Indonesia": "maybank.svg",
    "Bank Panin": "paninbank.svg",
    "Bank Mega": "mega.svg",
    "UOB Indonesia": "uob.svg",
    "DBS Indonesia": "dbs.svg",
    "HSBC Indonesia": "hsbc.svg",
    "Bank Jago": "jago.svg",
    "SeaBank Indonesia": "seabank.svg",
    "Bank Neo Commerce": "bnc.svg",
    "Allo Bank": "allo.svg",
    "Jenius": "jenius.svg",
    "Bank Saqu": "bank-saqu.svg",
    "Superbank": "superbank.svg",
    "Bank Raya Indonesia": "bank-raya.svg",
    "Bank Aceh Syariah": "bank-bpd-aceh.svg",
    "Bank Banten": "bank-bpd-banten.svg",
    "Bank Bengkulu": "bank-bengkulu.svg",
    "Bank BJB": "bank-bjb.svg",
    "Bank BPD DIY": "bank-bpd-diy.svg",
    "Bank DKI": "bank-dki-old.svg",
    "Bank Jambi": "bank-bpd-jambi.svg",
    "Bank Jateng": "bank-bpd-jateng.svg",
    "Bank Jatim": "bank-bpd-jatim.svg",
    "Bank Kalbar": "bank-bpd-kalbar.svg",
    "Bank Kalsel": "bank-bpd-kalsel.svg",
    "Bank Kalteng": "bank-bpd-kalteng.svg",
    "Bank Kaltimtara": "bank-bpd-kalimantan-timur.svg",
    "Bank Lampung": "bank-bpd-lampung.svg",
    "Bank Maluku Malut": "bank-bpd-maluku-malut.svg",
    "Bank NTB Syariah": "bank-bpd-ntb-syariah.svg",
    "Bank NTT": "bank-bpd-ntt.svg",
    "Bank Papua": "bank-bpd-papua.svg",
    "Bank Nagari": "bank-nagari.svg",
    "Bank Riau Kepri Syariah": "bank-bpd-riau-kepri-syariah.svg",
    "Bank Sulselbar": "bank-bpd-sulselbar.svg",
    "Bank Sultra": "bank-bpd-sultra.svg",
    "Bank Sulteng": "bank-bpd-sulteng.svg",
    "Bank SulutGo": "bank-bpd-sulutgo.svg",
    "Bank Sumsel Babel": "bank-bpd-sumsel-babel.svg",
    "Bank Sumut": "bank-bpd-sumut.svg",
    "GoPay": "gopay.svg",
    "OVO": "ovo.svg",
    "DANA": "dana.svg",
    "ShopeePay": "shopee-pay.svg",
    "LinkAja": "linkaja.svg",
    "i.Saku": "i-saku.svg",
    "DOKU": "doku.svg",
    "AstraPay": "astra-pay.svg",
    "blu by BCA": "blu-bca.svg",
}
SHARED_SAVINGS_TRANSFER_CATEGORY = "Transfer tabungan bersama"


def get_db_connection():
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def default_salary_allocations(user_id):
    return [
        (user_id, label, percentage, icon)
        for label, percentage, icon, _ in SALARY_ALLOCATION
    ]


def get_account_balance(conn, user_id, account_id, as_of_date=None):
    date_filter = ""
    date_parameter = []
    if as_of_date is not None:
        date_filter = " AND date <= ?"
        date_parameter = [as_of_date.isoformat()]
    parameters = [user_id, account_id] + date_parameter
    parameters += [user_id, account_id] + date_parameter
    parameters += [user_id, account_id] + date_parameter
    parameters += [user_id, account_id]
    account = conn.execute(
        "SELECT opening_balance + "
        "COALESCE((SELECT SUM(CASE WHEN type = 'income' THEN amount ELSE -amount END) "
        "FROM transactions WHERE user_id = ? AND account_id = ?"
        + date_filter
        + "), 0) + "
        "COALESCE((SELECT SUM(amount) FROM financial_transfers "
        "WHERE user_id = ? AND to_account_id = ?"
        + (" AND transfer_date <= ?" if as_of_date is not None else "")
        + "), 0) - "
        "COALESCE((SELECT SUM(amount) FROM financial_transfers "
        "WHERE user_id = ? AND from_account_id = ?"
        + (" AND transfer_date <= ?" if as_of_date is not None else "")
        + "), 0) AS balance "
        "FROM financial_accounts WHERE user_id = ? AND id = ?",
        parameters,
    ).fetchone()
    return None if account is None else account["balance"]


def get_provider_logo_mark(provider):
    mark = PROVIDER_LOGO_MARKS.get(provider)
    if mark is not None:
        return mark
    abbreviation = re.search(r"\(([^)]+)\)", provider)
    if abbreviation is not None:
        return abbreviation.group(1).upper()[:5]
    words = re.findall(r"[A-Za-z0-9]+", provider)
    meaningful_words = [
        word for word in words
        if word.casefold() not in {"bank", "indonesia", "syariah", "by"}
    ]
    if not meaningful_words:
        meaningful_words = words
    if len(meaningful_words) == 1:
        return meaningful_words[0][:4].upper()
    return "".join(word[0] for word in meaningful_words[:4]).upper()


def get_provider_logo_hue(provider):
    return sum(
        (index + 1) * ord(character)
        for index, character in enumerate(provider.casefold())
    ) % 360


def get_user_financial_accounts(conn, user_id):
    accounts = conn.execute(
        "SELECT id, provider_type, provider, name, opening_balance, is_default "
        "FROM financial_accounts WHERE user_id = ? AND deleted_at IS NULL "
        "ORDER BY is_default DESC, id",
        (user_id,),
    ).fetchall()
    result = []
    for account in accounts:
        balance = get_account_balance(conn, user_id, account["id"])
        result.append({
            **dict(account),
            "balance": balance,
            "display_balance": format_rupiah(balance),
            "logo_mark": get_provider_logo_mark(account["provider"]),
            "logo_hue": get_provider_logo_hue(account["provider"]),
            "logo_file": PROVIDER_LOGO_FILES.get(account["provider"]),
            "display_name": (
                account["provider"]
                if account["name"] == account["provider"]
                else f"{account['provider']} · {account['name']}"
            ),
        })
    return result


def get_financial_transfer_history(
    conn, user_id, start_date=None, end_date=None
):
    conditions = ["t.user_id = ?"]
    parameters = [user_id]
    if start_date is not None:
        conditions.append("t.transfer_date >= ?")
        parameters.append(start_date)
    if end_date is not None:
        conditions.append("t.transfer_date <= ?")
        parameters.append(end_date)
    return conn.execute(
        "SELECT t.id, t.transfer_date AS date, t.amount, t.note, t.created_at, "
        "src.provider AS from_provider, src.name AS from_account_name, "
        "dst.provider AS to_provider, dst.name AS to_account_name "
        "FROM financial_transfers t "
        "JOIN financial_accounts src ON src.id = t.from_account_id "
        "JOIN financial_accounts dst ON dst.id = t.to_account_id "
        "WHERE " + " AND ".join(conditions) + " "
        "ORDER BY t.transfer_date DESC, t.created_at DESC, t.id DESC",
        parameters,
    ).fetchall()


def get_default_financial_account(conn, user_id):
    return conn.execute(
        "SELECT id, provider_type, provider, name FROM financial_accounts "
        "WHERE user_id = ? AND deleted_at IS NULL "
        "ORDER BY is_default DESC, id LIMIT 1",
        (user_id,),
    ).fetchone()


def get_selected_financial_account(conn, user_id, raw_account_id):
    if raw_account_id is None:
        return get_default_financial_account(conn, user_id)
    if (
        not re.fullmatch(r"\d+", raw_account_id)
        or len(raw_account_id) > 19
        or int(raw_account_id) > 9_223_372_036_854_775_807
    ):
        return None
    return conn.execute(
        "SELECT id FROM financial_accounts "
        "WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
        (int(raw_account_id), user_id),
    ).fetchone()


def shared_savings_transaction_exclusion_sql(alias="t"):
    return (
        f" AND NOT EXISTS (SELECT 1 FROM shared_savings_contributions c "
        f"WHERE c.transaction_id = {alias}.id)"
        f" AND NOT EXISTS (SELECT 1 FROM shared_savings_withdrawals w "
        f"WHERE w.transaction_id = {alias}.id)"
        f" AND {alias}.category != '{SHARED_SAVINGS_TRANSFER_CATEGORY}'"
        f" AND {alias}.title NOT LIKE 'Pengembalian setoran tabungan bersama:%'"
    )


def get_animal_avatar(avatar_id):
    return ANIMAL_AVATARS_BY_ID.get(avatar_id, ANIMAL_AVATARS_BY_ID[DEFAULT_ANIMAL_AVATAR])


def init_db():
    """Create or migrate the application tables."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
            password_hash TEXT NOT NULL,
            name TEXT NOT NULL DEFAULT '',
            avatar TEXT NOT NULL DEFAULT 'cat'
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS financial_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            provider_type TEXT NOT NULL CHECK(provider_type IN ('bank', 'wallet', 'other')),
            provider TEXT NOT NULL,
            name TEXT NOT NULL,
            opening_balance INTEGER NOT NULL DEFAULT 0 CHECK(opening_balance >= 0),
            is_default INTEGER NOT NULL DEFAULT 0 CHECK(is_default IN (0, 1)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            deleted_at TEXT
        )
    """)
    financial_account_columns = {
        row["name"] for row in cursor.execute("PRAGMA table_info(financial_accounts)")
    }
    if "deleted_at" not in financial_account_columns:
        cursor.execute("ALTER TABLE financial_accounts ADD COLUMN deleted_at TEXT")
    user_columns = {
        row["name"] for row in cursor.execute("PRAGMA table_info(users)")
    }
    if "name" not in user_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN name TEXT NOT NULL DEFAULT ''")
    if "avatar" not in user_columns:
        cursor.execute(
            "ALTER TABLE users ADD COLUMN avatar TEXT NOT NULL DEFAULT 'cat'"
        )
    cursor.execute(
        "UPDATE users SET name = substr(email, 1, instr(email, '@') - 1) "
        "WHERE name = ''"
    )

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id),
            account_id INTEGER REFERENCES financial_accounts(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            date TEXT NOT NULL,
            category TEXT NOT NULL,
            type TEXT NOT NULL CHECK(type IN ('income', 'expense')),
            amount INTEGER NOT NULL
        )
    """)
    transaction_columns = {
        row["name"] for row in cursor.execute("PRAGMA table_info(transactions)")
    }
    if "account_id" not in transaction_columns:
        cursor.execute(
            "ALTER TABLE transactions ADD COLUMN account_id INTEGER "
            "REFERENCES financial_accounts(id) ON DELETE SET NULL"
        )
    cursor.execute(
        "UPDATE transactions SET type = 'expense' "
        "WHERE category = 'Tabungan' AND (title LIKE 'Setoran tujuan: %' "
        "OR title LIKE 'Setoran awal tujuan: %')"
    )

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id),
            name TEXT NOT NULL,
            icon TEXT DEFAULT '🎯',
            current_amount INTEGER NOT NULL,
            target_amount INTEGER NOT NULL,
            monthly_contribution INTEGER NOT NULL DEFAULT 0,
            deposit_day INTEGER
        )
    """)

    for table in ("transactions", "goals"):
        columns = {
            row["name"] for row in cursor.execute(f"PRAGMA table_info({table})")
        }
        if "user_id" not in columns:
            cursor.execute(
                f"ALTER TABLE {table} ADD COLUMN user_id INTEGER REFERENCES users(id)"
            )

    goal_columns = {
        row["name"] for row in cursor.execute("PRAGMA table_info(goals)")
    }
    if "monthly_contribution" not in goal_columns:
        cursor.execute(
            "ALTER TABLE goals ADD COLUMN monthly_contribution "
            "INTEGER NOT NULL DEFAULT 0"
        )
    if "deposit_day" not in goal_columns:
        cursor.execute("ALTER TABLE goals ADD COLUMN deposit_day INTEGER")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS salary_allocations (
            user_id INTEGER NOT NULL REFERENCES users(id),
            label TEXT NOT NULL,
            percentage REAL NOT NULL,
            icon TEXT NOT NULL DEFAULT '📦',
            PRIMARY KEY (user_id, label)
        )
    """)
    salary_allocation_columns = {
        row["name"]
        for row in cursor.execute("PRAGMA table_info(salary_allocations)")
    }
    if "icon" not in salary_allocation_columns:
        cursor.execute(
            "ALTER TABLE salary_allocations "
            "ADD COLUMN icon TEXT NOT NULL DEFAULT '📦'"
        )
        for label, _, icon, _ in SALARY_ALLOCATION:
            cursor.execute(
                "UPDATE salary_allocations SET icon = ? WHERE label = ?",
                (icon, label),
            )
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS financial_transfers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            from_account_id INTEGER NOT NULL REFERENCES financial_accounts(id) ON DELETE CASCADE,
            to_account_id INTEGER NOT NULL REFERENCES financial_accounts(id) ON DELETE CASCADE,
            amount INTEGER NOT NULL CHECK(amount > 0),
            transfer_date TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CHECK(from_account_id != to_account_id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS goal_reminders (
            user_id INTEGER NOT NULL REFERENCES users(id),
            goal_id INTEGER NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
            reminder_month TEXT NOT NULL,
            PRIMARY KEY (user_id, goal_id, reminder_month)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS shared_savings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creator_user_id INTEGER NOT NULL REFERENCES users(id),
            name TEXT NOT NULL,
            target_amount INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS shared_savings_members (
            shared_savings_id INTEGER NOT NULL REFERENCES shared_savings(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id),
            role TEXT NOT NULL CHECK(role IN ('owner', 'member')),
            joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (shared_savings_id, user_id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS shared_savings_invites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shared_savings_id INTEGER NOT NULL REFERENCES shared_savings(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            created_by_user_id INTEGER NOT NULL REFERENCES users(id),
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            accepted_by_user_id INTEGER REFERENCES users(id),
            accepted_at TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS shared_savings_contributions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shared_savings_id INTEGER NOT NULL REFERENCES shared_savings(id) ON DELETE CASCADE,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            financial_account_id INTEGER REFERENCES financial_accounts(id) ON DELETE SET NULL,
            contributor_name TEXT NOT NULL DEFAULT 'Akun dihapus',
            transaction_id INTEGER UNIQUE REFERENCES transactions(id) ON DELETE SET NULL,
            amount INTEGER NOT NULL,
            contributed_on TEXT NOT NULL
        )
    """)
    contribution_columns = {
        row["name"]: row
        for row in cursor.execute(
            "PRAGMA table_info(shared_savings_contributions)"
        )
    }
    if (
        "contributor_name" not in contribution_columns
        or contribution_columns["user_id"]["notnull"]
    ):
        cursor.execute(
            "ALTER TABLE shared_savings_contributions "
            "RENAME TO shared_savings_contributions_legacy"
        )
        cursor.execute("""
            CREATE TABLE shared_savings_contributions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shared_savings_id INTEGER NOT NULL REFERENCES shared_savings(id) ON DELETE CASCADE,
                user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                contributor_name TEXT NOT NULL DEFAULT 'Akun dihapus',
                transaction_id INTEGER UNIQUE REFERENCES transactions(id) ON DELETE SET NULL,
                amount INTEGER NOT NULL,
                contributed_on TEXT NOT NULL
            )
        """)
        cursor.execute("""
            INSERT INTO shared_savings_contributions
                (id, shared_savings_id, user_id, contributor_name, transaction_id,
                 amount, contributed_on)
            SELECT c.id, c.shared_savings_id, c.user_id,
                   COALESCE(u.name, 'Akun dihapus'), c.transaction_id,
                   c.amount, c.contributed_on
            FROM shared_savings_contributions_legacy c
            LEFT JOIN users u ON u.id = c.user_id
        """)
        cursor.execute("DROP TABLE shared_savings_contributions_legacy")
        contribution_columns = {
            row["name"]: row
            for row in cursor.execute(
                "PRAGMA table_info(shared_savings_contributions)"
            )
        }
    if "financial_account_id" not in contribution_columns:
        cursor.execute(
            "ALTER TABLE shared_savings_contributions "
            "ADD COLUMN financial_account_id INTEGER "
            "REFERENCES financial_accounts(id) ON DELETE SET NULL"
        )
    cursor.execute(
        "UPDATE shared_savings_contributions SET financial_account_id = "
        "(SELECT account_id FROM transactions "
        "WHERE transactions.id = shared_savings_contributions.transaction_id) "
        "WHERE financial_account_id IS NULL"
    )
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS shared_savings_withdrawals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shared_savings_id INTEGER NOT NULL REFERENCES shared_savings(id) ON DELETE CASCADE,
            requested_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            financial_account_id INTEGER REFERENCES financial_accounts(id) ON DELETE SET NULL,
            requester_name TEXT NOT NULL DEFAULT 'Akun dihapus',
            amount INTEGER NOT NULL CHECK(amount > 0),
            status TEXT NOT NULL CHECK(status IN ('pending', 'approved', 'rejected', 'cancelled')),
            requested_at TEXT NOT NULL,
            resolved_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            resolved_at TEXT,
            transaction_id INTEGER UNIQUE REFERENCES transactions(id) ON DELETE SET NULL
        )
    """)
    withdrawal_columns = {
        row["name"]: row
        for row in cursor.execute(
            "PRAGMA table_info(shared_savings_withdrawals)"
        )
    }
    if (
        "requester_name" not in withdrawal_columns
        or withdrawal_columns["requested_by_user_id"]["notnull"]
    ):
        cursor.execute(
            "ALTER TABLE shared_savings_withdrawals "
            "RENAME TO shared_savings_withdrawals_legacy"
        )
        cursor.execute("""
            CREATE TABLE shared_savings_withdrawals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shared_savings_id INTEGER NOT NULL REFERENCES shared_savings(id) ON DELETE CASCADE,
                requested_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                requester_name TEXT NOT NULL DEFAULT 'Akun dihapus',
                amount INTEGER NOT NULL CHECK(amount > 0),
                status TEXT NOT NULL CHECK(status IN ('pending', 'approved', 'rejected', 'cancelled')),
                requested_at TEXT NOT NULL,
                resolved_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                resolved_at TEXT,
                transaction_id INTEGER UNIQUE REFERENCES transactions(id) ON DELETE SET NULL
            )
        """)
        cursor.execute("""
            INSERT INTO shared_savings_withdrawals
                (id, shared_savings_id, requested_by_user_id, requester_name,
                 amount, status, requested_at, resolved_by_user_id, resolved_at,
                 transaction_id)
            SELECT w.id, w.shared_savings_id, w.requested_by_user_id,
                   COALESCE(u.name, 'Akun dihapus'), w.amount, w.status,
                   w.requested_at, w.resolved_by_user_id, w.resolved_at,
                   w.transaction_id
            FROM shared_savings_withdrawals_legacy w
            LEFT JOIN users u ON u.id = w.requested_by_user_id
        """)
        cursor.execute("DROP TABLE shared_savings_withdrawals_legacy")
        withdrawal_columns = {
            row["name"]: row
            for row in cursor.execute(
                "PRAGMA table_info(shared_savings_withdrawals)"
            )
        }
    if "financial_account_id" not in withdrawal_columns:
        cursor.execute(
            "ALTER TABLE shared_savings_withdrawals "
            "ADD COLUMN financial_account_id INTEGER "
            "REFERENCES financial_accounts(id) ON DELETE SET NULL"
        )
    for user in cursor.execute("SELECT id FROM users").fetchall():
        cursor.executemany(
            "INSERT OR IGNORE INTO salary_allocations "
            "(user_id, label, percentage, icon) VALUES (?, ?, ?, ?)",
            default_salary_allocations(user["id"]),
        )

    cursor.execute(
        "CREATE INDEX IF NOT EXISTS transactions_user_id_idx ON transactions(user_id)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS transactions_account_id_idx ON transactions(account_id)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS financial_accounts_user_id_idx "
        "ON financial_accounts(user_id)"
    )
    cursor.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS financial_accounts_one_default_idx "
        "ON financial_accounts(user_id) WHERE is_default = 1"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS financial_transfers_user_date_idx "
        "ON financial_transfers(user_id, transfer_date)"
    )
    cursor.execute("CREATE INDEX IF NOT EXISTS goals_user_id_idx ON goals(user_id)")
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS shared_savings_members_user_id_idx "
        "ON shared_savings_members(user_id)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS shared_savings_contributions_group_idx "
        "ON shared_savings_contributions(shared_savings_id, contributed_on)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS shared_savings_withdrawals_group_status_idx "
        "ON shared_savings_withdrawals(shared_savings_id, status)"
    )
    conn.commit()
    conn.close()


def safe_redirect_target(target):
    if not isinstance(target, str) or not target.startswith("/") or target.startswith("//"):
        return None
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc or "\\" in target:
        return None
    return target


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.user is None:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Silakan masuk terlebih dahulu"}), 401
            return redirect(url_for("login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)

    return wrapped_view


@app.before_request
def load_logged_in_user():
    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        conn = get_db_connection()
        try:
            g.user = conn.execute(
                "SELECT id, email, name, avatar FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        finally:
            conn.close()
        if g.user is None:
            session.clear()


@app.before_request
def protect_post_requests():
    if request.method == "POST":
        expected = session.get("_csrf_token")
        supplied = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token")
        if (
            not expected
            or not supplied
            or not secrets.compare_digest(expected, supplied)
        ):
            abort(400, description="Token keamanan tidak valid. Muat ulang halaman.")


@app.context_processor
def inject_csrf_token():
    def csrf_token():
        return session.setdefault("_csrf_token", secrets.token_urlsafe(32))

    return {"csrf_token": csrf_token}


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(url_for("index"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        password_confirmation = request.form.get("password_confirmation", "")

        if (
            len(email) > 254
            or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        ):
            flash("Masukkan alamat email yang valid.", "error")
        elif len(password) < 8 or len(password) > 128:
            flash("Kata sandi harus terdiri dari 8 sampai 128 karakter.", "error")
        elif password != password_confirmation:
            flash("Konfirmasi kata sandi tidak cocok.", "error")
        else:
            conn = get_db_connection()
            try:
                conn.execute("BEGIN IMMEDIATE")
                existing_user = conn.execute(
                    "SELECT id FROM users LIMIT 1"
                ).fetchone()
                cursor = conn.execute(
                    "INSERT INTO users (email, password_hash, name) VALUES (?, ?, ?)",
                    (email, generate_password_hash(password), email.split("@", 1)[0]),
                )
                user_id = cursor.lastrowid
                conn.executemany(
                    "INSERT INTO salary_allocations "
                    "(user_id, label, percentage, icon) VALUES (?, ?, ?, ?)",
                    default_salary_allocations(user_id),
                )
                if existing_user is None:
                    conn.execute(
                        "UPDATE transactions SET user_id = ? WHERE user_id IS NULL",
                        (user_id,),
                    )
                    conn.execute(
                        "UPDATE goals SET user_id = ? WHERE user_id IS NULL",
                        (user_id,),
                    )
                conn.commit()
            except sqlite3.IntegrityError:
                conn.rollback()
                flash("Email tersebut sudah terdaftar.", "error")
            else:
                session.clear()
                session["user_id"] = user_id
                session["_csrf_token"] = secrets.token_urlsafe(32)
                next_url = safe_redirect_target(
                    request.form.get("next") or request.args.get("next")
                )
                return redirect(next_url or url_for("index"))
            finally:
                conn.close()

    return render_template(
        "auth.html",
        mode="register",
        next_url=request.form.get("next") or request.args.get("next", ""),
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("index"))

    if request.method == "GET" and request.args.get("account_deleted") == "1":
        flash("Akun dan semua datanya berhasil dihapus.", "success")

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        conn = get_db_connection()
        try:
            user = conn.execute(
                "SELECT id, email, password_hash FROM users WHERE email = ?",
                (email,),
            ).fetchone()
        finally:
            conn.close()

        if (
            user is None
            or len(password) > 128
            or not check_password_hash(user["password_hash"], password)
        ):
            flash("Email atau kata sandi salah.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            session["_csrf_token"] = secrets.token_urlsafe(32)
            next_url = safe_redirect_target(
                request.form.get("next") or request.args.get("next")
            )
            return redirect(next_url or url_for("index"))

    return render_template(
        "auth.html",
        mode="login",
        next_url=request.form.get("next") or request.args.get("next", ""),
    )


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/accounts", methods=["GET", "POST"])
@login_required
def financial_accounts():
    if request.method == "POST":
        provider_type = request.form.get("provider_type", "")
        selected_provider = request.form.get("provider", "")
        custom_provider = request.form.get("custom_provider", "").strip()
        account_name = request.form.get("account_name", "").strip()
        raw_opening_balance = request.form.get("opening_balance", "0")
        known_provider_type = (
            "bank" if selected_provider in BANK_PROVIDERS
            else "wallet" if selected_provider in WALLET_PROVIDERS
            else None
        )
        if selected_provider == "__custom__":
            provider = custom_provider
        else:
            provider = selected_provider

        if (
            provider_type not in ("bank", "wallet", "other")
            or not provider
            or len(provider) > 80
            or (known_provider_type is not None and provider_type != known_provider_type)
            or (selected_provider == "__custom__" and not custom_provider)
            or not re.fullmatch(r"\d+", raw_opening_balance)
            or len(raw_opening_balance) > 19
        ):
            flash("Data rekening tidak valid. Periksa penyedia dan saldo awal.", "error")
            return redirect(url_for("financial_accounts"))
        opening_balance = int(raw_opening_balance)
        if opening_balance > 9_223_372_036_854_775_807:
            flash("Saldo awal terlalu besar.", "error")
            return redirect(url_for("financial_accounts"))
        if len(account_name) > 80:
            flash("Nama rekening maksimal 80 karakter.", "error")
            return redirect(url_for("financial_accounts"))
        account_name = account_name or provider

        conn = get_db_connection()
        conn.execute("BEGIN IMMEDIATE")
        existing_account_count = conn.execute(
            "SELECT COUNT(*) FROM financial_accounts "
            "WHERE user_id = ? AND deleted_at IS NULL",
            (g.user["id"],),
        ).fetchone()[0]
        unassigned_count = conn.execute(
            "SELECT COUNT(*) FROM transactions "
            "WHERE user_id = ? AND account_id IS NULL",
            (g.user["id"],),
        ).fetchone()[0]
        assign_history = (
            unassigned_count > 0
            and (
                existing_account_count == 0
                or request.form.get("assign_history") == "1"
            )
        )
        if assign_history and opening_balance != 0:
            conn.rollback()
            conn.close()
            flash(
                "Saldo awal harus Rp 0 saat menghubungkan histori lama agar "
                "pemasukan dan pengeluaran tidak terhitung dua kali.",
                "error",
            )
            return redirect(url_for("financial_accounts"))

        is_default = (
            existing_account_count == 0
            or request.form.get("make_default") == "1"
        )
        if is_default:
            conn.execute(
                "UPDATE financial_accounts SET is_default = 0 WHERE user_id = ?",
                (g.user["id"],),
            )
        account_cursor = conn.execute(
            "INSERT INTO financial_accounts "
            "(user_id, provider_type, provider, name, opening_balance, is_default) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                g.user["id"],
                provider_type,
                provider,
                account_name,
                0,
                int(is_default),
            ),
        )
        account_id = account_cursor.lastrowid
        if opening_balance > 0:
            conn.execute(
                "INSERT INTO transactions "
                "(user_id, account_id, title, date, category, type, amount) "
                "VALUES (?, ?, ?, ?, 'Pemasukan', 'income', ?)",
                (
                    g.user["id"],
                    account_id,
                    f"Saldo awal: {provider}",
                    date.today().isoformat(),
                    opening_balance,
                ),
            )
        if assign_history:
            conn.execute(
                "UPDATE transactions SET account_id = ? "
                "WHERE user_id = ? AND account_id IS NULL",
                (account_id, g.user["id"]),
            )
            conn.execute(
                "UPDATE shared_savings_contributions "
                "SET financial_account_id = ? "
                "WHERE financial_account_id IS NULL AND transaction_id IN "
                "(SELECT id FROM transactions WHERE account_id = ?)",
                (account_id, account_id),
            )
        conn.commit()
        conn.close()
        if assign_history:
            flash(
                f"Rekening berhasil ditambahkan dan {unassigned_count} transaksi lama "
                "sudah dihubungkan tanpa mengubah saldo awal.",
                "success",
            )
        else:
            flash("Rekening berhasil ditambahkan.", "success")
        return redirect(url_for("financial_accounts"))

    conn = get_db_connection()
    accounts = get_user_financial_accounts(conn, g.user["id"])
    unassigned_count = conn.execute(
        "SELECT COUNT(*) FROM transactions "
        "WHERE user_id = ? AND account_id IS NULL",
        (g.user["id"],),
    ).fetchone()[0]
    transfers = conn.execute(
        "SELECT t.*, src.provider AS from_provider, src.name AS from_name, "
        "dst.provider AS to_provider, dst.name AS to_name "
        "FROM financial_transfers t "
        "JOIN financial_accounts src ON src.id = t.from_account_id "
        "JOIN financial_accounts dst ON dst.id = t.to_account_id "
        "WHERE t.user_id = ? ORDER BY t.transfer_date DESC, t.id DESC LIMIT 20",
        (g.user["id"],),
    ).fetchall()
    conn.close()
    return render_template(
        "financial_accounts.html",
        user_email=g.user["email"],
        user_name=g.user["name"],
        accounts=accounts,
        bank_providers=BANK_PROVIDERS,
        wallet_providers=WALLET_PROVIDERS,
        provider_logo_marks=PROVIDER_LOGO_MARKS,
        provider_logo_files=PROVIDER_LOGO_FILES,
        unassigned_count=unassigned_count,
        transfers=transfers,
        today=date.today().isoformat(),
    )


@app.route("/accounts/<int:account_id>/default", methods=["POST"])
@login_required
def set_default_financial_account(account_id):
    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    account = conn.execute(
        "SELECT id FROM financial_accounts "
        "WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
        (account_id, g.user["id"]),
    ).fetchone()
    if account is None:
        conn.rollback()
        conn.close()
        abort(404)
    conn.execute(
        "UPDATE financial_accounts SET is_default = 0 WHERE user_id = ?",
        (g.user["id"],),
    )
    conn.execute(
        "UPDATE financial_accounts SET is_default = 1 "
        "WHERE id = ? AND user_id = ?",
        (account_id, g.user["id"]),
    )
    conn.commit()
    conn.close()
    flash("Akun utama untuk transaksi otomatis berhasil diubah.", "success")
    return redirect(url_for("financial_accounts"))


@app.route("/accounts/<int:account_id>/delete", methods=["POST"])
@login_required
def delete_financial_account(account_id):
    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    account = conn.execute(
        "SELECT id, is_default FROM financial_accounts "
        "WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
        (account_id, g.user["id"]),
    ).fetchone()
    if account is None:
        conn.rollback()
        conn.close()
        abort(404)
    balance = get_account_balance(conn, g.user["id"], account_id)
    if balance != 0:
        conn.rollback()
        conn.close()
        flash(
            "Saldo akun harus Rp 0 sebelum dihapus. Pindahkan saldo terlebih dahulu.",
            "error",
        )
        return redirect(url_for("financial_accounts"))

    conn.execute(
        "UPDATE financial_accounts SET deleted_at = ?, is_default = 0 "
        "WHERE id = ? AND user_id = ?",
        (
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            account_id,
            g.user["id"],
        ),
    )
    if account["is_default"]:
        next_account = conn.execute(
            "SELECT id FROM financial_accounts "
            "WHERE user_id = ? AND deleted_at IS NULL ORDER BY id LIMIT 1",
            (g.user["id"],),
        ).fetchone()
        if next_account is not None:
            conn.execute(
                "UPDATE financial_accounts SET is_default = 1 "
                "WHERE id = ? AND user_id = ?",
                (next_account["id"], g.user["id"]),
            )
    conn.commit()
    conn.close()
    flash(
        "Akun berhasil dihapus. Histori transaksi dan transfer tetap tersimpan.",
        "success",
    )
    return redirect(url_for("financial_accounts"))


@app.route("/accounts/transfers", methods=["POST"])
@login_required
def add_financial_transfer():
    def transfer_error(message, status=400):
        if request.is_json:
            return jsonify({"error": message}), status
        flash(message, "error")
        return redirect(url_for("financial_accounts"))

    payload = request.get_json(silent=True) if request.is_json else request.form
    if not hasattr(payload, "get"):
        return transfer_error("Data transfer tidak valid.")
    raw_source_id = payload.get("from_account_id", "")
    raw_destination_id = payload.get("to_account_id", "")
    raw_amount = payload.get("amount", "")
    raw_transfer_date = payload.get(
        "transfer_date", date.today().isoformat()
    )
    raw_note = payload.get("note", "")
    if not isinstance(raw_note, str):
        return transfer_error("Data transfer tidak valid.")
    note = raw_note.strip()
    if (
        not isinstance(raw_source_id, str)
        or not raw_source_id.isdigit()
        or not isinstance(raw_destination_id, str)
        or not raw_destination_id.isdigit()
        or not isinstance(raw_amount, str)
        or not raw_amount.isdigit()
        or len(raw_source_id) > 19
        or len(raw_destination_id) > 19
        or len(raw_amount) > 19
        or int(raw_amount) <= 0
        or int(raw_amount) > 9_223_372_036_854_775_807
        or len(note) > 120
        or not isinstance(raw_transfer_date, str)
        or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_transfer_date)
    ):
        return transfer_error("Data transfer tidak valid.")
    try:
        transfer_date = date.fromisoformat(raw_transfer_date)
    except ValueError:
        return transfer_error("Tanggal transfer tidak valid.")
    if transfer_date > date.today():
        return transfer_error("Tanggal transfer tidak boleh di masa depan.")

    source_id = int(raw_source_id)
    destination_id = int(raw_destination_id)
    amount = int(raw_amount)
    if source_id == destination_id:
        return transfer_error("Pilih dua rekening yang berbeda untuk transfer.")

    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    owned_accounts = conn.execute(
        "SELECT id FROM financial_accounts "
        "WHERE user_id = ? AND deleted_at IS NULL AND id IN (?, ?)",
        (g.user["id"], source_id, destination_id),
    ).fetchall()
    if len(owned_accounts) != 2:
        conn.rollback()
        conn.close()
        return transfer_error(
            "Rekening sumber atau tujuan tidak ditemukan.", 404
        )
    available_balance = get_account_balance(
        conn, g.user["id"], source_id, transfer_date
    )
    if amount > available_balance:
        conn.rollback()
        conn.close()
        return transfer_error(
            "Saldo rekening sumber tidak cukup pada tanggal transfer. "
            f"Tersedia: {format_rupiah(max(0, available_balance))}.",
        )
    conn.execute(
        "INSERT INTO financial_transfers "
        "(user_id, from_account_id, to_account_id, amount, transfer_date, note) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            g.user["id"],
            source_id,
            destination_id,
            amount,
            transfer_date.isoformat(),
            note,
        ),
    )
    conn.commit()
    conn.close()
    message = (
        "Transfer berhasil dicatat. Total pemasukan dan pengeluaran tidak berubah."
    )
    if request.is_json:
        return jsonify({"message": message}), 201
    flash(message, "success")
    return redirect(url_for("financial_accounts"))


@app.route("/api/settings/name", methods=["POST"])
@login_required
def update_account_name():
    data = request.get_json() or {}
    if not isinstance(data, dict):
        return jsonify({"error": "Data nama akun tidak valid."}), 400
    name = data.get("name")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        return jsonify({"error": "Nama akun harus terdiri dari 1 sampai 80 karakter."}), 400

    name = name.strip()
    conn = get_db_connection()
    conn.execute("UPDATE users SET name = ? WHERE id = ?", (name, g.user["id"]))
    conn.commit()
    conn.close()
    return jsonify({"message": "Nama akun berhasil diperbarui.", "name": name})


@app.route("/api/settings/avatar", methods=["POST"])
@login_required
def update_account_avatar():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Data avatar tidak valid."}), 400
    avatar_id = data.get("avatar")
    if not isinstance(avatar_id, str) or avatar_id not in ANIMAL_AVATARS_BY_ID:
        return jsonify({"error": "Pilih avatar hewan yang tersedia."}), 400

    conn = get_db_connection()
    conn.execute(
        "UPDATE users SET avatar = ? WHERE id = ?",
        (avatar_id, g.user["id"]),
    )
    conn.commit()
    conn.close()
    return jsonify({
        "message": "Avatar dashboard berhasil diperbarui.",
        "avatar": avatar_id,
    })


def get_salary_allocation_settings(conn, user_id):
    rows = conn.execute(
        "SELECT label, percentage, icon FROM salary_allocations "
        "WHERE user_id = ? ORDER BY rowid",
        (user_id,),
    ).fetchall()
    return [
        (
            row["label"],
            row["percentage"],
            row["icon"],
            SALARY_ALLOCATION_COLORS[index % len(SALARY_ALLOCATION_COLORS)],
        )
        for index, row in enumerate(rows)
    ]


@app.route("/api/settings/salary-allocation", methods=["POST"])
@login_required
def update_salary_allocation():
    data = request.get_json(silent=True)
    values = data.get("allocations") if isinstance(data, dict) else None
    if not isinstance(values, list) or not values:
        return jsonify({"error": "Data pembagian gaji tidak valid."}), 400

    percentages = []
    allocation_rows = []
    labels = set()
    for allocation in values:
        if not isinstance(allocation, dict):
            return jsonify({"error": "Data pembagian gaji tidak valid."}), 400
        label = allocation.get("label")
        icon = allocation.get("icon")
        percentage = allocation.get("percentage")
        if (
            not isinstance(label, str)
            or not label.strip()
            or len(label.strip()) > 50
            or label.strip().casefold() in labels
            or not isinstance(icon, str)
            or icon not in SALARY_ALLOCATION_ICON_VALUES
            or isinstance(percentage, bool)
            or not isinstance(percentage, (int, float))
            or percentage < 0
            or percentage > 100
            or not math.isfinite(percentage)
        ):
            return jsonify({"error": "Data pembagian gaji tidak valid."}), 400
        label = label.strip()
        labels.add(label.casefold())
        percentages.append(percentage)
        allocation_rows.append((label, percentage, icon))

    if not math.isclose(sum(percentages), 100, abs_tol=1e-6):
        return jsonify({"error": "Jumlah seluruh persentase harus tepat 100%."}), 400

    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    conn.execute(
        "DELETE FROM salary_allocations WHERE user_id = ?",
        (g.user["id"],),
    )
    conn.executemany(
        "INSERT INTO salary_allocations (user_id, label, percentage, icon) "
        "VALUES (?, ?, ?, ?)",
        [
            (g.user["id"], label, percentage, icon)
            for label, percentage, icon in allocation_rows
        ],
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "Pembagian gaji berhasil disimpan."})


@app.route("/api/settings/password", methods=["POST"])
@login_required
def update_account_password():
    data = request.get_json() or {}
    if not isinstance(data, dict):
        return jsonify({"error": "Data kata sandi tidak valid."}), 400
    current_password = data.get("current_password", "")
    new_password = data.get("new_password", "")
    password_confirmation = data.get("password_confirmation", "")
    if not all(
        isinstance(value, str)
        for value in (current_password, new_password, password_confirmation)
    ):
        return jsonify({"error": "Data kata sandi tidak valid."}), 400
    if len(current_password) > 128:
        return jsonify({"error": "Data kata sandi tidak valid."}), 400
    if len(new_password) < 8 or len(new_password) > 128:
        return jsonify({"error": "Kata sandi baru harus terdiri dari 8 sampai 128 karakter."}), 400
    if new_password != password_confirmation:
        return jsonify({"error": "Konfirmasi kata sandi baru tidak cocok."}), 400

    conn = get_db_connection()
    user = conn.execute(
        "SELECT password_hash FROM users WHERE id = ?", (g.user["id"],)
    ).fetchone()
    if user is None or not check_password_hash(user["password_hash"], current_password):
        conn.close()
        return jsonify({"error": "Kata sandi saat ini salah."}), 400

    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new_password), g.user["id"]),
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "Kata sandi berhasil diperbarui."})


@app.route("/api/settings/data", methods=["POST"])
@login_required
def delete_account_data():
    data = request.get_json() or {}
    if not isinstance(data, dict):
        return jsonify({"error": "Data penghapusan tidak valid."}), 400
    password = data.get("current_password", "")
    confirmation = data.get("confirmation", "")
    if not isinstance(password, str) or len(password) > 128 or confirmation != "HAPUS":
        return jsonify({"error": "Ketik HAPUS untuk mengonfirmasi penghapusan data."}), 400

    conn = get_db_connection()
    user = conn.execute(
        "SELECT password_hash FROM users WHERE id = ?", (g.user["id"],)
    ).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        conn.close()
        return jsonify({"error": "Kata sandi saat ini salah."}), 400

    conn.execute(
        "DELETE FROM financial_transfers WHERE user_id = ?", (g.user["id"],)
    )
    conn.execute("DELETE FROM transactions WHERE user_id = ?", (g.user["id"],))
    conn.execute("DELETE FROM goals WHERE user_id = ?", (g.user["id"],))
    conn.execute(
        "DELETE FROM financial_accounts WHERE user_id = ?", (g.user["id"],)
    )
    conn.commit()
    conn.close()
    return jsonify({
        "message": (
            "Semua transaksi, tujuan, transfer, dan rekening bank/dompet digital "
            "berhasil dihapus."
        )
    })


@app.route("/api/settings/account", methods=["POST"])
@login_required
def delete_account():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Data penghapusan akun tidak valid."}), 400
    password = data.get("current_password", "")
    confirmation = data.get("confirmation", "")
    if (
        not isinstance(password, str)
        or len(password) > 128
        or confirmation != "HAPUS AKUN"
    ):
        return jsonify({
            "error": "Ketik HAPUS AKUN dan masukkan kata sandi saat ini."
        }), 400

    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    user = conn.execute(
        "SELECT password_hash FROM users WHERE id = ?", (g.user["id"],)
    ).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        conn.rollback()
        conn.close()
        return jsonify({"error": "Kata sandi saat ini salah."}), 400

    shared_groups = conn.execute(
        "SELECT DISTINCT s.name FROM shared_savings s "
        "LEFT JOIN shared_savings_members m ON m.shared_savings_id = s.id "
        "WHERE m.user_id = ? OR s.creator_user_id = ? "
        "ORDER BY s.name COLLATE NOCASE",
        (g.user["id"], g.user["id"]),
    ).fetchall()
    pending_withdrawal = conn.execute(
        "SELECT 1 FROM shared_savings_withdrawals "
        "WHERE requested_by_user_id = ? AND status = 'pending' LIMIT 1",
        (g.user["id"],),
    ).fetchone()
    if shared_groups or pending_withdrawal is not None:
        group_names = ", ".join(row["name"] for row in shared_groups)
        message = (
            "Akun masih terhubung ke Tabungan Bersama. Keluar dari semua grup "
            "dan selesaikan permintaan penarikan sebelum menghapus akun."
        )
        if group_names:
            message += f" Grup: {group_names}."
        conn.rollback()
        conn.close()
        return jsonify({"error": message}), 409

    conn.execute(
        "UPDATE shared_savings_contributions "
        "SET contributor_name = 'Akun dihapus' WHERE user_id = ?",
        (g.user["id"],),
    )
    conn.execute(
        "UPDATE shared_savings_withdrawals "
        "SET requester_name = 'Akun dihapus' WHERE requested_by_user_id = ?",
        (g.user["id"],),
    )
    conn.execute(
        "DELETE FROM shared_savings_invites "
        "WHERE created_by_user_id = ? OR accepted_by_user_id = ?",
        (g.user["id"], g.user["id"]),
    )
    conn.execute("DELETE FROM goal_reminders WHERE user_id = ?", (g.user["id"],))
    conn.execute(
        "DELETE FROM salary_allocations WHERE user_id = ?", (g.user["id"],)
    )
    conn.execute("DELETE FROM transactions WHERE user_id = ?", (g.user["id"],))
    conn.execute(
        "DELETE FROM financial_transfers WHERE user_id = ?", (g.user["id"],)
    )
    conn.execute(
        "DELETE FROM financial_accounts WHERE user_id = ?", (g.user["id"],)
    )
    conn.execute("DELETE FROM goals WHERE user_id = ?", (g.user["id"],))
    conn.execute("DELETE FROM users WHERE id = ?", (g.user["id"],))
    conn.commit()
    conn.close()
    session.clear()
    return jsonify({"message": "Akun dan semua datanya berhasil dihapus."})


def format_rupiah(nominal: int) -> str:
    return f"Rp {nominal:,.0f}".replace(",", ".")


def predict_monthly_expense(total_expense: int, today: date):
    if total_expense <= 0:
        return None, "no_expenses"
    if today.day < MIN_FORECAST_DAYS:
        return None, "insufficient_data"

    days_in_month = monthrange(today.year, today.month)[1]
    return round(total_expense * days_in_month / today.day), "ready"


def calculate_salary_allocation(income: int, allocation=SALARY_ALLOCATION):
    if income <= 0:
        return []

    allocations = []
    allocated_total = 0
    for index, (label, percentage, icon, color) in enumerate(allocation):
        if index == len(allocation) - 1:
            amount = income - allocated_total
        else:
            amount = round(income * percentage / 100)
        allocated_total += amount
        allocations.append({
            "label": label,
            "percentage": percentage,
            "amount": amount,
            "icon": icon,
            "color": color,
        })
    return allocations


@app.route("/")
@login_required
def index():
    conn = get_db_connection()
    has_accounts = conn.execute(
        "SELECT 1 FROM financial_accounts "
        "WHERE user_id = ? AND deleted_at IS NULL LIMIT 1",
        (g.user["id"],),
    ).fetchone()
    conn.close()
    if not has_accounts:
        flash("Tambahkan rekening atau dompet digital untuk mulai mencatat saldo.", "info")
        return redirect(url_for("financial_accounts"))
    today = date.today()
    return render_template(
        "index.html",
        today=today.isoformat(),
        export_start_date=(today - timedelta(days=29)).isoformat(),
        month_label=f"{MONTH_NAMES[today.month - 1]} {today.year}",
        user_email=g.user["email"],
        user_name=g.user["name"],
        user_avatar=get_animal_avatar(g.user["avatar"]),
    )


@app.route("/service-worker.js")
def service_worker():
    response = app.send_static_file("service-worker.js")
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.route("/account-settings")
@login_required
def account_settings():
    conn = get_db_connection()
    salary_allocations = get_salary_allocation_settings(conn, g.user["id"])
    conn.close()
    return render_template(
        "account_settings.html",
        user_email=g.user["email"],
        user_name=g.user["name"],
        user_avatar=get_animal_avatar(g.user["avatar"]),
        animal_avatars=ANIMAL_AVATARS,
        salary_allocation_icon_options=SALARY_ALLOCATION_ICON_OPTIONS,
        salary_allocations=[
            {"label": label, "percentage": percentage, "icon": icon}
            for label, percentage, icon, _ in salary_allocations
        ],
    )


@app.route("/transactions")
@login_required
def transaction_history():
    today = date.today()
    default_start_date = today - timedelta(days=6)
    raw_start_date = request.args.get("start_date", default_start_date.isoformat())
    raw_end_date = request.args.get("end_date", today.isoformat())
    if (
        not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_start_date)
        or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_end_date)
    ):
        abort(400, description="Format tanggal histori transaksi tidak valid.")
    try:
        start_date = date.fromisoformat(raw_start_date)
        end_date = date.fromisoformat(raw_end_date)
    except ValueError:
        abort(400, description="Tanggal histori transaksi tidak valid.")
    if start_date > end_date or end_date > today:
        abort(
            400,
            description="Pilih tanggal awal sebelum tanggal akhir dan tidak melewati hari ini.",
        )

    conn = get_db_connection()
    rows = conn.execute(
        "SELECT t.id, t.title, t.date, t.category, t.type, t.amount, "
        "a.provider, a.name AS account_name "
        "FROM transactions t LEFT JOIN financial_accounts a ON a.id = t.account_id "
        "WHERE t.user_id = ? AND t.date >= ? AND t.date <= ?"
        + shared_savings_transaction_exclusion_sql("t")
        + " "
        "ORDER BY t.date DESC, t.id DESC",
        (g.user["id"], start_date.isoformat(), end_date.isoformat()),
    ).fetchall()
    transfer_rows = get_financial_transfer_history(
        conn,
        g.user["id"],
        start_date.isoformat(),
        end_date.isoformat(),
    )
    transfer_rows = [
        *transfer_rows,
        *get_shared_savings_transfer_history(
            conn,
            g.user["id"],
            start_date.isoformat(),
            end_date.isoformat(),
        ),
    ]
    conn.close()

    category_icons = {
        "Makan & Minum": "🍴",
        "Transportasi": "🚆",
        "Belanja": "🛍️",
        "Tagihan": "🧾",
        "Tabungan": "🐖",
        "Lainnya": "📦",
        "Pemasukan": "💼",
    }
    transactions = []
    for row in rows:
        transaction = dict(row)
        transaction_date = date.fromisoformat(transaction["date"])
        transaction["display_date"] = (
            f"{transaction_date.day} {MONTH_NAMES[transaction_date.month - 1]} "
            f"{transaction_date.year}"
        )
        transaction["display_amount"] = format_rupiah(transaction["amount"])
        transaction["icon"] = category_icons.get(transaction["category"], "💳")
        transaction["display_account"] = (
            f"{transaction['provider']} · {transaction['account_name']}"
            if transaction["provider"]
            and transaction["provider"] != transaction["account_name"]
            else transaction["provider"] or "Belum ditautkan"
        )
        transactions.append(transaction)
    for row in transfer_rows:
        transfer = dict(row)
        transaction_date = date.fromisoformat(transfer["date"])
        transfer["type"] = "transfer"
        transfer["title"] = transfer["note"] or "Transfer antar-akun"
        transfer["category"] = (
            transfer.get("category") or "Transfer antar-akun"
        )
        transfer["display_date"] = (
            f"{transaction_date.day} {MONTH_NAMES[transaction_date.month - 1]} "
            f"{transaction_date.year}"
        )
        transfer["display_amount"] = format_rupiah(transfer["amount"])
        transfer["icon"] = "🔁"
        source_label = (
            transfer["from_provider"]
            if transfer["from_provider"] == transfer["from_account_name"]
            else f"{transfer['from_provider']} · {transfer['from_account_name']}"
        )
        destination_label = (
            transfer["to_provider"]
            if transfer["to_provider"] == transfer["to_account_name"]
            else f"{transfer['to_provider']} · {transfer['to_account_name']}"
        )
        transfer["display_account"] = f"{source_label} → {destination_label}"
        transactions.append(transfer)
    transactions.sort(
        key=lambda transaction: (
            transaction["date"],
            transaction["id"],
            transaction["type"],
        ),
        reverse=True,
    )

    def format_date(value):
        return f"{value.day} {MONTH_NAMES[value.month - 1]} {value.year}"

    return render_template(
        "transactions.html",
        user_email=g.user["email"],
        user_name=g.user["name"],
        transactions=transactions,
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
        today=today.isoformat(),
        date_range_label=f"{format_date(start_date)} – {format_date(end_date)}",
    )


@app.route("/shared-savings", methods=["GET", "POST"])
@login_required
def shared_savings():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        raw_target_amount = request.form.get("target_amount", "")
        if (
            not name
            or len(name) > 80
            or not re.fullmatch(r"\d+", raw_target_amount)
        ):
            flash("Masukkan nama tabungan dan target yang valid.", "error")
            return redirect(url_for("shared_savings"))
        target_amount = int(raw_target_amount)
        if target_amount <= 0 or target_amount > 9_223_372_036_854_775_807:
            flash("Target tabungan harus lebih besar dari Rp 0.", "error")
            return redirect(url_for("shared_savings"))

        conn = get_db_connection()
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.execute(
            "INSERT INTO shared_savings (creator_user_id, name, target_amount) "
            "VALUES (?, ?, ?)",
            (g.user["id"], name, target_amount),
        )
        shared_savings_id = cursor.lastrowid
        conn.execute(
            "INSERT INTO shared_savings_members "
            "(shared_savings_id, user_id, role) VALUES (?, ?, 'owner')",
            (shared_savings_id, g.user["id"]),
        )
        conn.commit()
        conn.close()
        flash("Tabungan bersama berhasil dibuat.", "success")
        return redirect(
            url_for("shared_savings_detail", group_id=shared_savings_id)
        )

    conn = get_db_connection()
    rows = conn.execute(
        "SELECT s.id, s.name, s.target_amount, m.role, "
        "MAX(0, "
        "(SELECT COALESCE(SUM(c.amount), 0) FROM shared_savings_contributions c "
        "WHERE c.shared_savings_id = s.id) - "
        "(SELECT COALESCE(SUM(w.amount), 0) FROM shared_savings_withdrawals w "
        "WHERE w.shared_savings_id = s.id AND w.status = 'approved')) "
        "AS current_amount, "
        "(SELECT COUNT(*) FROM shared_savings_members members "
        "WHERE members.shared_savings_id = s.id) AS member_count "
        "FROM shared_savings s "
        "JOIN shared_savings_members m ON m.shared_savings_id = s.id "
        "WHERE m.user_id = ? ORDER BY s.id DESC",
        (g.user["id"],),
    ).fetchall()
    conn.close()
    groups = [dict(row) for row in rows]
    for group in groups:
        group["progress_percent"] = min(
            100, round(group["current_amount"] * 100 / group["target_amount"])
        )
    return render_template(
        "shared_savings.html",
        user_email=g.user["email"],
        user_name=g.user["name"],
        groups=groups,
    )


@app.route("/shared-savings/<int:group_id>")
@login_required
def shared_savings_detail(group_id):
    conn = get_db_connection()
    group = conn.execute(
        "SELECT s.*, creator.name AS creator_name, m.role "
        "FROM shared_savings s "
        "JOIN shared_savings_members m ON m.shared_savings_id = s.id "
        "JOIN users creator ON creator.id = s.creator_user_id "
        "WHERE s.id = ? AND m.user_id = ?",
        (group_id, g.user["id"]),
    ).fetchone()
    if group is None:
        conn.close()
        abort(404)

    member_rows = conn.execute(
        "SELECT m.user_id, u.name, m.role, "
        "COALESCE(SUM(c.amount), 0) AS contribution_total, "
        "(SELECT COUNT(*) FROM shared_savings_withdrawals w "
        "WHERE w.shared_savings_id = m.shared_savings_id "
        "AND w.requested_by_user_id = m.user_id AND w.status = 'pending') "
        "AS pending_withdrawal_count "
        "FROM shared_savings_members m "
        "JOIN users u ON u.id = m.user_id "
        "LEFT JOIN shared_savings_contributions c "
        "ON c.shared_savings_id = m.shared_savings_id AND c.user_id = m.user_id "
        "WHERE m.shared_savings_id = ? "
        "GROUP BY m.user_id, u.name, m.role, m.joined_at "
        "ORDER BY CASE m.role WHEN 'owner' THEN 0 ELSE 1 END, u.name COLLATE NOCASE",
        (group_id,),
    ).fetchall()
    contribution_rows = conn.execute(
        "SELECT c.amount, c.contributed_on, "
        "COALESCE(u.name, c.contributor_name) AS name "
        "FROM shared_savings_contributions c "
        "LEFT JOIN users u ON u.id = c.user_id "
        "WHERE c.shared_savings_id = ? "
        "ORDER BY c.contributed_on DESC, c.id DESC",
        (group_id,),
    ).fetchall()
    withdrawal_rows = conn.execute(
        "SELECT w.id, w.requested_by_user_id, w.amount, w.status, w.requested_at, "
        "COALESCE(requester.name, w.requester_name) AS requester_name, "
        "resolver.name AS resolver_name "
        "FROM shared_savings_withdrawals w "
        "LEFT JOIN users requester ON requester.id = w.requested_by_user_id "
        "LEFT JOIN users resolver ON resolver.id = w.resolved_by_user_id "
        "WHERE w.shared_savings_id = ? "
        "ORDER BY w.id DESC",
        (group_id,),
    ).fetchall()
    current_amount, withdrawable_amount = get_shared_savings_balances(conn, group_id)
    available_balance = get_available_monthly_balance(
        conn, g.user["id"], date.today()
    )
    accounts = get_user_financial_accounts(conn, g.user["id"])
    contribution_account_id = next(
        (account["id"] for account in accounts if account["balance"] > 0),
        accounts[0]["id"] if accounts else None,
    )
    now_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
    active_invite = None
    if group["role"] == "owner":
        active_invite = conn.execute(
            "SELECT expires_at FROM shared_savings_invites "
            "WHERE shared_savings_id = ? AND accepted_at IS NULL AND expires_at > ? "
            "ORDER BY id DESC LIMIT 1",
            (group_id, now_utc),
        ).fetchone()
    conn.close()

    members = [dict(row) for row in member_rows]
    for member in members:
        member["display_contribution"] = format_rupiah(
            member["contribution_total"]
        )
        member["can_be_removed"] = (
            member["role"] != "owner"
            and member["contribution_total"] == 0
            and member["pending_withdrawal_count"] == 0
        )
    contributions = []
    for row in contribution_rows:
        contribution = dict(row)
        contribution_date = date.fromisoformat(contribution["contributed_on"])
        contribution["display_date"] = (
            f"{contribution_date.day} {MONTH_NAMES[contribution_date.month - 1]} "
            f"{contribution_date.year}"
        )
        contribution["display_amount"] = format_rupiah(contribution["amount"])
        contributions.append(contribution)

    withdrawal_status_labels = {
        "pending": "Menunggu persetujuan",
        "approved": "Disetujui · tercatat sebagai transfer",
        "rejected": "Ditolak",
        "cancelled": "Dibatalkan",
    }
    withdrawals = []
    for row in withdrawal_rows:
        withdrawal = dict(row)
        withdrawal_date = date.fromisoformat(withdrawal["requested_at"][:10])
        withdrawal["display_date"] = (
            f"{withdrawal_date.day} "
            f"{MONTH_NAMES[withdrawal_date.month - 1]} {withdrawal_date.year}"
        )
        withdrawal["display_amount"] = format_rupiah(withdrawal["amount"])
        withdrawal["status_label"] = withdrawal_status_labels[
            withdrawal["status"]
        ]
        withdrawals.append(withdrawal)

    group_data = dict(group)
    group_data["current_amount"] = current_amount
    group_data["remaining_amount"] = max(
        0, group_data["target_amount"] - current_amount
    )
    group_data["display_current_amount"] = format_rupiah(current_amount)
    group_data["display_target_amount"] = format_rupiah(
        group_data["target_amount"]
    )
    group_data["display_remaining_amount"] = format_rupiah(
        group_data["remaining_amount"]
    )
    group_data["progress_percent"] = min(
        100, round(current_amount * 100 / group_data["target_amount"])
    )
    return render_template(
        "shared_savings_detail.html",
        user_email=g.user["email"],
        user_name=g.user["name"],
        current_user_id=g.user["id"],
        group=group_data,
        members=members,
        contributions=contributions,
        withdrawals=withdrawals,
        available_balance=available_balance,
        display_available_balance=format_rupiah(available_balance),
        accounts=accounts,
        contribution_account_id=contribution_account_id,
        withdrawable_amount=withdrawable_amount,
        display_withdrawable_amount=format_rupiah(withdrawable_amount),
        active_invite=active_invite is not None,
    )


@app.route("/ai-assistant")
@login_required
def ai_assistant():
    return render_template(
        "ai.html",
        user_email=g.user["email"],
        user_name=g.user["name"],
    )


@app.route("/api/dashboard", methods=["GET"])
@login_required
def get_dashboard_data():
    keyword = request.args.get("q", "").strip().lower()
    conn = get_db_connection()

    all_tx = conn.execute(
        "SELECT t.*, a.provider AS account_provider, a.name AS account_name "
        "FROM transactions t LEFT JOIN financial_accounts a ON a.id = t.account_id "
        "WHERE t.user_id = ?"
        + shared_savings_transaction_exclusion_sql("t")
        + " ORDER BY t.date DESC, t.id DESC",
        (g.user["id"],),
    ).fetchall()
    transfer_rows = get_financial_transfer_history(conn, g.user["id"])
    transfer_rows = [
        *transfer_rows,
        *get_shared_savings_transfer_history(conn, g.user["id"]),
    ]
    accounts = get_user_financial_accounts(conn, g.user["id"])
    shared_savings_balance = get_user_shared_savings_balance(
        conn, g.user["id"]
    )
    goals = conn.execute(
        "SELECT * FROM goals WHERE user_id = ? ORDER BY id ASC",
        (g.user["id"],),
    ).fetchall()
    salary_allocations = get_salary_allocation_settings(conn, g.user["id"])
    conn.close()

    today = date.today()
    current_month = today.strftime("%Y-%m")
    month_tx = [row for row in all_tx if row["date"].startswith(current_month)]
    total_income = sum(row["amount"] for row in month_tx if row["type"] == "income")
    all_time_income = sum(row["amount"] for row in all_tx if row["type"] == "income")
    total_expense = sum(row["amount"] for row in month_tx if row["type"] == "expense")
    balance = total_income - total_expense
    total_balance = (
        sum(account["balance"] for account in accounts)
        + shared_savings_balance
    )
    predicted_expense, prediction_status = predict_monthly_expense(total_expense, today)

    categories = [
        "Makan & Minum", "Transportasi", "Belanja", "Tagihan", "Tabungan", "Lainnya"
    ]
    category_totals = {cat: 0 for cat in categories}
    for row in month_tx:
        if row["type"] == "expense":
            cat = row["category"] if row["category"] in category_totals else "Lainnya"
            category_totals[cat] += row["amount"]

    filtered_tx = [
        dict(row)
        for row in all_tx
        if keyword in row["title"].lower() or keyword in row["category"].lower()
    ]
    for row in transfer_rows:
        transfer = dict(row)
        source_label = (
            transfer["from_provider"]
            if transfer["from_provider"] == transfer["from_account_name"]
            else f"{transfer['from_provider']} · {transfer['from_account_name']}"
        )
        destination_label = (
            transfer["to_provider"]
            if transfer["to_provider"] == transfer["to_account_name"]
            else f"{transfer['to_provider']} · {transfer['to_account_name']}"
        )
        transfer["type"] = "transfer"
        transfer["category"] = (
            transfer.get("category") or "Transfer antar-akun"
        )
        transfer["title"] = transfer["note"] or "Transfer antar-akun"
        transfer["from_account_label"] = source_label
        transfer["to_account_label"] = destination_label
        search_text = " ".join(
            (
                transfer["title"],
                transfer["category"],
                source_label,
                destination_label,
            )
        ).lower()
        if keyword in search_text:
            filtered_tx.append(transfer)
    filtered_tx.sort(
        key=lambda transaction: (
            transaction["date"],
            transaction["id"],
            transaction["type"],
        ),
        reverse=True,
    )

    return jsonify({
        "summary": {
            "total_income": total_income,
            "all_time_income": all_time_income,
            "total_expense": total_expense,
            "balance": balance,
            "total_balance": total_balance,
            "predicted_expense": predicted_expense,
            "prediction_status": prediction_status,
            "salary_allocation": {
                "income": total_income,
                "items": calculate_salary_allocation(total_income, salary_allocations),
            },
        },
        "monthly_history": {
            "labels": [MONTH_NAMES[today.month - 1]],
            "income": [total_income],
            "expense": [total_expense],
        },
        "category_totals": category_totals,
        "transactions": filtered_tx[:5],
        "goals": [dict(g) for g in goals],
        "accounts": accounts,
    })


@app.route("/api/transactions", methods=["POST"])
@login_required
def add_transaction():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Data transaksi tidak valid."}), 400
    title = data.get("title", "")
    tx_type = data.get("type", "expense")
    category = data.get("category", "Lainnya")
    amount = data.get("amount")
    raw_transaction_date = data.get("date") or date.today().isoformat()
    account_id = data.get("account_id")

    if (
        not isinstance(title, str)
        or not title.strip()
        or len(title.strip()) > 200
        or tx_type not in ("income", "expense")
        or not isinstance(category, str)
        or not category.strip()
        or len(category.strip()) > 80
        or isinstance(amount, bool)
        or not isinstance(amount, int)
        or amount <= 0
        or amount > 9_223_372_036_854_775_807
        or not isinstance(raw_transaction_date, str)
        or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_transaction_date)
        or (
            account_id is not None
            and (
                isinstance(account_id, bool)
                or not isinstance(account_id, int)
                or account_id <= 0
            )
        )
    ):
        return jsonify({"error": "Data transaksi tidak valid."}), 400
    try:
        transaction_date = date.fromisoformat(raw_transaction_date)
    except ValueError:
        return jsonify({"error": "Tanggal transaksi tidak valid."}), 400
    if transaction_date > date.today():
        return jsonify({"error": "Tanggal transaksi tidak boleh di masa depan."}), 400

    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    if account_id is None:
        account = get_default_financial_account(conn, g.user["id"])
        account_id = None if account is None else account["id"]
    else:
        account = conn.execute(
            "SELECT id FROM financial_accounts "
            "WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
            (account_id, g.user["id"]),
        ).fetchone()
        if account is None:
            conn.rollback()
            conn.close()
            return jsonify({"error": "Rekening tidak ditemukan."}), 404
    if account_id is None:
        conn.rollback()
        conn.close()
        return jsonify({"error": "Tambahkan rekening atau dompet digital terlebih dahulu."}), 400
    if tx_type == "expense":
        current_account_balance = get_account_balance(
            conn, g.user["id"], account_id, transaction_date
        )
        projected_balance = current_account_balance - amount
        if projected_balance < 0:
            conn.rollback()
            conn.close()
            return jsonify({
                "error": (
                    "Saldo rekening tidak cukup untuk pengeluaran ini. "
                    f"Tersedia: {format_rupiah(max(0, current_account_balance))}."
                )
            }), 400
    conn.execute(
        "INSERT INTO transactions "
        "(user_id, account_id, title, date, category, type, amount) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            g.user["id"],
            account_id,
            title.strip(),
            transaction_date.isoformat(),
            category.strip(),
            tx_type,
            amount,
        ),
    )
    conn.commit()
    conn.close()

    return jsonify({
        "message": "Transaksi berhasil ditambahkan",
        "warning": None,
    }), 201


def get_available_monthly_balance(conn, user_id, as_of_date):
    month_start = as_of_date.replace(day=1).isoformat()
    balance = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN t.type = 'income' THEN t.amount "
        "ELSE -t.amount END), 0) AS balance FROM transactions t "
        "WHERE t.user_id = ? AND t.date >= ? AND t.date <= ?"
        + shared_savings_transaction_exclusion_sql("t"),
        (user_id, month_start, as_of_date.isoformat()),
    ).fetchone()["balance"]
    return max(0, balance)


def get_shared_savings_balances(conn, shared_savings_id):
    totals = conn.execute(
        "SELECT "
        "(SELECT COALESCE(SUM(amount), 0) FROM shared_savings_contributions "
        "WHERE shared_savings_id = ?) AS contributions, "
        "(SELECT COALESCE(SUM(amount), 0) FROM shared_savings_withdrawals "
        "WHERE shared_savings_id = ? AND status = 'approved') AS withdrawn, "
        "(SELECT COALESCE(SUM(amount), 0) FROM shared_savings_withdrawals "
        "WHERE shared_savings_id = ? AND status = 'pending') AS pending",
        (shared_savings_id, shared_savings_id, shared_savings_id),
    ).fetchone()
    current_balance = max(0, totals["contributions"] - totals["withdrawn"])
    withdrawable_balance = max(0, current_balance - totals["pending"])
    return current_balance, withdrawable_balance


def get_user_shared_savings_balance(conn, user_id):
    group_ids = conn.execute(
        "SELECT shared_savings_id FROM shared_savings_members WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    return sum(
        get_shared_savings_balances(conn, row["shared_savings_id"])[0]
        for row in group_ids
    )


def get_shared_savings_transfer_history(
    conn, user_id, start_date=None, end_date=None
):
    contribution_conditions = ["c.user_id = ?"]
    contribution_parameters = [user_id]
    withdrawal_conditions = ["w.requested_by_user_id = ?", "w.status = 'approved'"]
    withdrawal_parameters = [user_id]
    refund_conditions = [
        "t.user_id = ?",
        "t.title LIKE 'Pengembalian setoran tabungan bersama:%'",
    ]
    refund_parameters = [user_id]
    withdrawal_date = (
        "COALESCE(linked_transaction.date, substr(w.resolved_at, 1, 10), "
        "substr(w.requested_at, 1, 10))"
    )
    for column, conditions, parameters in (
        ("c.contributed_on", contribution_conditions, contribution_parameters),
        (withdrawal_date, withdrawal_conditions, withdrawal_parameters),
        ("t.date", refund_conditions, refund_parameters),
    ):
        if start_date is not None:
            conditions.append(f"{column} >= ?")
            parameters.append(start_date)
        if end_date is not None:
            conditions.append(f"{column} <= ?")
            parameters.append(end_date)

    contributions = conn.execute(
        "SELECT 1000000000000 + c.id AS id, c.contributed_on AS date, c.amount, "
        "'Setoran tabungan bersama: ' || s.name AS note, "
        "'" + SHARED_SAVINGS_TRANSFER_CATEGORY + "' AS category, "
        "COALESCE(a.provider, 'Akun dihapus') AS from_provider, "
        "COALESCE(a.name, 'Akun dihapus') AS from_account_name, "
        "s.name AS to_provider, s.name AS to_account_name "
        "FROM shared_savings_contributions c "
        "JOIN shared_savings s ON s.id = c.shared_savings_id "
        "LEFT JOIN transactions linked_transaction "
        "ON linked_transaction.id = c.transaction_id "
        "LEFT JOIN financial_accounts a "
        "ON a.id = COALESCE(c.financial_account_id, linked_transaction.account_id) "
        "WHERE " + " AND ".join(contribution_conditions),
        contribution_parameters,
    ).fetchall()
    withdrawals = conn.execute(
        "SELECT 2000000000000 + w.id AS id, " + withdrawal_date + " AS date, "
        "w.amount, 'Penarikan tabungan bersama: ' || s.name AS note, "
        "'" + SHARED_SAVINGS_TRANSFER_CATEGORY + "' AS category, "
        "s.name AS from_provider, s.name AS from_account_name, "
        "COALESCE(a.provider, 'Akun dihapus') AS to_provider, "
        "COALESCE(a.name, 'Akun dihapus') AS to_account_name "
        "FROM shared_savings_withdrawals w "
        "JOIN shared_savings s ON s.id = w.shared_savings_id "
        "LEFT JOIN transactions linked_transaction "
        "ON linked_transaction.id = w.transaction_id "
        "LEFT JOIN financial_accounts a "
        "ON a.id = COALESCE(w.financial_account_id, linked_transaction.account_id) "
        "WHERE " + " AND ".join(withdrawal_conditions),
        withdrawal_parameters,
    ).fetchall()
    refunds = conn.execute(
        "SELECT 3000000000000 + t.id AS id, t.date, t.amount, t.title AS note, "
        "'" + SHARED_SAVINGS_TRANSFER_CATEGORY + "' AS category, "
        "'Tabungan Bersama' AS from_provider, "
        "'Tabungan Bersama' AS from_account_name, "
        "COALESCE(a.provider, 'Akun dihapus') AS to_provider, "
        "COALESCE(a.name, 'Akun dihapus') AS to_account_name "
        "FROM transactions t "
        "LEFT JOIN financial_accounts a ON a.id = t.account_id "
        "WHERE " + " AND ".join(refund_conditions),
        refund_parameters,
    ).fetchall()
    archived_transfers = conn.execute(
        "SELECT 4000000000000 + t.id AS id, t.date, t.amount, t.title AS note, "
        "'" + SHARED_SAVINGS_TRANSFER_CATEGORY + "' AS category, "
        "CASE WHEN t.type = 'expense' "
        "THEN COALESCE(a.provider, 'Akun dihapus') "
        "ELSE 'Tabungan Bersama' END AS from_provider, "
        "CASE WHEN t.type = 'expense' "
        "THEN COALESCE(a.name, 'Akun dihapus') "
        "ELSE 'Tabungan Bersama' END AS from_account_name, "
        "CASE WHEN t.type = 'expense' "
        "THEN substr(t.title, instr(t.title, ': ') + 2) "
        "ELSE COALESCE(a.provider, 'Akun dihapus') END AS to_provider, "
        "CASE WHEN t.type = 'expense' "
        "THEN substr(t.title, instr(t.title, ': ') + 2) "
        "ELSE COALESCE(a.name, 'Akun dihapus') END AS to_account_name "
        "FROM transactions t "
        "LEFT JOIN financial_accounts a ON a.id = t.account_id "
        "WHERE t.user_id = ? "
        "AND t.category = '" + SHARED_SAVINGS_TRANSFER_CATEGORY + "' "
        "AND (t.title LIKE 'Setoran tabungan bersama:%' "
        "OR t.title LIKE 'Penarikan tabungan bersama:%') "
        "AND NOT EXISTS (SELECT 1 FROM shared_savings_contributions c "
        "WHERE c.transaction_id = t.id) "
        "AND NOT EXISTS (SELECT 1 FROM shared_savings_withdrawals w "
        "WHERE w.transaction_id = t.id)"
        + (
            " AND t.date >= ?" if start_date is not None else ""
        )
        + (
            " AND t.date <= ?" if end_date is not None else ""
        ),
        [
            user_id,
            *([start_date] if start_date is not None else []),
            *([end_date] if end_date is not None else []),
        ],
    ).fetchall()
    return sorted(
        [
            dict(row)
            for row in (
                *contributions,
                *withdrawals,
                *refunds,
                *archived_transfers,
            )
        ],
        key=lambda transfer: (transfer["date"], transfer["id"]),
        reverse=True,
    )


def create_shared_savings_transfer_transaction(
    conn, shared_savings_id, user_id, account_id, amount,
    transaction_date, movement, transaction_type,
):
    group = conn.execute(
        "SELECT name FROM shared_savings WHERE id = ?",
        (shared_savings_id,),
    ).fetchone()
    transaction = conn.execute(
        "INSERT INTO transactions "
        "(user_id, account_id, title, date, category, type, amount) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            user_id,
            account_id,
            f"{movement} tabungan bersama: {group['name']}",
            transaction_date.isoformat(),
            SHARED_SAVINGS_TRANSFER_CATEGORY,
            transaction_type,
            amount,
        ),
    )
    return transaction.lastrowid


@app.route("/shared-savings/<int:group_id>/invite", methods=["POST"])
@login_required
def create_shared_savings_invite(group_id):
    conn = get_db_connection()
    membership = conn.execute(
        "SELECT role FROM shared_savings_members "
        "WHERE shared_savings_id = ? AND user_id = ?",
        (group_id, g.user["id"]),
    ).fetchone()
    if membership is None:
        conn.close()
        abort(404)
    if membership["role"] != "owner":
        conn.close()
        abort(403)

    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    created_at = now.isoformat(timespec="seconds")
    expires_at = (now + timedelta(days=7)).isoformat(timespec="seconds")
    conn.execute(
        "DELETE FROM shared_savings_invites "
        "WHERE shared_savings_id = ? AND accepted_at IS NULL",
        (group_id,),
    )
    conn.execute(
        "INSERT INTO shared_savings_invites "
        "(shared_savings_id, token_hash, created_by_user_id, created_at, expires_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (group_id, token_hash, g.user["id"], created_at, expires_at),
    )
    conn.commit()
    conn.close()

    invite_url = url_for("join_shared_savings", token=token, _external=True)
    flash(invite_url, "invite")
    flash("Tautan undangan berlaku 7 hari dan hanya bisa dipakai satu akun.", "success")
    return redirect(url_for("shared_savings_detail", group_id=group_id))


@app.route("/shared-savings/<int:group_id>/invite/revoke", methods=["POST"])
@login_required
def revoke_shared_savings_invite(group_id):
    conn = get_db_connection()
    membership = conn.execute(
        "SELECT role FROM shared_savings_members "
        "WHERE shared_savings_id = ? AND user_id = ?",
        (group_id, g.user["id"]),
    ).fetchone()
    if membership is None:
        conn.close()
        abort(404)
    if membership["role"] != "owner":
        conn.close()
        abort(403)
    conn.execute(
        "DELETE FROM shared_savings_invites "
        "WHERE shared_savings_id = ? AND accepted_at IS NULL",
        (group_id,),
    )
    conn.commit()
    conn.close()
    flash("Tautan undangan yang belum digunakan sudah dibatalkan.", "success")
    return redirect(url_for("shared_savings_detail", group_id=group_id))


@app.route("/shared-savings/join/<token>", methods=["GET", "POST"])
@login_required
def join_shared_savings(token):
    if not re.fullmatch(r"[A-Za-z0-9_-]{40,64}", token):
        abort(404)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn = get_db_connection()
    invite = conn.execute(
        "SELECT i.id, i.shared_savings_id, s.name, s.target_amount, "
        "creator.name AS creator_name "
        "FROM shared_savings_invites i "
        "JOIN shared_savings s ON s.id = i.shared_savings_id "
        "JOIN users creator ON creator.id = s.creator_user_id "
        "WHERE i.token_hash = ? AND i.accepted_at IS NULL AND i.expires_at > ?",
        (token_hash, now_utc),
    ).fetchone()
    if invite is None:
        conn.close()
        abort(404)

    membership = conn.execute(
        "SELECT 1 FROM shared_savings_members "
        "WHERE shared_savings_id = ? AND user_id = ?",
        (invite["shared_savings_id"], g.user["id"]),
    ).fetchone()
    if membership is not None:
        conn.close()
        return redirect(
            url_for("shared_savings_detail", group_id=invite["shared_savings_id"])
        )

    if request.method == "POST":
        conn.execute("BEGIN IMMEDIATE")
        invite = conn.execute(
            "SELECT i.id, i.shared_savings_id, s.name, s.target_amount, "
            "creator.name AS creator_name "
            "FROM shared_savings_invites i "
            "JOIN shared_savings s ON s.id = i.shared_savings_id "
            "JOIN users creator ON creator.id = s.creator_user_id "
            "WHERE i.token_hash = ? AND i.accepted_at IS NULL AND i.expires_at > ?",
            (
                token_hash,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            ),
        ).fetchone()
        if invite is None:
            conn.rollback()
            conn.close()
            abort(404)
        membership = conn.execute(
            "SELECT 1 FROM shared_savings_members "
            "WHERE shared_savings_id = ? AND user_id = ?",
            (invite["shared_savings_id"], g.user["id"]),
        ).fetchone()
        if membership is not None:
            conn.rollback()
            conn.close()
            return redirect(
                url_for("shared_savings_detail", group_id=invite["shared_savings_id"])
            )

        conn.execute(
            "INSERT INTO shared_savings_members "
            "(shared_savings_id, user_id, role) VALUES (?, ?, 'member')",
            (invite["shared_savings_id"], g.user["id"]),
        )
        conn.execute(
            "UPDATE shared_savings_invites "
            "SET accepted_by_user_id = ?, accepted_at = ? WHERE id = ?",
            (
                g.user["id"],
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                invite["id"],
            ),
        )
        conn.commit()
        conn.close()
        flash("Kamu berhasil bergabung ke tabungan bersama.", "success")
        return redirect(
            url_for("shared_savings_detail", group_id=invite["shared_savings_id"])
        )

    conn.close()
    return render_template(
        "shared_savings_join.html",
        user_name=g.user["name"],
        invite=dict(invite),
    )


@app.route("/shared-savings/<int:group_id>/settings", methods=["POST"])
@login_required
def update_shared_savings(group_id):
    name = request.form.get("name", "").strip()
    raw_target_amount = request.form.get("target_amount", "")
    if (
        not name
        or len(name) > 80
        or not re.fullmatch(r"\d+", raw_target_amount)
    ):
        flash("Masukkan nama tabungan dan target yang valid.", "error")
        return redirect(url_for("shared_savings_detail", group_id=group_id))
    target_amount = int(raw_target_amount)
    if target_amount <= 0 or target_amount > 9_223_372_036_854_775_807:
        flash("Target tabungan harus lebih besar dari Rp 0.", "error")
        return redirect(url_for("shared_savings_detail", group_id=group_id))

    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    membership = conn.execute(
        "SELECT role FROM shared_savings_members "
        "WHERE shared_savings_id = ? AND user_id = ?",
        (group_id, g.user["id"]),
    ).fetchone()
    if membership is None:
        conn.rollback()
        conn.close()
        abort(404)
    if membership["role"] != "owner":
        conn.rollback()
        conn.close()
        abort(403)
    current_amount, _ = get_shared_savings_balances(conn, group_id)
    if target_amount < current_amount:
        conn.rollback()
        conn.close()
        flash("Target baru tidak boleh lebih kecil dari total tabungan bersama.", "error")
        return redirect(url_for("shared_savings_detail", group_id=group_id))
    conn.execute(
        "UPDATE shared_savings SET name = ?, target_amount = ? WHERE id = ?",
        (name, target_amount, group_id),
    )
    conn.commit()
    conn.close()
    flash("Pengaturan tabungan bersama berhasil diperbarui.", "success")
    return redirect(url_for("shared_savings_detail", group_id=group_id))


@app.route("/shared-savings/<int:group_id>/delete", methods=["POST"])
@login_required
def delete_shared_savings(group_id):
    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    owner = conn.execute(
        "SELECT role FROM shared_savings_members "
        "WHERE shared_savings_id = ? AND user_id = ?",
        (group_id, g.user["id"]),
    ).fetchone()
    if owner is None:
        conn.rollback()
        conn.close()
        abort(404)
    if owner["role"] != "owner":
        conn.rollback()
        conn.close()
        abort(403)
    if request.form.get("confirmation") != "HAPUS GRUP":
        conn.rollback()
        conn.close()
        flash("Ketik HAPUS GRUP untuk mengonfirmasi penghapusan.", "error")
        return redirect(url_for("shared_savings_detail", group_id=group_id))

    group = conn.execute(
        "SELECT name FROM shared_savings WHERE id = ?", (group_id,)
    ).fetchone()
    current_balance, _ = get_shared_savings_balances(conn, group_id)
    contributors = conn.execute(
        "SELECT user_id, financial_account_id, SUM(amount) AS contributed "
        "FROM shared_savings_contributions "
        "WHERE shared_savings_id = ? "
        "GROUP BY user_id, financial_account_id "
        "ORDER BY user_id, financial_account_id",
        (group_id,),
    ).fetchall()
    unidentified_contributions = any(
        row["user_id"] is None and row["contributed"] > 0
        for row in contributors
    )
    identified_contributors = []
    for row in contributors:
        if row["user_id"] is None:
            continue
        account_id = row["financial_account_id"]
        if account_id is not None:
            active_account = conn.execute(
                "SELECT id FROM financial_accounts "
                "WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
                (account_id, row["user_id"]),
            ).fetchone()
            if active_account is None:
                account_id = None
        if account_id is None:
            default_account = get_default_financial_account(conn, row["user_id"])
            account_id = None if default_account is None else default_account["id"]
        if account_id is None:
            conn.rollback()
            conn.close()
            flash(
                "Penyetor belum memiliki rekening untuk menerima pengembalian. "
                "Grup belum dihapus.",
                "error",
            )
            return redirect(url_for("shared_savings_detail", group_id=group_id))
        identified_contributors.append(
            (row["user_id"], account_id, row["contributed"])
        )
    total_identified_contributions = sum(
        row[2] for row in identified_contributors
    )
    if current_balance > 0 and unidentified_contributions:
        conn.rollback()
        conn.close()
        flash(
            "Saldo mencakup setoran dari akun yang sudah dihapus dan tidak dapat "
            "dikembalikan. Grup belum dihapus.",
            "error",
        )
        return redirect(url_for("shared_savings_detail", group_id=group_id))
    if current_balance > 0 and total_identified_contributions == 0:
        conn.rollback()
        conn.close()
        flash(
            "Saldo tabungan tidak memiliki akun penyetor yang bisa menerima "
            "pengembalian. Grup belum dihapus.",
            "error",
        )
        return redirect(url_for("shared_savings_detail", group_id=group_id))

    if current_balance > 0:
        refunds = []
        for user_id, account_id, contributed in identified_contributors:
            refund, remainder = divmod(
                contributed * current_balance,
                total_identified_contributions,
            )
            refunds.append([user_id, account_id, refund, remainder])
        undistributed_amount = current_balance - sum(
            refund[2] for refund in refunds
        )
        refund_order = sorted(
            range(len(refunds)),
            key=lambda index: (
                -refunds[index][3],
                refunds[index][0],
                refunds[index][1],
            ),
        )
        for index in refund_order[:undistributed_amount]:
            refunds[index][2] += 1
        for user_id, account_id, amount, _ in refunds:
            if amount > 0:
                conn.execute(
                    "INSERT INTO transactions "
                    "(user_id, account_id, title, date, category, type, amount) "
                    "VALUES (?, ?, ?, ?, ?, 'income', ?)",
                    (
                        user_id,
                        account_id,
                        f"Pengembalian setoran tabungan bersama: {group['name']}",
                        date.today().isoformat(),
                        SHARED_SAVINGS_TRANSFER_CATEGORY,
                        amount,
                    ),
                )
    for related_table in (
        "shared_savings_contributions",
        "shared_savings_withdrawals",
    ):
        conn.execute(
            "UPDATE transactions SET category = ? "
            f"WHERE id IN (SELECT transaction_id FROM {related_table} "
            "WHERE shared_savings_id = ? AND transaction_id IS NOT NULL)",
            (SHARED_SAVINGS_TRANSFER_CATEGORY, group_id),
        )
    conn.execute("DELETE FROM shared_savings WHERE id = ?", (group_id,))
    conn.commit()
    conn.close()
    flash(
        "Tabungan bersama dihapus dan saldo tersisa dikembalikan ke akun penyetor.",
        "success",
    )
    return redirect(url_for("shared_savings"))


@app.route(
    "/shared-savings/<int:group_id>/members/<int:member_user_id>/remove",
    methods=["POST"],
)
@login_required
def remove_shared_savings_member(group_id, member_user_id):
    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    owner = conn.execute(
        "SELECT role FROM shared_savings_members "
        "WHERE shared_savings_id = ? AND user_id = ?",
        (group_id, g.user["id"]),
    ).fetchone()
    if owner is None:
        conn.rollback()
        conn.close()
        abort(404)
    if owner["role"] != "owner":
        conn.rollback()
        conn.close()
        abort(403)
    member = conn.execute(
        "SELECT m.role, COALESCE(SUM(c.amount), 0) AS contribution_total "
        "FROM shared_savings_members m "
        "LEFT JOIN shared_savings_contributions c "
        "ON c.shared_savings_id = m.shared_savings_id AND c.user_id = m.user_id "
        "WHERE m.shared_savings_id = ? AND m.user_id = ? "
        "GROUP BY m.role",
        (group_id, member_user_id),
    ).fetchone()
    if member is None or member["role"] == "owner":
        conn.rollback()
        conn.close()
        abort(404)
    pending_withdrawal = conn.execute(
        "SELECT 1 FROM shared_savings_withdrawals "
        "WHERE shared_savings_id = ? AND requested_by_user_id = ? "
        "AND status = 'pending' LIMIT 1",
        (group_id, member_user_id),
    ).fetchone()
    if pending_withdrawal is not None:
        conn.rollback()
        conn.close()
        flash(
            "Anggota dengan permintaan penarikan yang menunggu persetujuan "
            "tidak dapat dikeluarkan.",
            "error",
        )
        return redirect(url_for("shared_savings_detail", group_id=group_id))
    if member["contribution_total"] > 0:
        conn.rollback()
        conn.close()
        flash(
            "Anggota yang sudah menyetor tidak dapat dikeluarkan agar riwayat kontribusinya tetap utuh.",
            "error",
        )
        return redirect(url_for("shared_savings_detail", group_id=group_id))
    conn.execute(
        "DELETE FROM shared_savings_members "
        "WHERE shared_savings_id = ? AND user_id = ?",
        (group_id, member_user_id),
    )
    conn.commit()
    conn.close()
    flash("Anggota berhasil dikeluarkan dari tabungan bersama.", "success")
    return redirect(url_for("shared_savings_detail", group_id=group_id))


@app.route("/shared-savings/<int:group_id>/contributions", methods=["POST"])
@login_required
def add_shared_savings_contribution(group_id):
    raw_amount = request.form.get("amount", "")
    if not re.fullmatch(r"\d+", raw_amount):
        flash("Masukkan nominal setoran yang valid.", "error")
        return redirect(url_for("shared_savings_detail", group_id=group_id))
    amount = int(raw_amount)
    if amount <= 0 or amount > 9_223_372_036_854_775_807:
        flash("Nominal setoran harus lebih besar dari Rp 0.", "error")
        return redirect(url_for("shared_savings_detail", group_id=group_id))

    today = date.today()
    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    group = conn.execute(
        "SELECT s.name, s.target_amount "
        "FROM shared_savings s "
        "JOIN shared_savings_members m ON m.shared_savings_id = s.id "
        "WHERE s.id = ? AND m.user_id = ?",
        (group_id, g.user["id"]),
    ).fetchone()
    if group is None:
        conn.rollback()
        conn.close()
        abort(404)

    account = get_selected_financial_account(
        conn, g.user["id"], request.form.get("account_id")
    )
    if account is None:
        conn.rollback()
        conn.close()
        flash("Pilih rekening atau dompet digital milikmu yang masih aktif.", "error")
        return redirect(url_for("shared_savings_detail", group_id=group_id))
    available_balance = get_available_monthly_balance(conn, g.user["id"], today)
    account_balance = get_account_balance(
        conn, g.user["id"], account["id"], today
    )
    if amount > min(available_balance, account_balance):
        conn.rollback()
        conn.close()
        flash(
            "Saldo bulan ini tidak cukup atau saldo rekening tidak cukup untuk setoran. "
            f"Saldo rekening tersedia: {format_rupiah(max(0, account_balance))}.",
            "error",
        )
        return redirect(url_for("shared_savings_detail", group_id=group_id))
    current_amount, _ = get_shared_savings_balances(conn, group_id)
    remaining_amount = max(0, group["target_amount"] - current_amount)
    if amount > remaining_amount:
        conn.rollback()
        conn.close()
        flash(
            "Nominal melebihi sisa target sebesar "
            f"{format_rupiah(remaining_amount)}.",
            "error",
        )
        return redirect(url_for("shared_savings_detail", group_id=group_id))

    transaction_id = create_shared_savings_transfer_transaction(
        conn,
        group_id,
        g.user["id"],
        account["id"],
        amount,
        today,
        "Setoran",
        "expense",
    )
    conn.execute(
        "INSERT INTO shared_savings_contributions "
        "(shared_savings_id, user_id, financial_account_id, contributor_name, "
        "transaction_id, amount, contributed_on) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            group_id,
            g.user["id"],
            account["id"],
            g.user["name"],
            transaction_id,
            amount,
            today.isoformat(),
        ),
    )
    conn.commit()
    conn.close()
    flash(
        "Setoran berhasil dicatat sebagai transfer ke tabungan bersama.",
        "success",
    )
    return redirect(url_for("shared_savings_detail", group_id=group_id))


@app.route("/shared-savings/<int:group_id>/withdrawals", methods=["POST"])
@login_required
def request_shared_savings_withdrawal(group_id):
    raw_amount = request.form.get("amount", "")
    if not re.fullmatch(r"\d+", raw_amount):
        flash("Masukkan nominal penarikan yang valid.", "error")
        return redirect(url_for("shared_savings_detail", group_id=group_id))
    amount = int(raw_amount)
    if amount <= 0 or amount > 9_223_372_036_854_775_807:
        flash("Nominal penarikan harus lebih besar dari Rp 0.", "error")
        return redirect(url_for("shared_savings_detail", group_id=group_id))

    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    group = conn.execute(
        "SELECT s.name, m.role FROM shared_savings s "
        "JOIN shared_savings_members m ON m.shared_savings_id = s.id "
        "WHERE s.id = ? AND m.user_id = ?",
        (group_id, g.user["id"]),
    ).fetchone()
    if group is None:
        conn.rollback()
        conn.close()
        abort(404)

    account = get_selected_financial_account(
        conn, g.user["id"], request.form.get("account_id")
    )
    if account is None:
        conn.rollback()
        conn.close()
        flash("Pilih rekening atau dompet digital milikmu yang masih aktif.", "error")
        return redirect(url_for("shared_savings_detail", group_id=group_id))
    _, withdrawable_amount = get_shared_savings_balances(conn, group_id)
    if amount > withdrawable_amount:
        conn.rollback()
        conn.close()
        flash(
            "Saldo yang dapat ditarik tidak cukup. "
            f"Tersedia: {format_rupiah(withdrawable_amount)}.",
            "error",
        )
        return redirect(url_for("shared_savings_detail", group_id=group_id))

    requested_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if group["role"] == "owner":
        transaction_id = create_shared_savings_transfer_transaction(
            conn,
            group_id,
            g.user["id"],
            account["id"],
            amount,
            date.today(),
            "Penarikan",
            "income",
        )
        conn.execute(
            "INSERT INTO shared_savings_withdrawals "
            "(shared_savings_id, requested_by_user_id, financial_account_id, "
            "requester_name, amount, status, requested_at, resolved_by_user_id, "
            "resolved_at, transaction_id) "
            "VALUES (?, ?, ?, ?, ?, 'approved', ?, ?, ?, ?)",
            (
                group_id,
                g.user["id"],
                account["id"],
                g.user["name"],
                amount,
                requested_at,
                g.user["id"],
                requested_at,
                transaction_id,
            ),
        )
        success_message = (
            "Penarikan berhasil dicatat sebagai transfer ke rekeningmu."
        )
    else:
        conn.execute(
            "INSERT INTO shared_savings_withdrawals "
            "(shared_savings_id, requested_by_user_id, financial_account_id, "
            "requester_name, amount, status, requested_at) "
            "VALUES (?, ?, ?, ?, ?, 'pending', ?)",
            (
                group_id,
                g.user["id"],
                account["id"],
                g.user["name"],
                amount,
                requested_at,
            ),
        )
        success_message = (
            "Permintaan penarikan menunggu persetujuan pembuat. "
            "Transfer dicatat setelah disetujui."
        )
    conn.commit()
    conn.close()
    flash(success_message, "success")
    return redirect(url_for("shared_savings_detail", group_id=group_id))


@app.route(
    "/shared-savings/<int:group_id>/withdrawals/<int:withdrawal_id>/<decision>",
    methods=["POST"],
)
@login_required
def resolve_shared_savings_withdrawal(group_id, withdrawal_id, decision):
    if decision not in ("approve", "reject"):
        abort(404)

    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    owner = conn.execute(
        "SELECT role FROM shared_savings_members "
        "WHERE shared_savings_id = ? AND user_id = ?",
        (group_id, g.user["id"]),
    ).fetchone()
    if owner is None:
        conn.rollback()
        conn.close()
        abort(404)
    if owner["role"] != "owner":
        conn.rollback()
        conn.close()
        abort(403)

    withdrawal = conn.execute(
        "SELECT requested_by_user_id, financial_account_id, amount "
        "FROM shared_savings_withdrawals "
        "WHERE id = ? AND shared_savings_id = ? AND status = 'pending'",
        (withdrawal_id, group_id),
    ).fetchone()
    if withdrawal is None:
        conn.rollback()
        conn.close()
        abort(404)

    if decision == "approve":
        current_amount, _ = get_shared_savings_balances(conn, group_id)
        if withdrawal["amount"] > current_amount:
            conn.rollback()
            conn.close()
            flash(
                "Saldo tabungan bersama tidak cukup untuk menyetujui penarikan ini.",
                "error",
            )
            return redirect(url_for("shared_savings_detail", group_id=group_id))
        destination_account_id = withdrawal["financial_account_id"]
        if destination_account_id is not None:
            active_account = conn.execute(
                "SELECT id FROM financial_accounts "
                "WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
                (destination_account_id, withdrawal["requested_by_user_id"]),
            ).fetchone()
            if active_account is None:
                destination_account_id = None
        if destination_account_id is None:
            destination_account = get_default_financial_account(
                conn, withdrawal["requested_by_user_id"]
            )
            if destination_account is None:
                conn.rollback()
                conn.close()
                flash(
                    "Pemohon belum memiliki rekening untuk menerima penarikan.",
                    "error",
                )
                return redirect(url_for("shared_savings_detail", group_id=group_id))
            destination_account_id = destination_account["id"]
        transaction_id = create_shared_savings_transfer_transaction(
            conn,
            group_id,
            withdrawal["requested_by_user_id"],
            destination_account_id,
            withdrawal["amount"],
            date.today(),
            "Penarikan",
            "income",
        )
        conn.execute(
            "UPDATE shared_savings_withdrawals "
            "SET status = 'approved', resolved_by_user_id = ?, resolved_at = ?, "
            "transaction_id = ? WHERE id = ? AND status = 'pending'",
            (
                g.user["id"],
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                transaction_id,
                withdrawal_id,
            ),
        )
        message = "Penarikan disetujui dan dicatat sebagai transfer pemohon."
    else:
        conn.execute(
            "UPDATE shared_savings_withdrawals "
            "SET status = 'rejected', resolved_by_user_id = ?, resolved_at = ? "
            "WHERE id = ? AND status = 'pending'",
            (
                g.user["id"],
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                withdrawal_id,
            ),
        )
        message = "Permintaan penarikan ditolak."
    conn.commit()
    conn.close()
    flash(message, "success")
    return redirect(url_for("shared_savings_detail", group_id=group_id))


@app.route(
    "/shared-savings/<int:group_id>/withdrawals/<int:withdrawal_id>/cancel",
    methods=["POST"],
)
@login_required
def cancel_shared_savings_withdrawal(group_id, withdrawal_id):
    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    member = conn.execute(
        "SELECT 1 FROM shared_savings_members "
        "WHERE shared_savings_id = ? AND user_id = ?",
        (group_id, g.user["id"]),
    ).fetchone()
    if member is None:
        conn.rollback()
        conn.close()
        abort(404)
    cursor = conn.execute(
        "UPDATE shared_savings_withdrawals "
        "SET status = 'cancelled', resolved_by_user_id = ?, resolved_at = ? "
        "WHERE id = ? AND shared_savings_id = ? AND requested_by_user_id = ? "
        "AND status = 'pending'",
        (
            g.user["id"],
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            withdrawal_id,
            group_id,
            g.user["id"],
        ),
    )
    if cursor.rowcount == 0:
        conn.rollback()
        conn.close()
        abort(404)
    conn.commit()
    conn.close()
    flash("Permintaan penarikan berhasil dibatalkan.", "success")
    return redirect(url_for("shared_savings_detail", group_id=group_id))


@app.route("/api/transactions/export")
@login_required
def export_transactions():
    export_format = request.args.get("format", "csv").lower()
    if export_format not in ("csv", "pdf"):
        return jsonify({"error": "Format ekspor harus CSV atau PDF."}), 400

    today = date.today()
    earliest_day = today - timedelta(days=29)
    raw_start_date = request.args.get("start_date", earliest_day.isoformat())
    raw_end_date = request.args.get("end_date", today.isoformat())
    if (
        not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_start_date)
        or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_end_date)
    ):
        return jsonify({"error": "Format tanggal ekspor tidak valid."}), 400
    try:
        start_date = date.fromisoformat(raw_start_date)
        end_date = date.fromisoformat(raw_end_date)
    except ValueError:
        return jsonify({"error": "Tanggal ekspor tidak valid."}), 400
    if (
        start_date < earliest_day
        or start_date > end_date
        or end_date > today
    ):
        return jsonify({
            "error": "Pilih rentang tanggal dalam 30 hari terakhir sampai hari ini."
        }), 400

    conn = get_db_connection()
    transaction_rows = conn.execute(
        "SELECT t.id, t.title, t.date, t.category, t.type, t.amount, "
        "CASE WHEN a.provider IS NULL THEN 'Belum ditautkan' "
        "WHEN a.name = a.provider THEN a.provider "
        "ELSE a.provider || ' · ' || a.name END AS account_name "
        "FROM transactions t LEFT JOIN financial_accounts a ON a.id = t.account_id "
        "WHERE t.user_id = ? AND t.date >= ? AND t.date <= ?"
        + shared_savings_transaction_exclusion_sql("t")
        + " "
        "ORDER BY t.date DESC, t.id DESC",
        (g.user["id"], start_date.isoformat(), end_date.isoformat()),
    ).fetchall()
    transfer_rows = get_financial_transfer_history(
        conn,
        g.user["id"],
        start_date.isoformat(),
        end_date.isoformat(),
    )
    transfer_rows = [
        *transfer_rows,
        *get_shared_savings_transfer_history(
            conn,
            g.user["id"],
            start_date.isoformat(),
            end_date.isoformat(),
        ),
    ]
    conn.close()
    transactions = [dict(transaction) for transaction in transaction_rows]
    for row in transfer_rows:
        transfer = dict(row)
        source_label = (
            transfer["from_provider"]
            if transfer["from_provider"] == transfer["from_account_name"]
            else f"{transfer['from_provider']} · {transfer['from_account_name']}"
        )
        destination_label = (
            transfer["to_provider"]
            if transfer["to_provider"] == transfer["to_account_name"]
            else f"{transfer['to_provider']} · {transfer['to_account_name']}"
        )
        transactions.append({
            "title": transfer["note"] or "Transfer antar-akun",
            "date": transfer["date"],
            "category": transfer.get("category") or "Transfer antar-akun",
            "type": "transfer",
            "amount": transfer["amount"],
            "account_name": f"{source_label} → {destination_label}",
            "id": transfer["id"],
        })
    transactions.sort(
        key=lambda transaction: (
            transaction["date"],
            transaction.get("id", 0),
            transaction["type"],
        ),
        reverse=True,
    )
    filename = f"riwayat-transaksi-{start_date.isoformat()}-{end_date.isoformat()}"

    if export_format == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow([
            "Tanggal", "Judul", "Jenis", "Kategori", "Akun", "Nominal (Rp)"
        ])
        for transaction in transactions:
            title = transaction["title"]
            if title.lstrip().startswith(("=", "+", "-", "@")):
                title = "'" + title
            category = transaction["category"]
            if category.lstrip().startswith(("=", "+", "-", "@")):
                category = "'" + category
            account_name = transaction["account_name"]
            if account_name.lstrip().startswith(("=", "+", "-", "@")):
                account_name = "'" + account_name
            writer.writerow([
                transaction["date"],
                title,
                {
                    "income": "Pemasukan",
                    "expense": "Pengeluaran",
                    "transfer": "Transfer",
                }[transaction["type"]],
                category,
                account_name,
                transaction["amount"],
            ])
        return Response(
            output.getvalue().encode("utf-8-sig"),
            mimetype="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'},
        )

    buffer = io.BytesIO()
    styles = getSampleStyleSheet()
    body_style = styles["BodyText"]
    body_style.fontSize = 8
    body_style.leading = 10
    title_style = styles["Title"]
    title_style.fontSize = 16
    title_style.leading = 20
    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
    )
    table_data = [[
        "Tanggal", "Judul", "Jenis", "Kategori", "Akun", "Nominal (Rp)"
    ]]
    income_total = 0
    expense_total = 0
    transfer_total = 0
    for transaction in transactions:
        is_income = transaction["type"] == "income"
        is_expense = transaction["type"] == "expense"
        income_total += transaction["amount"] if is_income else 0
        expense_total += transaction["amount"] if is_expense else 0
        transfer_total += transaction["amount"] if transaction["type"] == "transfer" else 0
        title = html_escape(
            transaction["title"].encode("cp1252", "replace").decode("cp1252")
        )
        category = html_escape(
            transaction["category"].encode("cp1252", "replace").decode("cp1252")
        )
        account_name = html_escape(
            transaction["account_name"].encode("cp1252", "replace").decode("cp1252")
        )
        table_data.append([
            transaction["date"],
            Paragraph(title, body_style),
            "Pemasukan" if is_income else "Pengeluaran" if is_expense else "Transfer",
            Paragraph(category, body_style),
            Paragraph(account_name, body_style),
            format_rupiah(transaction["amount"]),
        ])
    table = Table(
        table_data,
        colWidths=[25 * mm, 70 * mm, 30 * mm, 38 * mm, 45 * mm, 40 * mm],
        repeatRows=1,
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1D4ED8")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("LEADING", (0, 0), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("ALIGN", (-1, 1), (-1, -1), "RIGHT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    document.build([
        Paragraph("Riwayat Transaksi", title_style),
        Paragraph(
            f"Periode {start_date.isoformat()} sampai {end_date.isoformat()} "
            f"({len(transactions)} transaksi)",
            body_style,
        ),
        Spacer(1, 5 * mm),
        Paragraph(
            f"Total pemasukan: {format_rupiah(income_total)}"
            f" &nbsp;&nbsp; Total pengeluaran: {format_rupiah(expense_total)}"
            f" &nbsp;&nbsp; Total transfer: {format_rupiah(transfer_total)}",
            body_style,
        ),
        Spacer(1, 4 * mm),
        table,
    ])
    return Response(
        buffer.getvalue(),
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}.pdf"'},
    )


@app.route("/api/goals", methods=["POST"])
@login_required
def add_goal():
    data = request.get_json() or {}
    if not isinstance(data, dict):
        return jsonify({"error": "Data tujuan tidak valid"}), 400
    name = data.get("name", "")
    if not isinstance(name, str):
        return jsonify({"error": "Data tujuan tidak valid"}), 400
    name = name.strip()
    current_amount = data.get("current_amount", 0)
    target_amount = data.get("target_amount", 0)

    if (
        not name
        or isinstance(current_amount, bool)
        or not isinstance(current_amount, int)
        or current_amount < 0
        or current_amount > 9_223_372_036_854_775_807
        or isinstance(target_amount, bool)
        or not isinstance(target_amount, int)
        or target_amount <= 0
        or target_amount > 9_223_372_036_854_775_807
        or current_amount > target_amount
    ):
        return jsonify({"error": "Data tujuan tidak valid"}), 400

    current_amount_date = data.get("current_amount_date")
    initial_deposit_date = date.today().isoformat()
    if current_amount > 0:
        if (
            not isinstance(current_amount_date, str)
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", current_amount_date)
        ):
            return jsonify({"error": "Tanggal setoran awal wajib diisi."}), 400
        try:
            parsed_initial_date = date.fromisoformat(current_amount_date)
        except ValueError:
            return jsonify({"error": "Tanggal setoran awal tidak valid."}), 400
        if parsed_initial_date > date.today():
            return jsonify({"error": "Tanggal setoran awal tidak boleh di masa depan."}), 400
        initial_deposit_date = parsed_initial_date.isoformat()

    monthly_contribution = data.get("monthly_contribution")
    deposit_day = data.get("deposit_day")
    no_schedule = monthly_contribution is None and deposit_day is None
    if not no_schedule and (
        isinstance(monthly_contribution, bool)
        or not isinstance(monthly_contribution, int)
        or monthly_contribution <= 0
        or monthly_contribution > 9_223_372_036_854_775_807
        or isinstance(deposit_day, bool)
        or not isinstance(deposit_day, int)
        or not 1 <= deposit_day <= 31
    ):
        return jsonify({
            "error": "Isi nominal setoran dan tanggal pengingat (1 sampai 31), atau kosongkan keduanya."
        }), 400

    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    default_account = get_default_financial_account(conn, g.user["id"])
    if current_amount > 0:
        if default_account is None:
            conn.rollback()
            conn.close()
            return jsonify({
                "error": "Tambahkan rekening atau dompet digital sebelum mencatat setoran."
            }), 400
        available_balance = get_available_monthly_balance(
            conn, g.user["id"], date.fromisoformat(initial_deposit_date)
        )
        account_balance = get_account_balance(
            conn,
            g.user["id"],
            default_account["id"],
            date.fromisoformat(initial_deposit_date),
        )
        if current_amount > min(available_balance, account_balance):
            conn.rollback()
            conn.close()
            return jsonify({
                "error": (
                    "Saldo rekening atau saldo bulan ini tidak cukup untuk setoran awal. "
                    f"Saldo tersedia: {format_rupiah(max(0, min(available_balance, account_balance)))}."
                )
            }), 400
    conn.execute(
        "INSERT INTO goals (user_id, name, icon, current_amount, target_amount, "
        "monthly_contribution, deposit_day) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            g.user["id"],
            name,
            "🎯",
            current_amount,
            target_amount,
            0 if no_schedule else monthly_contribution,
            None if no_schedule else deposit_day,
        ),
    )
    if current_amount > 0:
        conn.execute(
            "INSERT INTO transactions "
            "(user_id, account_id, title, date, category, type, amount) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                g.user["id"],
                default_account["id"],
                f"Setoran awal tujuan: {name}",
                initial_deposit_date,
                "Tabungan",
                "expense",
                current_amount,
            ),
        )
    conn.commit()
    conn.close()

    return jsonify({"message": "Tujuan finansial berhasil dibuat"}), 201


@app.route("/api/goals/<int:goal_id>/save", methods=["POST"])
@login_required
def add_goal_saving(goal_id):
    data = request.get_json() or {}
    if not isinstance(data, dict):
        return jsonify({"error": "Data setoran tidak valid."}), 400
    addition = data.get("amount")
    raw_transaction_date = data.get("date")
    if (
        isinstance(addition, bool)
        or not isinstance(addition, int)
        or addition <= 0
        or addition > 9_223_372_036_854_775_807
        or not isinstance(raw_transaction_date, str)
        or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_transaction_date)
    ):
        return jsonify({"error": "Masukkan nominal setoran dan tanggal yang valid."}), 400
    try:
        transaction_date = date.fromisoformat(raw_transaction_date)
    except ValueError:
        return jsonify({"error": "Tanggal setoran tidak valid."}), 400
    if transaction_date > date.today():
        return jsonify({"error": "Tanggal setoran tidak boleh di masa depan."}), 400

    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    goal = conn.execute(
        "SELECT * FROM goals WHERE id = ? AND user_id = ?",
        (goal_id, g.user["id"]),
    ).fetchone()
    if not goal:
        conn.rollback()
        conn.close()
        return jsonify({"error": "Tujuan tidak ditemukan"}), 404

    remaining = max(0, goal["target_amount"] - goal["current_amount"])
    if addition > remaining:
        conn.rollback()
        conn.close()
        return jsonify({
            "error": f"Nominal melebihi sisa target sebesar {format_rupiah(remaining)}."
        }), 400

    available_balance = get_available_monthly_balance(
        conn, g.user["id"], transaction_date
    )
    default_account = get_default_financial_account(conn, g.user["id"])
    if default_account is None:
        conn.rollback()
        conn.close()
        return jsonify({
            "error": "Tambahkan rekening atau dompet digital sebelum mencatat setoran."
        }), 400
    account_balance = get_account_balance(
        conn, g.user["id"], default_account["id"], transaction_date
    )
    if addition > min(available_balance, account_balance):
        conn.rollback()
        conn.close()
        return jsonify({
            "error": (
                "Saldo rekening atau saldo bulan ini tidak cukup untuk setoran. "
                f"Saldo tersedia: {format_rupiah(max(0, min(available_balance, account_balance)))}."
            )
        }), 400

    new_amount = goal["current_amount"] + addition
    conn.execute(
        "UPDATE goals SET current_amount = ? WHERE id = ? AND user_id = ?",
        (new_amount, goal_id, g.user["id"]),
    )
    conn.execute(
        "INSERT INTO transactions "
        "(user_id, account_id, title, date, category, type, amount) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            g.user["id"],
            default_account["id"],
            f"Setoran tujuan: {goal['name']}",
            transaction_date.isoformat(),
            "Tabungan",
            "expense",
            addition,
        ),
    )
    conn.commit()
    conn.close()

    return jsonify({
        "message": "Setoran berhasil dicatat ke tujuan dan riwayat transaksi.",
        "current_amount": new_amount,
        "amount": addition,
        "date": transaction_date.isoformat(),
    }), 201


@app.route("/api/goals/<int:goal_id>/schedule", methods=["POST"])
@login_required
def update_goal_schedule(goal_id):
    data = request.get_json() or {}
    if not isinstance(data, dict):
        return jsonify({"error": "Data jadwal setoran tidak valid."}), 400
    monthly_contribution = data.get("monthly_contribution")
    deposit_day = data.get("deposit_day")

    clears_schedule = (
        type(monthly_contribution) is int
        and monthly_contribution == 0
        and deposit_day is None
    )
    if not clears_schedule and (
        isinstance(monthly_contribution, bool)
        or not isinstance(monthly_contribution, int)
        or monthly_contribution <= 0
        or monthly_contribution > 9_223_372_036_854_775_807
        or isinstance(deposit_day, bool)
        or not isinstance(deposit_day, int)
        or not 1 <= deposit_day <= 31
    ):
        return jsonify({"error": "Masukkan nominal setoran dan tanggal 1 sampai 31."}), 400

    conn = get_db_connection()
    cursor = conn.execute(
        "UPDATE goals SET monthly_contribution = ?, deposit_day = ? "
        "WHERE id = ? AND user_id = ?",
        (
            0 if clears_schedule else monthly_contribution,
            None if clears_schedule else deposit_day,
            goal_id,
            g.user["id"],
        ),
    )
    updated = cursor.rowcount
    conn.commit()
    conn.close()
    if updated == 0:
        return jsonify({"error": "Tujuan tidak ditemukan."}), 404
    return jsonify({"message": "Jadwal pengingat setoran berhasil disimpan."})


@app.route("/api/notifications", methods=["GET"])
@login_required
def get_due_notifications():
    today = date.today()
    reminder_month = today.strftime("%Y-%m")
    days_in_month = monthrange(today.year, today.month)[1]
    conn = get_db_connection()
    conn.execute("BEGIN IMMEDIATE")
    goals = conn.execute(
        "SELECT id, name, monthly_contribution, deposit_day FROM goals "
        "WHERE user_id = ? AND monthly_contribution > 0 AND deposit_day IS NOT NULL",
        (g.user["id"],),
    ).fetchall()

    notifications = []
    for goal in goals:
        due_day = min(goal["deposit_day"], days_in_month)
        if today.day < due_day:
            continue
        inserted = conn.execute(
            "INSERT OR IGNORE INTO goal_reminders (user_id, goal_id, reminder_month) "
            "VALUES (?, ?, ?)",
            (g.user["id"], goal["id"], reminder_month),
        )
        if inserted.rowcount:
            notifications.append({
                "goal_id": goal["id"],
                "goal_name": goal["name"],
                "amount": goal["monthly_contribution"],
                "deposit_day": goal["deposit_day"],
                "reminder_month": reminder_month,
            })
    conn.commit()
    conn.close()
    return jsonify({"notifications": notifications})


@app.route("/api/ai-chat", methods=["POST"])
@login_required
def ai_chat():
    """Endpoint AI Financial Assistant berbasis Python."""
    data = request.get_json()
    question = data.get("question", "").strip().lower()

    conn = get_db_connection()
    all_tx = conn.execute(
        "SELECT t.* FROM transactions t WHERE t.user_id = ?"
        + shared_savings_transaction_exclusion_sql("t"),
        (g.user["id"],),
    ).fetchall()
    goal = conn.execute(
        "SELECT * FROM goals WHERE user_id = ? ORDER BY id ASC LIMIT 1",
        (g.user["id"],),
    ).fetchone()
    conn.close()

    current_month = date.today().strftime("%Y-%m")
    month_tx = [r for r in all_tx if r["date"].startswith(current_month)]
    total_income = sum(r["amount"] for r in month_tx if r["type"] == "income")
    total_expense = sum(r["amount"] for r in month_tx if r["type"] == "expense")
    balance = total_income - total_expense

    if not month_tx:
        reply = "Belum ada transaksi tercatat bulan ini. Catat transaksi pertamamu agar ringkasan keuangan mulai terisi."
    elif any(k in question for k in ["laptop", "target", "tujuan"]):
        if goal:
            kurang = max(0, goal["target_amount"] - goal["current_amount"])
            estimasi_bulan = max(1, round(kurang / max(1, balance)))
            reply = (
                f"Untuk target <strong>{html_escape(goal['name'])}</strong>, dana terkumpul saat ini "
                f"<strong>{format_rupiah(goal['current_amount'])}</strong> dari {format_rupiah(goal['target_amount'])}. "
                f"Kurang <strong>{format_rupiah(kurang)}</strong> lagi (±{estimasi_bulan} bulan dengan sisa saldo bulananmu)."
            )
        else:
            reply = "Kamu belum memiliki tujuan finansial aktif. Klik '+ Tambah Tujuan' untuk mulai menabung!"
    elif any(k in question for k in ["hemat", "boros", "pengeluaran", "terbesar"]):
        expense_categories = {}
        for row in month_tx:
            if row["type"] == "expense":
                expense_categories[row["category"]] = (
                    expense_categories.get(row["category"], 0) + row["amount"]
                )
        if expense_categories:
            largest_category = max(expense_categories, key=expense_categories.get)
            reply = (
                f"Total pengeluaran bulan ini <strong>{format_rupiah(total_expense)}</strong>. "
                f"Kategori pengeluaran terbesar adalah <strong>{html_escape(largest_category)}</strong>."
            )
        else:
            reply = "Belum ada pengeluaran tercatat bulan ini."
    elif any(k in question for k in ["tabung", "rekomendasi", "saran"]):
        ideal = int(total_income * 0.2)
        reply = (
            f"Rekomendasi tabungan minimal 20% dari pemasukanmu adalah <strong>{format_rupiah(ideal)}</strong>. "
            f"Sisa saldo tercatat bulan ini <strong>{format_rupiah(balance)}</strong>."
        )
    else:
        reply = (
            f"Ringkasan saat ini: Pemasukan <strong>{format_rupiah(total_income)}</strong>, "
            f"Pengeluaran <strong>{format_rupiah(total_expense)}</strong>, "
            f"dan Sisa Saldo <strong>{format_rupiah(balance)}</strong>. Ada yang ingin dianalisis lebih detail?"
        )

    return jsonify({"reply": reply})


if __name__ == "__main__":
    init_db()
    app.run(
        debug=os.environ.get("FLASK_DEBUG") == "1",
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "5000")),
    )
