import os

from app import app, default_salary_allocations, get_db_connection, init_db
from werkzeug.security import generate_password_hash

admin_username = os.environ.get("ADMIN_USERNAME", "").strip()
admin_password = os.environ.get("ADMIN_PASSWORD", "")
if bool(admin_username) != bool(admin_password):
    raise RuntimeError("Set both ADMIN_USERNAME and ADMIN_PASSWORD, or neither.")
if admin_username and (
    len(admin_username) > 254 or not 8 <= len(admin_password) <= 128
):
    raise RuntimeError("Admin username/password length is outside the supported range.")

# Gunicorn's --preload runs this once before workers start.
init_db()

if admin_username:
    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing_user = conn.execute("SELECT id FROM users LIMIT 1").fetchone()
        if existing_user is None:
            cursor = conn.execute(
                "INSERT INTO users (email, password_hash, name) VALUES (?, ?, ?)",
                (
                    admin_username,
                    generate_password_hash(admin_password),
                    admin_username,
                ),
            )
            conn.executemany(
                "INSERT INTO salary_allocations "
                "(user_id, label, percentage, icon) VALUES (?, ?, ?, ?)",
                default_salary_allocations(cursor.lastrowid),
            )
            conn.commit()
        else:
            conn.rollback()
    finally:
        conn.close()
