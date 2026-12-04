# MyFinance (Python Flask + SQLite)

Aplikasi manajemen keuangan pribadi berbasis Python (Flask) dan SQLite, dengan web yang dapat dipasang sebagai PWA lokal di Windows.

## Struktur Folder
```text
myfinance-python/
├── app.py                  # Server utama Python (Flask), database SQLite, API, & AI Assistant
├── requirements.txt        # Daftar library Python
├── README.md               # Panduan instalasi & menjalankan aplikasi
├── templates/
│   ├── index.html          # Tampilan dashboard (Jinja2 + Tailwind CSS + Chart.js)
│   └── ai.html             # Halaman AI Financial Assistant
└── static/
    ├── css/
    │   └── style.css       # Custom styling
    └── js/
        ├── dashboard.js    # Interaksi dashboard dan komunikasi API
        └── ai.js           # Interaksi halaman AI Financial Assistant
```

## Menjalankan dan memasang aplikasi di Windows
1. Pastikan dependency sudah terpasang mengikuti langkah di bagian berikutnya.
2. Jalankan **Start MyFinance.bat**. Server lokal dan browser akan terbuka.
3. Login, lalu pilih **Pasang aplikasi** di sidebar (atau gunakan menu install pada Edge/Chrome).
4. Biarkan jendela server berjalan saat memakai PWA. Menutupnya akan menghentikan aplikasi.

PWA ini mengakses Flask di `127.0.0.1:5000`; database tetap berada di `myfinance.db` pada komputer ini. Data tidak disinkronkan ke ponsel atau perangkat lain. Service worker hanya menyimpan aset statis; halaman login, transaksi, dan API keuangan tidak di-cache.

## Cara Menjalankan dari terminal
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

Database baru dimulai tanpa transaksi atau tujuan contoh. Kartu **Total Pemasukan** menjumlahkan seluruh pemasukan dari semua akun sejak awal pencatatan. Ringkasan pengeluaran, prediksi, dan rencana pembagian pemasukan menggunakan transaksi bulan berjalan. Tanggal transaksi otomatis diisi dengan tanggal hari ini.

## Akun
Saat pertama membuka aplikasi, pilih **Daftar dulu** untuk membuat akun dengan email dan kata sandi minimal 8 karakter. Setelah terdaftar, tambahkan rekening atau dompet digital di halaman **Akun & Saldo**, lalu dashboard menampilkan saldo masing-masing. Daftar bank dan dompet digital menyediakan pilihan umum di Indonesia; penyedia yang belum tersedia dapat ditulis sendiri. Setiap akun pengguna tetap memiliki transaksi dan tujuan finansial yang terpisah.

Pada database lama, transaksi dan tujuan yang belum memiliki pemilik akan dipindahkan ke akun pengguna pertama. Saat rekening pertama dibuat, transaksi lama pengguna yang belum terhubung akan ditautkan ke rekening pilihannya dengan saldo awal Rp 0 agar tidak dihitung dua kali. Saldo awal nonnol untuk rekening baru dicatat sebagai pemasukan pada tanggal rekening dibuat, sehingga saldo rekening, total pemasukan, dan histori transaksi langsung diperbarui tanpa menghitung nominal dua kali.

Rekening dapat dihapus dari halaman **Akun & Saldo** setelah saldonya Rp 0. Penghapusan menyembunyikan rekening dari pilihan akun baru, tetapi mempertahankan data rekening sebagai arsip agar transaksi dan transfer lama tetap menampilkan nama rekening. Jika rekening utama dihapus, akun aktif lain otomatis menjadi akun utama.

Pemasukan dan pengeluaran dicatat ke rekening/dompet yang dipilih. Jika pengeluaran membuat saldo minus, transaksi tetap dicatat dan aplikasi menampilkan peringatan. Transfer antar-akun bisa dicatat dari dashboard atau halaman **Akun & Saldo**; pilih akun sumber dan tujuan, misalnya bank ke bank atau bank ke dompet digital. Transfer dibatasi saldo yang tersedia, mengurangi saldo sumber dan menambah saldo tujuan, tetapi tidak menambah total pemasukan/pengeluaran. Transfer tampil di histori transaksi dan unduhan sebagai catatan netral dengan akun sumber dan tujuan; transfer tetap tidak mengubah total pemasukan/pengeluaran. Transaksi otomatis seperti setoran tujuan dan setoran Tabungan Bersama menggunakan akun utama yang ditandai di halaman **Akun & Saldo**.

Prediksi pengeluaran baru ditampilkan setelah hari ke-14 bulan berjalan agar data awal bulan yang masih sedikit tidak menghasilkan proyeksi berlebihan.

Persentase rencana pembagian pemasukan bersih dapat diubah pada halaman **Profil** yang dibuka dengan mengeklik area profil di bagian bawah sidebar. Nilai awalnya: Infaq/Sedekah 2,5%, Kebutuhan 50%, Tabungan 20%, Dana darurat 10%, dan Lainnya 17,5%. Jumlah persentase harus tepat 100%. Nilainya hanya estimasi; aplikasi tidak otomatis mencatatnya sebagai transaksi.

Saat membuat tujuan, nilai **Terkumpul** di atas Rp 0 dicatat sebagai pengeluaran kategori Tabungan pada tanggal yang dipilih, dan tidak boleh melebihi saldo tersedia pada bulan tersebut. Tujuan dengan saldo awal Rp 0 tetap bisa dibuat tanpa pemasukan. Setoran berikutnya juga mengurangi saldo tersedia dan dicatat sebagai pengeluaran. Atur nominal setoran bulanan dan tanggal pengingat (tanggal 1–31) melalui tombol **Setor** pada kartu tujuan. Pengingat muncul sekali setiap bulan saat aplikasi sedang dibuka; jika aplikasi baru dibuka setelah tanggal setor, pengingat bulan itu tetap ditampilkan. Notifikasi desktop memerlukan izin browser dan tidak dikirim saat aplikasi/browser tertutup.

Riwayat transaksi dapat diunduh sebagai CSV atau PDF melalui tombol **Unduh**. Pilih rentang tanggal di dalam 30 hari terakhir (termasuk hari ini); tanggal di luar rentang atau akhir yang melewati hari ini ditolak. Tanggal transaksi pemasukan dan pengeluaran juga tidak dapat diatur melewati hari ini; pembatasan ini divalidasi di formulir dan API.

Dashboard menampilkan lima transaksi terbaru. Buka **Histori Transaksi** untuk melihat transaksi pada rentang tanggal pilihan; secara default, halaman menampilkan tujuh hari terakhir. Tanggal akhir tidak dapat melewati hari ini.

AI Financial Assistant tersedia di halaman tersendiri melalui menu **AI Financial Assistant**.

Halaman **Profil** menyediakan pengubahan nama dan kata sandi, pembagian gaji yang dapat disesuaikan (nama kategori, persentase, dan pilihan dari 18 ikon), penghapusan data keuangan, serta penghapusan akun permanen. Jumlah persentase pembagian gaji harus tepat 100%. Hapus semua data keuangan menghapus transaksi, tujuan, transfer, dan semua rekening bank/dompet digital, tetapi akun login tetap bisa digunakan. Penghapusan akun memerlukan kata sandi dan konfirmasi **HAPUS AKUN**, serta ditolak selama akun masih menjadi anggota atau pembuat Tabungan Bersama. Setelah akun tidak lagi terkait dengan grup, catatan setoran dan penarikan di grup tetap dihitung, tetapi nama akun disamarkan.

## Tabungan Bersama
Buka **Tabungan Bersama** untuk membuat pelacak target dan mengundang anggota melalui tautan yang bisa dipakai satu akun dan berlaku selama 7 hari. Pembuat tabungan dapat mengubah nama/target, membuat atau membatalkan tautan, serta mengeluarkan anggota yang belum pernah menyetor. Semua anggota dapat mencatat setoran dan mengajukan penarikan; pembuat menyetujui atau menolak permintaan, sedangkan penarikan pembuat langsung disetujui. Pemohon dapat membatalkan permintaan yang masih menunggu.

Tabungan Bersama bukan rekening gabungan dan tidak memindahkan uang antar akun. Setiap setoran mengurangi saldo bulanan pribadi anggota, dibatasi oleh saldo yang tersedia dan sisa target, lalu dicatat sebagai pengeluaran kategori Tabungan di histori transaksi anggota tersebut. Penarikan mengurangi saldo pelacak bersama dan dicatat sebagai pemasukan kategori Pemasukan di akun pemohon setelah disetujui; penarikan pembuat langsung dicatat. Anggota yang sudah menyetor tidak dapat dikeluarkan.

Pembuat grup dapat menghapus tabungan bersama dari halaman detail grup dengan mengetik **HAPUS GRUP**. Saldo tersisa dibagi proporsional menurut setoran dan dicatat sebagai pemasukan pada akun para penyetor. Transaksi setoran/penarikan lama tetap ada di histori pribadi; grup dan riwayat bersama dihapus.

## Deploy ke hosting Linux

Project ini dapat dijalankan dengan Gunicorn. File `Procfile` menggunakan perintah:

```bash
gunicorn --preload --bind 0.0.0.0:$PORT wsgi:app
```

`wsgi.py` menginisialisasi skema SQLite sebelum aplikasi dilayani. Hosting perlu memasang paket dari `requirements.txt`; jangan mengunggah folder `.venv`, `venv`, atau `__pycache__`.

Atur environment variable berikut di dashboard hosting:

- `SECRET_KEY`: nilai acak yang panjang dan tetap, bukan nilai sementara yang dibuat aplikasi saat startup.
- `SESSION_COOKIE_SECURE=1` jika aplikasi diakses melalui HTTPS.
- `DATABASE_PATH`: path absolut ke file SQLite pada disk/volume persisten yang dapat ditulis aplikasi, misalnya `/var/data/myfinance.db`.
- `ADMIN_USERNAME` dan `ADMIN_PASSWORD`: opsional; jika keduanya disetel saat database masih kosong, `wsgi.py` membuat akun admin satu kali. Simpan nilainya sebagai secret di hosting dan pilih kata sandi yang kuat.

Aplikasi memakai SQLite lokal melalui `DATABASE_PATH`. Jika hosting menggunakan filesystem ephemeral, database dapat hilang saat restart atau deploy ulang. Gunakan persistent disk/volume dan siapkan backup. Jika layanan hosting hanya menyediakan database eksternal seperti PostgreSQL, aplikasi belum mendukungnya secara langsung; lapisan penyimpanan perlu diubah sebelum memakai database tersebut. File gambar dan aset lain saat ini disimpan sebagai aset statis di project, bukan upload pengguna.

Database lokal `myfinance.db` tidak ikut dikirim ke Git, sehingga akun yang hanya ada di database komputer ini tidak otomatis ikut ter-deploy. Provisioning admin lewat environment variable di atas membuat akun baru pada database hosting yang kosong. Untuk memakai username yang diminta, set `ADMIN_USERNAME=admin` dan masukkan kata sandi kuat sebagai `ADMIN_PASSWORD`; jangan gunakan kata sandi sederhana seperti `admin123` pada aplikasi publik.

Untuk menjalankan lokal di Linux tanpa Procfile:

```bash
gunicorn --preload --bind 0.0.0.0:8000 wsgi:app
```
