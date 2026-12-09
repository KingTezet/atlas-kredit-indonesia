# Atlas Kredit Indonesia

Dashboard publik untuk menelusuri kredit/pembiayaan dan kredit bermasalah (*non-performing loan*, NPL / *non-performing financing*, NPF) bank umum menurut lapangan usaha, Januari 2022–Desember 2024. Proyek kelompok mata kuliah Visualisasi Data dan Informasi, Universitas Sebelas April. Tema: **Perbankan**.

- Dashboard: https://atlas-kredit-indonesia.vercel.app
- Repositori: https://github.com/KingTezet/atlas-kredit-indonesia
- Laporan teknis (PDF): [reports/Laporan_Teknis_Atlas_Kredit.pdf](reports/Laporan_Teknis_Atlas_Kredit.pdf)

## Cakupan data

Bank umum, kredit kepada pihak ketiga bukan bank, kelompok penerima **lapangan usaha** (Tabel 3.1.a, Statistik Perbankan Indonesia, OJK). “Seluruh lapangan usaha” di aplikasi = 17 sektor panel. Kredit rumah tangga dan kelompok bukan lapangan usaha lainnya disimpan di SQLite tetapi berada **di luar** penyebut. Sektor 18 “Kegiatan yang belum jelas batasannya” bersaldo nol sepanjang panel sehingga tidak dapat dipilih.

| Item | Nilai |
|---|---|
| Panel | Jan 2022 – Des 2024, 36 bulan × 17 sektor = 612 baris, 0 sel hilang |
| Pembanding YoY | Jan–Des 2021 dari edisi Desember 2021 (di luar rentang layar) |
| Satuan | Rp miliar (sumber), ditampilkan Rp triliun |
| Tumpang tindih edisi | edisi paling mutakhir dipakai; 54 observasi tumpang tindih diperiksa, 0 berbeda |
| Snapshot | `data/atlas.sqlite`, hash isi di `data/manifest.json` |

### Sumber resmi

Otoritas Jasa Keuangan. *Statistik Perbankan Indonesia*, Tabel 3.1.a “Kredit/Pembiayaan dan NPL/NPF Bank Umum Kepada Pihak Ketiga Bukan Bank Berdasarkan Lapangan Usaha dan Bukan Lapangan Usaha Penerima Kredit”:

- [Edisi Desember 2021](https://ojk.go.id/id/kanal/perbankan/data-dan-statistik/statistik-perbankan-indonesia/Pages/Statistik-Perbankan-Indonesia---Desember-2021.aspx) (XLSX) — pembanding 2021
- [Edisi Desember 2022](https://ojk.go.id/id/kanal/perbankan/data-dan-statistik/statistik-perbankan-indonesia/Pages/Statistik-Perbankan-Indonesia---Desember-2022.aspx) (ZIP berisi XLSX; PDF hlm. 124)
- [Edisi Desember 2023](https://ojk.go.id/id/kanal/perbankan/data-dan-statistik/statistik-perbankan-indonesia/Pages/Statistik-Perbankan-Indonesia---Desember-2023.aspx) (ZIP berisi XLSX; PDF hlm. 124)
- [Edisi Desember 2024](https://ojk.go.id/id/kanal/perbankan/data-dan-statistik/statistik-perbankan-indonesia/Pages/Statistik-Perbankan-Indonesia---Desember-2024.aspx) (XLSX; PDF hlm. 124)

URL lampiran, SHA-256, sheet, dan rujukan sel setiap angka ada di `data/manifest.json` dan tabel `source`/`exposure` SQLite. Arsip mentah tidak disertakan di repo; skrip ETL mengunduhnya ulang.

## Struktur

| Path | Isi |
|---|---|
| `app.py` | Entry Dash, layout, callback, `server` WSGI (`app:server`), `/healthz` |
| `atlas/theme.py`, `assets/` | Tema hijau (template Plotly + token CSS), ikon (`icons.css`, dari `scripts/build_icons.py`), animasi angka (`motion.js`), popover/⌘K/menu (`ui.js`) |
| `atlas/etl.py`, `atlas/sectors.py` | Parser Tabel 3.1.a (header tahun/bulan, baris NPL, catatan) |
| `atlas/data.py`, `atlas/metrics.py`, `atlas/charts.py` | Query SQLite read-only, rumus (agregat, YoY, dekomposisi), lima grafik + narasi |
| `scripts/build_data.py` | ETL: unduh → validasi → `data/atlas.sqlite` + manifest |
| `scripts/build_report.py` | Generator laporan PDF dari snapshot dan fungsi yang sama |
| `tests/` | Uji unit (`pytest`) dan uji browser (`tests/browser_check.py`) |

## Menjalankan

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # runtime web
python app.py                            # http://127.0.0.1:8050
# produksi
gunicorn --bind 0.0.0.0:$PORT app:server
```

Membangun ulang data, menguji, dan membuat PDF:

```bash
pip install -r requirements-dev.txt
python scripts/build_data.py             # unduh lampiran OJK dan tulis ulang snapshot
python -m pytest                         # uji parser, rumus, angka acuan OJK
python tests/browser_check.py http://127.0.0.1:8050 reports/shots   # perlu Google Chrome
python scripts/build_report.py           # reports/Laporan_Teknis_Atlas_Kredit.pdf (perlu Google Chrome)
```

## Rumus

- Rasio NPL/NPF = 100 × Σ saldo bermasalah / Σ saldo kredit (berbobot saldo).
- Pertumbuhan YoY = 100 × (C bulan akhir / C bulan kalender yang sama tahun sebelumnya − 1).
- Perubahan rasio YoY dalam poin persentase (pp).
- Dekomposisi titik tengah: efek dalam sektor = Σ ½(w₀+w₁)(r₁−r₀); efek komposisi = Σ ½(r₀+r₁)(w₁−w₀).

Angka acuan (uji otomatis): Pertanian, perburuan dan kehutanan, Des 2024: rasio 1,94%, pertumbuhan YoY +5,25%, perubahan rasio +0,08 pp, efek komposisi 0,00.

## Deployment

Produksi: **Vercel** (paket Hobby, tanpa biaya), layanan Python/Flask terdeteksi otomatis dari `app.py`
(`app` = server Flask milik Dash; lihat `vercel.json`, `pyproject.toml`, `uv.lock`). Repo GitHub terhubung, sehingga
setiap push ke `main` membangun ulang produksi. Runtime Vercel memakai Python 3.12; kode diuji pada 3.11 dan 3.12.

Alternatif Render (Web Service gratis, Blueprint `render.yaml`):
build `pip install -r requirements.txt`, start `gunicorn --bind 0.0.0.0:$PORT app:server`, health check `/healthz`.

Halaman produksi membaca `data/atlas.sqlite` secara read-only dan tidak menghubungi OJK saat dibuka.

Bukti uji: lihat bagian *Verifikasi rilis* di bawah.

## Verifikasi rilis

Diuji 2026-12-09 17:12 WIB terhadap https://atlas-kredit-indonesia.vercel.app dari sesi browser baru tanpa login:

- GET anonim `/`, `/healthz`, `/assets/style.css`, `/_dash-layout` → HTTP 200 (HTTPS).
- `python -m pytest` → 20/20 lolos (parser, normalisasi angka, rasio berbobot, YoY lintas tahun, nol pembagi, data hilang, dekomposisi 80/20→20/80 = 3,20% → 6,80% dengan komposisi +3,60 pp, angka acuan OJK).
- `tests/browser_check.py` → 40/40 lolos: 3 kartu KPI + KPI YoY dan 5 grafik berisi data; grafik utama terlihat tanpa gulir pada 1229 × 873; popover Filter sektor/Periode (buka, Escape, Ctrl/⌘K); metrik, sektor (pencarian, satu, beberapa, kosong + pulihkan), rentang (satu bulan, Jan 2022) mengubah nilai dan judul; reset; perubahan beruntun mengikuti pilihan terakhir; animasi angka bertahap tanpa lompat ke 0 dan berformat Indonesia; keyboard (skip link, navigasi panah tabel audit); ponsel 390 px tanpa gulir horizontal + menu laci; reduced motion; tanpa error konsol/callback.
- Laporan: 5 halaman A4; satu temuan dihitung ulang via SQL langsung terhadap snapshot (2,78% → 2,15%, −0,63 pp) cocok dengan PDF.

## Tampilan

Desain mengikuti referensi pemilik (dashboard fintech hijau) pada viewport 1229 × 873 px; panduan tema ada di laporan PDF halaman 3–4.

| Sebelum | Sesudah |
| --- | --- |
| ![Sebelum, desktop](docs/screens/sebelum_desktop.png) | ![Sesudah, desktop](docs/screens/sesudah_desktop.png) |
| ![Sebelum, ponsel](docs/screens/sebelum_ponsel.png) | ![Sesudah, ponsel](docs/screens/sesudah_ponsel.png) |
