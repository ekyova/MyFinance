# MyFinance (Python Flask + SQLite)

Aplikasi web manajemen keuangan pribadi berbasis Python (Flask) dan SQLite.

## Struktur Folder
```text
myfinance-python/
├── app.py                  # Server utama Python (Flask), database SQLite, API, & AI Assistant
├── requirements.txt        # Daftar library Python
├── README.md               # Panduan instalasi & menjalankan aplikasi
├── templates/
│   └── index.html          # Tampilan dashboard (Jinja2 + Tailwind CSS + Chart.js)
└── static/
    ├── css/
    │   └── style.css       # Custom styling
    └── js/
        └── dashboard.js    # Interaksi frontend, Chart.js, & komunikasi API ke Python
```

## Cara Menjalankan
1. Buka folder `myfinance-python` di terminal / VS Code.
2. Buat dan aktifkan virtual environment:
   - Windows:
     ```bash
     python -m venv venv
     venv\Scripts\activate
     ```
   - Mac/Linux:
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```
3. Install dependency:
   ```bash
   pip install -r requirements.txt
   ```
4. Jalankan aplikasi:
   ```bash
   python app.py
   ```
5. Buka browser ke `http://127.0.0.1:5000`.

Database baru dimulai tanpa transaksi atau tujuan contoh. Ringkasan hanya memakai transaksi yang dicatat pada bulan berjalan, dan tanggal transaksi otomatis diisi dengan tanggal hari ini.
