# Infinix ID Automation

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-Chromium-2EAD33?logo=playwright&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-ddddocr-5C3EE8?logo=opencv&logoColor=white)
![Gemini](https://img.shields.io/badge/AI_Fallback-Google_Gemini-4285F4?logo=googlegemini&logoColor=white)
![Ruff](https://img.shields.io/badge/Lint-Ruff-D7FF64?logo=ruff&logoColor=black)

Script otomatisasi berbasis Python & Playwright untuk registrasi akun **Infinix ID Cloud** secara batch, lengkap dengan polling OTP via API temporary email, solver **slider puzzle CAPTCHA hybrid** (OpenCV + ddddocr + fallback Google Gemini Vision), serta pengaturan password default otomatis.

---

## Fitur Utama

- **Registrasi End-to-End & Batch (`-n / --count`)** — Membuka halaman registrasi, mengirim OTP, menyelesaikan CAPTCHA, memverifikasi kode OTP, menyetujui *User Agreement* (jika muncul), lalu mengatur password default secara otomatis. Error pada satu akun dicatat tanpa menghentikan antrean akun berikutnya.
- **Temporary Email Berbasis REST API** — Menggunakan `https://tempmail.plus/api` secara langsung via `httpx.AsyncClient` tanpa perlu membuka tab webmail di browser, dengan pilihan 8 domain acak.
- **Hybrid Slider CAPTCHA Solver (Local-First + AI Fallback)** — Menggabungkan deteksi lokal (`OpenCV` Canny + `cv2.matchTemplate` + `ddddocr`) dan konsultasi **Google Gemini Vision** hanya saat tingkat kepercayaan lokal rendah, dilengkapi deteksi gambar duplikat (MD5) dan simulasi drag manusia (*quadratic ease-out* + jitter sumbu Y).
- **Auto-Detect Headless untuk VPS** — Pada sistem POSIX/Linux tanpa environment `DISPLAY`, browser otomatis beralih ke mode *headless*.
- **Penyimpanan Ganda (CSV & TXT)** — Setiap hasil registrasi (`SUCCESS` maupun `FAILED_CAPTCHA`) langsung disimpan ke file CSV ber-timestamp dan file TXT berformat pipe (`email|password|status`).
- **Terintegrasi CI Linting** — Workflow GitHub Actions otomatis memeriksa kualitas kode dengan `ruff check .` setiap kali ada `push` ke `main` atau `pull_request`.

---

## Arsitektur & Integrasi Modul

```mermaid
flowchart TD
    CLI["main.py<br/>CLI (-n / --count)"] --> LOG["src/utils.py<br/>setup_logger()"]
    CLI --> BOT["src/bot.py<br/>InfinixBot"]

    ENV[".env"] --> CFG["src/config.py<br/>Konfigurasi & Timeout"]
    ENV --> AI["src/ai_utils.py<br/>Google Gemini Vision"]

    CFG --> BOT
    CFG --> TM["src/temp_mail.py<br/>TempMailHelper"]
    CFG --> CAP["src/captcha.py<br/>SliderCaptchaSolver"]

    BOT --> TM
    TM <-->|"REST API (httpx)"| TMAPI[("tempmail.plus/api")]

    BOT <-->|"Playwright Chromium"| INFINIX[("Infinix ID Cloud<br/>login & home")]
    BOT --> CAP
    CAP <-->|"Canvas & Drag"| INFINIX
    CAP -->|"Fallback jika conf < 0.80"| AI
    AI <-->|"google-genai"| GEMINI[("Gemini API")]
    CAP -->|"Debug PNG"| DBG[("/tmp/captcha_debug/")]

    BOT --> SAVE["src/utils.py<br/>save_account()"]
    SAVE --> OUT[("accounts.csv & accounts.txt")]
```

---

## Struktur Repository

```text
infinix-id-automation/
├── .github/
│   └── workflows/          # Workflow CI GitHub Actions (install deps & ruff check .)
├── src/
│   ├── __init__.py
│   ├── ai_utils.py         # Client Google Gemini Vision untuk estimasi jarak slider CAPTCHA
│   ├── bot.py              # Orkestrator utama registrasi akun via Playwright
│   ├── captcha.py          # Hybrid solver slider puzzle CAPTCHA (OpenCV, ddddocr, Gemini)
│   ├── config.py           # Loader .env serta konstanta URL, timeout, polling, & CAPTCHA
│   ├── temp_mail.py        # Helper email sementara & polling OTP via tempmail.plus API
│   └── utils.py            # Konfigurasi logging & writer output CSV/TXT
├── .env.example            # Template variabel environment
├── .gitignore
├── main.py                 # Entry point CLI (-n / --count)
├── requirements.txt        # Daftar dependency Python
└── README.md
```

### Ringkasan Peran Setiap File

| File | Logger | Tanggung Jawab Utama |
| :--- | :--- | :--- |
| `main.py` | — | Mem-parsing argumen `-n` / `--count`, memanggil `setup_logger()`, menjalankan `InfinixBot().run()` dengan `asyncio.run()`, dan menangani `KeyboardInterrupt` (exit code `130`). |
| `src/config.py` | — | Memuat file `.env` via `python-dotenv`, mendefinisikan URL target, `DEFAULT_PASSWORD`, `OUTPUT_FILE`, `HEADLESS`, serta konstanta timeout, polling OTP, dan batas percobaan CAPTCHA. |
| `src/bot.py` | `infinix-bot` | Mengelola lifecycle Chromium (`1366×768`, `en-US`, auto-headless jika `DISPLAY` kosong), mengoordinasikan `TempMailHelper`, `SliderCaptchaSolver`, dan `save_account()` per akun. |
| `src/temp_mail.py` | `temp-mail` | Meng-generate email acak (10 karakter alfanumerik + 8 domain `tempmail.plus`), mem-polling inbox (`limit=20`), memfilter email verifikasi Infinix, dan mengekstrak OTP 4 digit. |
| `src/captcha.py` | `captcha` | Menunggu canvas puzzle siap, mendeteksi puzzle duplikat (MD5), menjalankan deteksi lokal + fallback AI, menerapkan retry offset & scaling, lalu melakukan drag slider human-like. |
| `src/ai_utils.py` | `ai_utils` | Menginisialisasi client `google-genai` (dengan `httpx.Client` custom timeout & connection pool), mengirim PNG canvas ke Gemini Vision, dan mengembalikan jarak drag integer (`15–280` px) serta mendukung agregasi median jika `samples > 1`. |
| `src/utils.py` | `infinix-bot` | Mengatur format log `[HH:MM:SS] [LEVEL] [name] pesan` dan menyimpan hasil registrasi secara *append* ke `accounts.csv` dan file companion `.txt`. |
| `.env.example` | — | Contoh konfigurasi environment yang perlu disalin menjadi `.env` sebelum bot dijalankan. |
| `requirements.txt` | — | Daftar paket Python (`playwright`, `opencv-python`, `numpy`, `ddddocr`, `python-dotenv`, `google-genai`, `openai`, `pillow`). |

---

## Alur Kerja Detail

### 1. Siklus Registrasi per Akun (`InfinixBot._register_single`)

1. Generate alamat email sementara melalui `TempMailHelper.open_and_get_email()`.
2. Buka `INFINIX_LOGIN_URL`, lalu klik menu **Register**.
3. Masukkan email sementara dan klik tombol **Get Code**.
4. Jalankan `SliderCaptchaSolver.solve()`. Jika gagal melewati batas percobaan, simpan akun dengan status `FAILED_CAPTCHA` lalu lanjut ke akun berikutnya.
5. Poll API `tempmail.plus` melalui `wait_for_otp()` hingga kode OTP 4 digit ditemukan (cocokkan pengirim berisi `infinix` atau subject berisi `verif`/`code`).
6. Isi OTP, klik **Register**, konfirmasi modal **CONFIRM** (*User Agreement & Privacy Policy*) bila muncul, dan tunggu navigasi ke `**/home**`.
7. Buka `INFINIX_HOME_URL` → **Account security** → **Password management** → **Set password**, isi `DEFAULT_PASSWORD` di kedua kolom, lalu klik **Finish**.
8. Simpan hasil dengan status `SUCCESS` ke file output CSV dan TXT.

### 2. Logika Hybrid Slider CAPTCHA (`SliderCaptchaSolver`)

Setiap percobaan (maksimal `SLIDER_MAX_ATTEMPTS = 8`):

1. **Validasi Canvas & Anti-Duplikat** — Menunggu render canvas (`std > 15` dan rasio piksel gelap/terang `> 0.01`, timeout `8000 ms`), menyimpan screenshot debug ke `/tmp/captcha_debug/attempt<N>.png`, dan mengecek hash MD5 12 karakter. Jika puzzle identik dengan percobaan sebelumnya, ikon refresh langsung diklik.
2. **Deteksi Lokal** — Mencari *puzzle piece* di sisi kiri canvas dengan *Canny edge detection* (otomatis *invert* jika background terang `mean > 120`) pada 4 rentang threshold (`50/150`, `80/180`, `30/100`, `100/200`), lalu mencari posisi lubang menggunakan:
   - `cv2.matchTemplate` (`TM_CCOEFF_NORMED`)
   - `ddddocr.slide_match` (`simple_target=True` dan `False`)
   - Jika kedua metode berselisih `≤ 6 px`, confidence dinaikkan menjadi minimal `0.88`.
3. **Prioritas Pemilihan Jarak Drag**:

| Prioritas | Label Sumber Log | Kondisi |
| :---: | :--- | :--- |
| 1 | `local-high` | Deteksi lokal tersedia dengan `confidence >= 0.80` (**AI dilewati**) |
| 2 | `ai` | Lokal kosong atau `confidence < 0.80`, dan Gemini mengembalikan jarak valid (`15–280 px`) |
| 3 | `local-fallback` | AI gagal/tidak tersedia, namun lokal memiliki `confidence >= 0.50` |

4. **Offset, Scaling & Human-Like Drag** — Menambahkan offset bertahap per percobaan dari `[0, 0, 0, -5, 5, -10, 10, -15]` (dibatasi minimum `15 px`), dikalikan rasio `display_scale`, lalu menggeser knob dengan kurva *quadratic ease-out* (`15` langkah, jeda `0.02–0.06 s`, jitter Y `±2.0 px`, jeda akhir `0.1 s`).

---

## Prasyarat & Instalasi

- **Python 3.11** (direkomendasikan agar selaras dengan lingkungan CI)
- **Koneksi internet** stabil ke Infinix Cloud, `tempmail.plus`, dan (opsional jika menggunakan fallback AI) Google Gemini API
- **API Key Google Gemini** (sangat disarankan untuk fallback CAPTCHA)

### Langkah Instalasi

```bash
# 1. Clone repository
git clone [https://github.com/DekuzenOkahiro/infinix-id-automation.git](https://github.com/DekuzenOkahiro/infinix-id-automation.git)
cd infinix-id-automation

# 2. Buat & aktifkan virtual environment (disarankan)
python3 -m venv .venv
source .venv/bin/activate

# 3. Install dependency Python
pip install --upgrade pip
pip install -r requirements.txt

# 4. Install browser Chromium untuk Playwright
playwright install chromium

# Khusus VPS Ubuntu/Debian (library sistem Chromium untuk headless)
playwright install-deps chromium
```

*(Catatan: `src/temp_mail.py` dan `src/ai_utils.py` meng-import `httpx`, yang ikut ter-install secara otomatis melalui dependency turunan `google-genai` / `openai`. Jika memakai environment minimal, pastikan `httpx` tersedia.)*

---

## Konfigurasi

Salin `.env.example` menjadi `.env`, lalu sesuaikan nilainya:

```bash
cp .env.example .env
```

```env
# --- Infinix ID ---
INFINIX_LOGIN_URL=[https://infinix-cloud.palm.tech/login](https://infinix-cloud.palm.tech/login)
INFINIX_HOME_URL=[https://infinix-cloud.palm.tech/home](https://infinix-cloud.palm.tech/home)
DEFAULT_PASSWORD=GantiDenganPasswordKuat123!
OUTPUT_FILE=accounts.csv
HEADLESS=false

# --- Gemini (direkomendasikan untuk fallback CAPTCHA) ---
GOOGLE_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite

# --- Disediakan di template (belum dipakai di kode saat ini) ---
TEMP_MAIL_URL=[https://temp-mail.io](https://temp-mail.io)
OPENAI_API_KEY=
```

### Referensi Variabel Environment

| Variabel | Default di Kode | Status | Keterangan |
| :--- | :--- | :--- | :--- |
| `INFINIX_LOGIN_URL` | `https://infinix-cloud.palm.tech/login` | Aktif | URL halaman login/registrasi Infinix ID |
| `INFINIX_HOME_URL` | `https://infinix-cloud.palm.tech/home` | Aktif | URL dashboard tempat menu *Account security* berada |
| `DEFAULT_PASSWORD` | Fallback di `src/config.py` | Aktif | Password yang otomatis diset untuk setiap akun baru — **wajib ubah** di `.env` |
| `OUTPUT_FILE` | `accounts.csv` | Aktif | Nama/path file CSV output relatif terhadap root repo (file `.txt` dibuat otomatis di path yang sama) |
| `HEADLESS` | `false` | Aktif | Set `true` untuk mode headless (otomatis dipaksa `true` di Linux tanpa `DISPLAY`) |
| `GOOGLE_API_KEY` | — | Aktif | API key Google Gemini untuk `src/ai_utils.py` (`GEMINI_API_KEY` juga didukung sebagai fallback nama variabel) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Aktif | Nama model Gemini Vision yang digunakan (`temperature=0`, `max_output_tokens=200`) |
| `TEMP_MAIL_URL` | — | Tidak aktif | Masih ada di `.env.example`, namun `src/temp_mail.py` langsung menggunakan API `https://tempmail.plus/api` |
| `OPENAI_API_KEY` | — | Tidak aktif | Tercantum sebagai placeholder opsional; fallback OpenAI belum diimplementasikan di `src/ai_utils.py` |

### Konstanta Internal (`src/config.py`)

| Konstanta | Nilai | Keterangan |
| :--- | :--- | :--- |
| `NAV_TIMEOUT` | `30_000` ms | Timeout navigasi halaman Playwright |
| `ELEMENT_TIMEOUT` | `20_000` ms | Timeout menunggu elemen UI terlihat |
| `CAPTCHA_TIMEOUT` | `15_000` ms | Timeout menunggu modal slider CAPTCHA muncul |
| `EMAIL_POLL_INTERVAL` | `3` detik | Jeda antar pengecekan inbox `tempmail.plus` |
| `EMAIL_POLL_TIMEOUT` | `120` detik | Batas waktu total menunggu email OTP |
| `SLIDER_MAX_ATTEMPTS` | `8` | Maksimal percobaan penyelesaian CAPTCHA per akun |

### Domain Temp Mail Aktif (`src/temp_mail.py`)

`mailto.plus` · `fexpost.com` · `fexbox.org` · `rover.info` · `merepost.com` · `mailbox.in.ua` · `fextemp.com` · `any.pink`

---

## Penggunaan

```bash
# Registrasi 1 akun (default)
python3 main.py

# Registrasi beberapa akun sekaligus (misal 5 akun)
python3 main.py -n 5
# atau
python3 main.py --count 5

# Contoh menjalankan langsung dalam mode headless
HEADLESS=true python3 main.py -n 3
```

Tekan `Ctrl+C` kapan saja untuk menghentikan proses dengan bersih (exit code `130`).

---

## Format Output

Hasil disimpan secara otomatis di dua file (berdasarkan `OUTPUT_FILE`, default `accounts.csv` dan `accounts.txt`):

**`accounts.csv`**
```csv
timestamp,email,password,status
2026-12-27T23:10:05,abc123xyz9@mailto.plus,YourPassword123!,SUCCESS
2026-12-27T23:11:42,def456uvw0@fexpost.com,YourPassword123!,FAILED_CAPTCHA
```

**`accounts.txt`**
```text
abc123xyz9@mailto.plus|YourPassword123!|SUCCESS
def456uvw0@fexpost.com|YourPassword123!|FAILED_CAPTCHA
```

| Status | Arti |
| :--- | :--- |
| `SUCCESS` | Akun berhasil terdaftar, OTP terverifikasi, dan password default berhasil diset |
| `FAILED_CAPTCHA` | Slider CAPTCHA gagal diselesaikan setelah 8 percobaan |

---

## CI & Kualitas Kode

Repository ini menggunakan GitHub Actions untuk menjalankan pengecekan lint otomatis di Python 3.11 setiap kali ada `push` ke branch `main` atau `pull_request`:

```bash
pip install ruff
ruff check .
```

---

## Troubleshooting & Keamanan

- **Jangan pernah commit file sensitif** — Pastikan `.env`, `accounts.csv`, `accounts.txt`, dan `__pycache__/` tetap berada di `.gitignore`. Gunakan `git add <nama_file>` secara selektif sebelum push.
- **Debugging CAPTCHA** — Setiap percobaan CAPTCHA menyimpan gambar canvas ke `/tmp/captcha_debug/attempt<N>.png` beserta log statistik (`mean`, `std`, hash MD5, kandidat lokal vs AI). Hapus folder tersebut secara berkala jika disk VPS terbatas.
- **Error browser di VPS** — Jika Chromium gagal diluncurkan di Ubuntu/Debian minimal, pastikan `playwright install-deps chromium` sudah dijalankan. Bot otomatis memakai flags `--no-sandbox`, `--disable-dev-shm-usage`, dan `--disable-gpu`.
- **OTP timeout** — Pastikan domain dari `tempmail.plus` belum diblokir oleh layanan target dan format isi email masih memuat kode 4 digit.
- **Gemini client tidak tersedia** — Jika log menampilkan `ai_utils tidak tersedia` atau `API key kosong/invalid`, bot tetap berjalan dengan mode deteksi lokal (`OpenCV` + `ddddocr`) tanpa fallback AI.

---

## Disclaimer

Repository ini disediakan untuk keperluan pembelajaran, eksperimen otomatisasi UI, dan pengujian pribadi. Gunakan secara bertanggung jawab serta patuhi Ketentuan Layanan (*Terms of Service*) dari platform yang digunakan.
