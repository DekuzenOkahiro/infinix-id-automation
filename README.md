<div align="center">

# 🤖 Infinix ID Automation

**Otomatisasi pendaftaran akun Infinix ID menggunakan Python + Playwright**

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Playwright](https://img.shields.io/badge/Playwright-1.45%2B-2EAD33?logo=playwright&logoColor=white)](https://playwright.dev/)
[![OpenCV](https://img.shields.io/badge/OpenCV-4.9%2B-5C3EE8?logo=opencv&logoColor=white)](https://opencv.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://github.com/USERNAME/infinix-id-automation/actions/workflows/ci.yml/badge.svg)](https://github.com/USERNAME/infinix-id-automation/actions)

</div>

---

## 📖 Daftar Isi

- [Tentang](#-tentang)
- [Fitur](#-fitur)
- [Alur Kerja](#-alur-kerja)
- [Prasyarat](#-prasyarat)
- [Instalasi](#-instalasi)
- [Konfigurasi](#️-konfigurasi)
- [Penggunaan](#-penggunaan)
- [Struktur Proyek](#-struktur-proyek)
- [Output](#-output)
- [Cara Kerja CAPTCHA Solver](#-cara-kerja-captcha-solver)
- [Troubleshooting](#-troubleshooting)
- [Kontribusi](#-kontribusi)
- [Lisensi](#-lisensi)
- [Disclaimer](#️-disclaimer)

---

## 🧭 Tentang

**Infinix ID Automation** adalah skrip otomatisasi berbasis **Python** dan **Playwright** yang menjalankan seluruh alur pendaftaran akun [Infinix ID](https://infinix-cloud.palm.tech/login) secara end-to-end, mulai dari:

1. Pengambilan email sementara dari `temp-mail.io`
2. Pengisian formulir registrasi + permintaan kode verifikasi
3. Penyelesaian **slider puzzle CAPTCHA** secara otomatis (OpenCV)
4. Ekstraksi **OTP 4 digit** dari inbox email sementara
5. Persetujuan **User Agreement & Privacy Policy**
6. Pengaturan password default akun
7. Penyimpanan kredensial ke file CSV & TXT

Proyek ini dirancang modular agar mudah dipelihara, diuji, dan diperluas.

> ⚠️ **PERHATIAN**: Proyek ini dibuat untuk tujuan **edukasi dan pengujian internal**. Penggunaan untuk aktivitas yang melanggar Terms of Service layanan terkait adalah tanggung jawab pengguna.

---

## ✨ Fitur

| Fitur | Deskripsi |
|-------|-----------|
| 📧 **Temp Mail Otomatis** | Mengambil email sementara dari `temp-mail.io` dan memantau inbox |
| 🔐 **Registrasi End-to-End** | Mengisi form, klik `Get Code`, submit OTP |
| 🧩 **Slider CAPTCHA Solver** | Deteksi offset puzzle via OpenCV + drag human-like |
| 👤 **Manual Fallback** | Jika deteksi otomatis gagal, beri waktu 15 detik untuk solve manual |
| 🔢 **OTP Extractor** | Ekstraksi 4 digit OTP dari email Infinix cloud via regex |
| ✅ **Agreement Handler** | Otomatis klik `CONFIRM` pada pop-up User Agreement |
| 🔑 **Auto Set Password** | Mengatur password default `Ndflasher@_` di Account Security |
| 📊 **Multi-Akun** | Registrasi beberapa akun sekaligus via flag `--count` |
| 📝 **Structured Logging** | Log progres dengan timestamp & level di terminal |
| 💾 **Dual Output** | Simpan hasil ke `accounts.csv` + `accounts.txt` |
| ⚙️ **Environment Config** | Semua parameter via `.env` — tanpa edit kode |
| 🔄 **CI Lint** | GitHub Actions + Ruff untuk kualitas kode |

---

## 🔄 Alur Kerja

```text
┌──────────────────────────────────────────────────────────────────┐
│                     INFINIX ID AUTOMATION FLOW                   │
└──────────────────────────────────────────────────────────────────┘

  [1] Temp Mail                    [2] Infinix ID Registration
  ┌──────────────┐                 ┌────────────────────────────┐
  │ temp-mail.io │ ─── email ───▶  │ infinix-cloud.palm.tech    │
  │  (session)   │                 │  → Register                │
  └──────┬───────┘                 │  → Fill Email              │
         │                         │  → Click "Get Code"        │
         │                         └─────────────┬──────────────┘
         │                                       │
         │                                       ▼
         │                         ┌────────────────────────────┐
         │                         │ [3] Slider CAPTCHA Solver  │
         │                         │  OpenCV matchTemplate      │
         │                         │  → human-like drag         │
         │                         └─────────────┬──────────────┘
         │                                       │
         │                                       ▼
         │     ◀───── email OTP ───  ┌────────────────────────┐
         │                           │  Infinix Cloud Inbox   │
         │                           │  "Registration Code"   │
         │                           └────────────┬───────────┘
         │                                        │
         ▼                                        ▼
  ┌──────────────┐                 ┌────────────────────────────┐
  │ Extract OTP  │ ──── 4 digit ─▶ │ [4] Fill OTP + Register    │
  │  (regex)     │                 │  → Click CONFIRM agreement │
  └──────────────┘                 └─────────────┬──────────────┘
                                                  │
                                                  ▼
                                   ┌────────────────────────────┐
                                   │ [5] Dashboard /home        │
                                   │  → Account security        │
                                   │  → Set password            │
                                   │  → Fill Ndflasher@_ ×2     │
                                   │  → Click Finish            │
                                   └─────────────┬──────────────┘
                                                  │
                                                  ▼
                                   ┌────────────────────────────┐
                                   │ [6] Save Credentials       │
                                   │  accounts.csv + .txt       │
                                   └────────────────────────────┘
```

---

## 📋 Prasyarat

- **Python** `3.10` atau lebih baru
- **pip** (terbaru)
- **Git**
- Koneksi internet stabil
- OS: Windows 10/11, macOS 12+, atau Linux (Ubuntu 20.04+)
- (Opsional) **GitHub CLI** (`gh`) untuk membuat repo langsung

---

## 🚀 Instalasi

### 1. Clone Repository

```bash
git clone https://github.com/USERNAME/infinix-id-automation.git
cd infinix-id-automation
```

### 2. Buat Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Install Browser Chromium untuk Playwright

```bash
playwright install chromium
```

> 💡 Di Linux, mungkin perlu menjalankan `playwright install-deps chromium` jika terjadi error dependency sistem.

### 5. Siapkan File Konfigurasi `.env`

```bash
cp .env.example .env
```

Edit `.env` sesuai kebutuhan (lihat [Konfigurasi](#️-konfigurasi)).

---

## ⚙️ Konfigurasi

Semua parameter dapat diubah melalui file `.env` tanpa perlu mengedit kode sumber.

### Isi `.env.example`

```env
INFINIX_LOGIN_URL=https://infinix-cloud.palm.tech/login
INFINIX_HOME_URL=https://infinix-cloud.palm.tech/home
TEMP_MAIL_URL=https://temp-mail.io
DEFAULT_PASSWORD=Ndflasher@_
OUTPUT_FILE=accounts.csv
HEADLESS=false
```

### Penjelasan Variabel

| Variabel | Default | Deskripsi |
|----------|---------|-----------|
| `INFINIX_LOGIN_URL` | `https://infinix-cloud.palm.tech/login` | URL halaman login/registrasi Infinix ID |
| `INFINIX_HOME_URL` | `https://infinix-cloud.palm.tech/home` | URL dashboard setelah login |
| `TEMP_MAIL_URL` | `https://temp-mail.io` | Penyedia email sementara |
| `DEFAULT_PASSWORD` | `Ndflasher@_` | Password yang akan diset ke akun |
| `OUTPUT_FILE` | `accounts.csv` | Nama file output (CSV & TXT) |
| `HEADLESS` | `false` | `true` = headless mode, `false` = tampilkan browser |

> ⚠️ **Disarankan `HEADLESS=false`** agar fallback manual CAPTCHA dapat diselesaikan jika deteksi otomatis gagal.

---

## 🎮 Penggunaan

### Registrasi 1 Akun (Default)

```bash
python main.py
```

### Registrasi Beberapa Akun

```bash
# 3 akun
python main.py --count 3

# 10 akun
python main.py --count 10
```

### Melihat Bantuan CLI

```bash
python main.py --help
```

### Contoh Output Terminal

```text
[14:32:10] [INFO] [infinix-bot] === Memulai registrasi akun #1 ===
[14:32:11] [INFO] [temp-mail] Membuka https://temp-mail.io ...
[14:32:15] [INFO] [temp-mail] Email sementara: x2d2f7m8g7@gmeenramy.com
[14:32:16] [INFO] [infinix-bot] Membuka halaman login Infinix ID...
[14:32:18] [INFO] [infinix-bot] Menu Register dibuka.
[14:32:19] [INFO] [infinix-bot] Email x2d2f7m8g7@gmeenramy.com dimasukkan ke form registrasi.
[14:32:20] [INFO] [infinix-bot] Tombol Get Code diklik.
[14:32:22] [INFO] [captcha] Menyelesaikan slider CAPTCHA (percobaan 1/3)...
[14:32:24] [INFO] [captcha] CAPTCHA berhasil diselesaikan.
[14:32:26] [INFO] [temp-mail] Menunggu email verifikasi Infinix cloud...
[14:32:35] [INFO] [temp-mail] OTP ditemukan: 6194
[14:32:36] [INFO] [infinix-bot] Mengisi OTP: 6194
[14:32:37] [INFO] [infinix-bot] Form registrasi dengan OTP dikirim.
[14:32:39] [INFO] [infinix-bot] User Agreement & Privacy Policy dikonfirmasi.
[14:32:42] [INFO] [infinix-bot] Berhasil masuk ke dashboard Infinix Cloud.
[14:32:44] [INFO] [infinix-bot] Membuka menu Account security...
[14:32:47] [INFO] [infinix-bot] Tombol Set password diklik.
[14:32:49] [INFO] [infinix-bot] Password default diisi pada kedua kolom.
[14:32:52] [INFO] [infinix-bot] Password berhasil diset dengan tombol Finish.
[14:32:52] [INFO] [infinix-bot] Akun x2d2f7m8g7@gmeenramy.com berhasil diregistrasi dan password diset.
[14:32:52] [INFO] [infinix-bot] Akun disimpan ke accounts.csv dan accounts.txt
```

---

## 📁 Struktur Proyek

```text
infinix-id-automation/
├── .github/
│   └── workflows/
│       └── ci.yml              # GitHub Actions: lint dengan Ruff
├── src/
│   ├── __init__.py
│   ├── config.py               # Load .env & konstanta
│   ├── utils.py                # Logger & penyimpanan akun
│   ├── temp_mail.py            # Handler temp-mail.io + OTP extractor
│   ├── captcha.py              # Slider CAPTCHA solver (OpenCV)
│   └── bot.py                  # Orkestrasi utama alur registrasi
├── main.py                     # Entry point CLI
├── requirements.txt            # Dependensi Python
├── .env.example                # Template konfigurasi
├── .gitignore                  # File yang diabaikan Git
├── README.md                   # Dokumentasi ini
└── LICENSE                     # Lisensi MIT
```

### Peran Setiap Modul

| File | Tanggung Jawab |
|------|----------------|
| `main.py` | Parse argumen CLI (`--count`), setup logger, jalankan `InfinixBot` |
| `src/config.py` | Memuat `.env`, mendefinisikan URL, timeout, dan konstanta |
| `src/utils.py` | Setup logger terstruktur dan fungsi `save_account()` (CSV + TXT) |
| `src/temp_mail.py` | `TempMailHelper`: ambil email & polling OTP dengan regex |
| `src/captcha.py` | `SliderCaptchaSolver`: deteksi offset puzzle + drag slider |
| `src/bot.py` | `InfinixBot`: mengoordinasi seluruh alur registrasi |

---

## 📊 Output

Setiap akun yang berhasil diregistrasi akan disimpan ke **dua file**:

### 1. `accounts.csv`

```csv
timestamp,email,password,status
2026-01-15T14:32:52,x2d2f7m8g7@gmeenramy.com,Ndflasher@_,SUCCESS
2026-01-15T14:35:10,ab12cd34ef@emailfake.com,Ndflasher@_,SUCCESS
```

### 2. `accounts.txt`

```text
x2d2f7m8g7@gmeenramy.com|Ndflasher@_|SUCCESS
ab12cd34ef@emailfake.com|Ndflasher@_|SUCCESS
```

### Status yang Mungkin Muncul

| Status | Keterangan |
|--------|------------|
| `SUCCESS` | Registrasi + set password berhasil |
| `FAILED_CAPTCHA` | Slider CAPTCHA gagal diselesaikan |
| `FAILED_OTP` | Email OTP tidak masuk dalam batas waktu |
| `FAILED_AGREEMENT` | Pop-up agreement gagal dikonfirmasi |

> 🔒 **Keamanan**: `accounts.csv` dan `accounts.txt` sudah masuk `.gitignore` agar tidak ter-push ke GitHub. Jangan pernah commit file berisi kredensial!

---

## 🧩 Cara Kerja CAPTCHA Solver

Modul `src/captcha.py` menangani slider puzzle CAPTCHA dengan pendekatan berikut:

```text
┌─────────────────────────────────────────────────────────────┐
│                  SLIDER CAPTCHA PIPELINE                    │
└─────────────────────────────────────────────────────────────┘

  [1] Screenshot gambar CAPTCHA
        │
        ▼
  [2] Decode ke numpy array (grayscale)
        │
        ▼
  [3] Deteksi offset puzzle piece
        │  ┌───────────────────────────────┐
        │  │ • Canny edge detection        │
        │  │ • findContours()              │
        │  │ • Filter area kontras         │
        │  │ • Ambil kandidat offset_x     │
        │  └───────────────────────────────┘
        ▼
  [4] Hitung jarak drag proporsional
        │  drag_dist = (offset_x / img_w) × (track_w - handle_w)
        ▼
  [5] Simulasi drag human-like
        │  ┌───────────────────────────────┐
        │  │ • mouse.move() + mouse.down() │
        │  │ • 25 steps bertahap           │
        │  │ • Jitter vertikal ±0.5px      │
        │  │ • Delay 15ms antar step       │
        │  └───────────────────────────────┘
        ▼
  [6] Verifikasi modal CAPTCHA hilang
        │
        ├── ✔ Berhasil → lanjut OTP
        │
        └── ✘ Gagal → retry (maks 3x)
                         │
                         ▼
               ┌────────────────────┐
               │ Fallback Manual    │
               │ (15 detik)         │
               └────────────────────┘
```

### Tips Meningkatkan Akurasi CAPTCHA

1. **Aktifkan `HEADLESS=false`** agar browser terlihat dan bisa diintervensi manual.
2. Jika slider sering meleset, sesuaikan `steps` dan `jitter` di `_drag_slider()`.
3. Untuk CAPTCHA tipe baru, integrasikan library seperti:
   - [`ddddocr`](https://github.com/sml2h3/ddddocr) — OCR ringan untuk puzzle
   - [`opencv-template-matching`](https://docs.opencv.org/4.x/d4/dc6/tutorial_py_template_matching.html) — jika puzzle piece tersedia sebagai elemen terpisah
   - Layanan solver pihak ketiga (gunakan dengan bijak)

---

## 🛠️ Troubleshooting

### ❌ `playwright: command not found`

**Solusi:** Pastikan virtual environment aktif, lalu install ulang:

```bash
pip install --force-reinstall playwright
playwright install chromium
```

### ❌ `TimeoutError: waiting for selector ...`

**Penyebab:** Selector berubah karena update UI Infinix atau temp-mail.

**Solusi:**
1. Jalankan dengan `HEADLESS=false`.
2. Buka DevTools (F12) → inspect elemen target.
3. Perbarui selector di `src/bot.py` atau `src/temp_mail.py`.

### ❌ `Email OTP tidak masuk`

**Penyebab:** Email sementara tidak menerima pesan atau inbox belum refresh.

**Solusi:**
- Cek manual tab temp-mail — mungkin email masuk terlambat.
- Naikkan `EMAIL_POLL_TIMEOUT` di `src/config.py`.
- Coba gunakan penyedia email sementara lain (mis. `mail.tm`, `10minutemail`).

### ❌ `Captcha gagal diselesaikan setelah 3 percobaan`

**Solusi:**
- Set `HEADLESS=false` di `.env` agar fallback manual aktif.
- Periksa screenshot area CAPTCHA yang diambil — mungkin selector gambar salah.
- Perbaiki `_estimate_offset_from_edges()` atau integrasikan OCR.

### ❌ `Kolom input password pada modal kurang dari 2`

**Penyebab:** Modal `Set password` belum sepenuhnya render.

**Solusi:**
- Tambah `await page.wait_for_timeout(2000)` sebelum mengisi password.
- Periksa apakah tombol `Set password` benar-benar membuka modal.

### ❌ `Browser crashed atau hang`

**Solusi:**
- Kurangi jumlah `--count` per run.
- Tambahkan delay antar akun: `await asyncio.sleep(10)` di `_register_single`.
- Bersihkan cache Playwright: `playwright install --force chromium`.

---

## 🤝 Kontribusi

Kontribusi sangat diterima! Ikuti langkah berikut:

### 1. Fork & Clone

```bash
git clone https://github.com/USERNAME/infinix-id-automation.git
cd infinix-id-automation
git checkout -b feat/nama-fitur-anda
```

### 2. Setup Development

```bash
python -m venv .venv
source .venv/bin/activate    # atau .venv\Scripts\activate
pip install -r requirements.txt
pip install ruff
playwright install chromium
```

### 3. Buat Perubahan & Lint

```bash
ruff check .
ruff format .
```

### 4. Commit & Push

```bash
git add .
git commit -m "feat: tambah fitur X"
git push origin feat/nama-fitur-anda
```

### 5. Buat Pull Request

Buka PR ke branch `main` dengan deskripsi perubahan yang jelas.

### Gaya Commit (Conventional Commits)

| Prefix | Kegunaan |
|--------|----------|
| `feat:` | Fitur baru |
| `fix:` | Perbaikan bug |
| `docs:` | Perubahan dokumentasi |
| `refactor:` | Refactor tanpa mengubah perilaku |
| `chore:` | Maintenance (deps, CI, dsb) |
| `test:` | Penambahan/perbaikan test |

---

## 📜 Lisensi

Proyek ini dilisensikan di bawah **MIT License** — lihat file [LICENSE](LICENSE) untuk detail lengkap.

```text
MIT License

Copyright (c) 2026 <Nama Anda>

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## ⚠️ Disclaimer

Proyek ini dibuat **hanya untuk tujuan edukasi dan pengujian internal**. Pengguna bertanggung jawab penuh atas:

- Kepatuhan terhadap **Terms of Service** layanan Infinix dan temp-mail.io
- Legalitas penggunaan di yurisdiksi masing-masing
- Segala konsekuensi dari penyalahgunaan skrip

**Pembuat tidak bertanggung jawab atas:**

- Pemblokiran akun atau IP
- Kerugian finansial atau hukum
- Penggunaan yang melanggar hukum

Gunakan dengan **bijak dan etis**. 🛡️

---

<div align="center">

**Dibuat dengan ❤️ menggunakan Python + Playwright**

⭐ Jika proyek ini bermanfaat, berikan bintang di GitHub!

[🐛 Laporkan Bug](https://github.com/USERNAME/infinix-id-automation/issues) ·
[💡 Ajukan Fitur](https://github.com/USERNAME/infinix-id-automation/issues) ·
[📖 Dokumentasi](https://github.com/USERNAME/infinix-id-automation/wiki)

</div>
