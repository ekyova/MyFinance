import sqlite3
from calendar import monthrange
from datetime import date
from flask import Flask, render_template, request, jsonify

app = Flask(__name__)
DB_NAME = "myfinance.db"
MONTH_NAMES = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]


def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Membuat tabel SQLite tanpa mengisi data contoh."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            date TEXT NOT NULL,
            category TEXT NOT NULL,
            type TEXT NOT NULL CHECK(type IN ('income', 'expense')),
            amount INTEGER NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            icon TEXT DEFAULT '🎯',
            current_amount INTEGER NOT NULL,
            target_amount INTEGER NOT NULL
        )
    """)

    conn.commit()
    conn.close()


def format_rupiah(nominal: int) -> str:
    return f"Rp {nominal:,.0f}".replace(",", ".")


@app.route("/")
def index():
    today = date.today()
    return render_template(
        "index.html",
        today=today.isoformat(),
        month_label=f"{MONTH_NAMES[today.month - 1]} {today.year}",
    )


@app.route("/api/dashboard", methods=["GET"])
def get_dashboard_data():
    keyword = request.args.get("q", "").strip().lower()
    conn = get_db_connection()

    all_tx = conn.execute("SELECT * FROM transactions ORDER BY id DESC").fetchall()
    goals = conn.execute("SELECT * FROM goals ORDER BY id ASC").fetchall()
    conn.close()

    today = date.today()
    current_month = today.strftime("%Y-%m")
    month_tx = [row for row in all_tx if row["date"].startswith(current_month)]
    total_income = sum(row["amount"] for row in month_tx if row["type"] == "income")
    total_expense = sum(row["amount"] for row in month_tx if row["type"] == "expense")
    balance = total_income - total_expense

    categories = ["Makan & Minum", "Transportasi", "Belanja", "Tagihan", "Lainnya"]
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

    return jsonify({
        "summary": {
            "total_income": total_income,
            "total_expense": total_expense,
            "balance": balance,
            "predicted_expense": (
                round(total_expense * monthrange(today.year, today.month)[1] / today.day)
                if total_expense
                else None
            ),
        },
        "monthly_history": {
            "labels": [MONTH_NAMES[today.month - 1]],
            "income": [total_income],
            "expense": [total_expense],
        },
        "category_totals": category_totals,
        "transactions": filtered_tx[:6],
        "goals": [dict(g) for g in goals],
    })


@app.route("/api/transactions", methods=["POST"])
def add_transaction():
    data = request.get_json()
    title = data.get("title", "").strip()
    tx_type = data.get("type", "expense")
    category = data.get("category", "Lainnya")
    amount = int(data.get("amount", 0))
    transaction_date = data.get("date") or date.today().isoformat()

    if not title or amount <= 0:
        return jsonify({"error": "Data transaksi tidak valid"}), 400

    conn = get_db_connection()
    conn.execute(
        "INSERT INTO transactions (title, date, category, type, amount) VALUES (?, ?, ?, ?, ?)",
        (title, transaction_date, category, tx_type, amount),
    )
    conn.commit()
    conn.close()

    return jsonify({"message": "Transaksi berhasil ditambahkan"}), 201


@app.route("/api/goals", methods=["POST"])
def add_goal():
    data = request.get_json()
    name = data.get("name", "").strip()
    current_amount = int(data.get("current_amount", 0))
    target_amount = int(data.get("target_amount", 0))

    if not name or target_amount <= 0:
        return jsonify({"error": "Data tujuan tidak valid"}), 400

    conn = get_db_connection()
    conn.execute(
        "INSERT INTO goals (name, icon, current_amount, target_amount) VALUES (?, ?, ?, ?)",
        (name, "🎯", current_amount, target_amount),
    )
    conn.commit()
    conn.close()

    return jsonify({"message": "Tujuan finansial berhasil dibuat"}), 201


@app.route("/api/goals/<int:goal_id>/save", methods=["POST"])
def add_goal_saving(goal_id):
    data = request.get_json() or {}
    addition = int(data.get("amount", 250000))

    conn = get_db_connection()
    goal = conn.execute("SELECT * FROM goals WHERE id = ?", (goal_id,)).fetchone()
    if not goal:
        conn.close()
        return jsonify({"error": "Tujuan tidak ditemukan"}), 404

    new_amount = min(goal["target_amount"], goal["current_amount"] + addition)
    conn.execute("UPDATE goals SET current_amount = ? WHERE id = ?", (new_amount, goal_id))
    conn.commit()
    conn.close()

    return jsonify({"message": "Tabungan berhasil ditambahkan", "current_amount": new_amount})


@app.route("/api/ai-chat", methods=["POST"])
def ai_chat():
    """Endpoint AI Financial Assistant berbasis Python."""
    data = request.get_json()
    question = data.get("question", "").strip().lower()

    conn = get_db_connection()
    all_tx = conn.execute("SELECT * FROM transactions").fetchall()
    goal = conn.execute("SELECT * FROM goals ORDER BY id ASC LIMIT 1").fetchone()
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
                f"Untuk target <strong>{goal['name']}</strong>, dana terkumpul saat ini "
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
                f"Kategori pengeluaran terbesar adalah <strong>{largest_category}</strong>."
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
    app.run(debug=True, port=5000)
