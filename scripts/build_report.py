"""Generator laporan teknis PDF (A4) dari snapshot dan fungsi yang sama dengan dashboard.

python scripts/build_report.py [--app-url URL] [--repo-url URL] [--shot-url URL]
Butuh Google Chrome (kaleido untuk SVG grafik, Playwright untuk screenshot UI dan cetak PDF).
Identitas kelompok dibaca dari data/kelompok.json bila ada.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import plotly.io as pio  # noqa: E402

from atlas import fmt  # noqa: E402
from atlas.charts import g1_trend, g2_rank, g4_scatter, g5_waterfall, snapshot_breaks, class_labels  # noqa: E402
from atlas.data import meta, panel, sources  # noqa: E402
from atlas.theme import GREEN, HEAT_COLORS, INK, INK_2, RULE, SURFACE  # noqa: E402

OUT = ROOT / "reports"
BUILD = OUT / "build"
PDF = OUT / "Laporan_Teknis_Atlas_Kredit.pdf"


def svg(fig, w, h):
    fig.update_layout(width=w, height=h, transition=dict(duration=0))
    s = pio.to_image(fig, format="svg", width=w, height=h).decode()
    return s[s.index("<svg"):]


def e(x):
    return html.escape(str(x))


def screenshots(url: str) -> dict:
    from playwright.sync_api import sync_playwright
    shots = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome")
        # viewport yang sama dengan referensi desain (1229 × 873 CSS px)
        pg = b.new_page(viewport={"width": 1229, "height": 873}, device_scale_factor=2,
                        reduced_motion="reduce")
        pg.goto(url, wait_until="networkidle", timeout=120000)
        pg.wait_for_selector("#g5 .js-plotly-plot", timeout=90000)
        pg.wait_for_timeout(2500)
        pg.screenshot(path=str(BUILD / "ui_fold.png"))
        box = pg.locator(".kpis").bounding_box()
        pg.screenshot(path=str(BUILD / "ui_top.png"),
                      clip={"x": 0, "y": 0, "width": 1229, "height": box["y"] + box["height"] + 20})
        pg.click(".side-search")
        pg.wait_for_timeout(500)
        pb = pg.locator("#pop-sectors").bounding_box()
        pg.screenshot(path=str(BUILD / "ui_pop.png"),
                      clip={"x": pb["x"] - 12, "y": pb["y"] - 12, "width": pb["width"] + 24, "height": pb["height"] + 24})
        pg.keyboard.press("Escape")
        pg.locator("#sec-g3").screenshot(path=str(BUILD / "ui_g3.png"))
        m = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                       reduced_motion="reduce")
        m.goto(url, wait_until="networkidle", timeout=120000)
        m.wait_for_selector("#g5 .js-plotly-plot", timeout=90000)
        m.wait_for_timeout(2000)
        m.screenshot(path=str(BUILD / "ui_mobile.png"))
        b.close()
    for k in ("ui_fold", "ui_top", "ui_pop", "ui_g3", "ui_mobile"):
        shots[k] = "data:image/png;base64," + base64.b64encode((BUILD / f"{k}.png").read_bytes()).decode()
    return shots


def findings(p):
    s = p.sectors
    f = {}
    # Temuan 1 — tren agregat, seluruh sektor, Jan 2022 – Des 2024
    r1 = g1_trend(p, s, "2022-01", "2024-12", "ratio", True)
    a0, a1 = p.aggregate(s, "2022-01"), p.aggregate(s, "2024-12")
    f["t1"] = {
        "R0": a0["R"].value, "R1": a1["R"].value, "C0": a0["C"].value, "C1": a1["C"].value,
        "B0": a0["B"].value, "B1": a1["B"].value, "yoy": p.yoy_growth(s, "2024-12").value,
        "dr_yoy": p.ratio_change_yoy(s, "2024-12").value, "fig": r1["fig"], "title": r1["title"],
    }
    # Temuan 2 — perbandingan sektor Des 2024 vs Des 2023
    r4 = g4_scatter(p, s, "2024-12", True)
    t = p.sector_table(s, "2024-12")
    both = t[(t.growth_yoy > 0) & (t.dratio_yoy > 0)].sort_values("credit", ascending=False)
    r2 = g2_rank(p, s, "2024-12", "credit", True)
    f["t2"] = {"n": r4["count"][0], "m": r4["count"][1], "both": both, "fig": r4["fig"],
               "title": r4["title"], "rank": r2["table"], "table": t}
    # Temuan 3 — dekomposisi Des 2022 -> Des 2024
    r5 = g5_waterfall(p, s, "2022-12", "2024-12", True)
    f["t3"] = {"d": r5["decomp"], "fig": r5["fig"], "title": r5["title"]}
    return f


CSS = f"""
@page {{ size: A4; margin: 0; }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; }}
body {{ font-family: Inter, system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif; color: {INK};
       font-size: 10.5pt; line-height: 1.42; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.page {{ width: 210mm; height: 297mm; padding: 17mm 19mm 15mm; position: relative; overflow: hidden;
         page-break-after: always; break-after: page; }}
.page:last-child {{ page-break-after: auto; break-after: auto; }}
.folio {{ position: absolute; left: 19mm; right: 19mm; bottom: 8mm; display: flex; justify-content: space-between;
          font-size: 8pt; color: {INK_2}; border-top: 0.5pt solid {RULE}; padding-top: 2mm; }}
h1 {{ font-size: 25pt; line-height: 1.08; margin: 0 0 2mm; letter-spacing: -0.01em; }}
h2 {{ font-size: 14pt; margin: 0 0 2.5mm; padding-top: 1mm; }}
h3 {{ font-size: 10.5pt; margin: 3mm 0 1mm; }}
p {{ margin: 0 0 2.2mm; }}
.kicker {{ font-size: 8.5pt; letter-spacing: .08em; text-transform: uppercase; color: {INK_2}; margin-bottom: 2mm; }}
.lead {{ font-size: 11.5pt; color: {INK}; }}
.muted {{ color: {INK_2}; }}
.small {{ font-size: 8.8pt; }}
.rule {{ border-top: 1.2pt solid {GREEN}; margin: 3mm 0; }}
table {{ border-collapse: collapse; width: 100%; font-size: 8.8pt; }}
th, td {{ border-bottom: 0.5pt solid {RULE}; padding: 1.3mm 1.6mm; text-align: left; vertical-align: top; }}
th {{ border-bottom: 0.8pt solid {INK}; color: {INK_2}; font-weight: 600; background: {SURFACE}; }}
td.n, th.n {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6mm; }}
.grid3 {{ display: grid; grid-template-columns: 1.3fr 1fr; gap: 6mm; }}
.box {{ border: 0.6pt solid {RULE}; padding: 3mm 3.5mm; }}
.box--dark {{ background: {GREEN}; color: #fff; border-color: {GREEN}; }}
.box--dark .muted {{ color: #D5EADF; }}
.box {{ border-radius: 2.5mm; }}
img.shot {{ border: 0.5pt solid {RULE}; border-radius: 2mm; }}
.kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 3mm; margin: 3mm 0; }}
.kpi .v {{ font-size: 15pt; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1.15; }}
.kpi .l {{ font-size: 8.3pt; }}
figure {{ margin: 0 0 2mm; }}
figcaption {{ font-size: 8.5pt; color: {INK_2}; margin-top: 1mm; }}
figure svg {{ width: 100%; height: auto; display: block; }}
img {{ max-width: 100%; display: block; }}
.q {{ margin: 0; padding-left: 5mm; }}
.q li {{ margin-bottom: 1mm; }}
a {{ color: {GREEN}; }}
.find {{ border-left: 2.2pt solid {GREEN}; padding-left: 3.5mm; margin: 2mm 0 3mm; }}
.find .num {{ font-size: 8.5pt; letter-spacing: .08em; text-transform: uppercase; color: {INK_2}; }}
.find h2 {{ font-size: 13pt; margin: 0.5mm 0 1.5mm; }}
.sw {{ display: inline-block; width: 9mm; height: 5mm; border: 0.5pt solid {RULE}; border-radius: 1mm; vertical-align: middle; margin-right: 1.5mm; }}
td:first-child {{ white-space: nowrap; }}
.legend td {{ border: 0; padding: 0.8mm 1mm; }}
.anno {{ position: relative; }}
.tok {{ font-family: ui-monospace, Menlo, monospace; font-size: 8.3pt; }}
.arch svg text {{ font-family: Inter, system-ui, Arial, sans-serif; }}
.refs li {{ margin-bottom: 1.4mm; font-size: 9pt; }}
"""


def arch_svg():
    boxes = [
        (0, "Arsip OJK", ["SPI Des 2021–2024", "XLSX / ZIP Tabel 3.1.a", "SHA-256 di manifest"]),
        (1, "ETL", ["scripts/build_data.py", "atlas/etl.py (parser)", "validasi + rekonsiliasi"]),
        (2, "Snapshot SQLite", ["data/atlas.sqlite", "source · sector · exposure", "observation_trail · meta"]),
        (3, "Analitik bersama", ["atlas/data.py (read-only, cache)", "atlas/metrics.py (rumus)", "atlas/charts.py + theme.py"]),
    ]
    W, bw, bh, gap = 720, 165, 78, 20
    out = [f'<svg viewBox="0 0 {W} 210" xmlns="http://www.w3.org/2000/svg" font-size="10.5">']
    out.append('<defs><marker id="a" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">'
               f'<path d="M0,0 L8,4 L0,8 z" fill="{INK}"/></marker></defs>')
    for i, title, lines in boxes:
        x = i * (bw + gap)
        fill = GREEN if i == 2 else "#FFFFFF"
        tc = "#FFFFFF" if i == 2 else INK
        sc = "#D5EADF" if i == 2 else INK_2
        out.append(f'<rect x="{x+0.5}" y="10.5" width="{bw}" height="{bh}" fill="{fill}" stroke="{INK}" stroke-width="1"/>')
        out.append(f'<text x="{x+10}" y="30" font-weight="700" fill="{tc}">{e(title)}</text>')
        for k, ln in enumerate(lines):
            out.append(f'<text x="{x+10}" y="{48+k*14}" fill="{sc}" font-size="9.5">{e(ln)}</text>')
        if i < 3:
            out.append(f'<line x1="{x+bw+2}" y1="49" x2="{x+bw+gap-2}" y2="49" stroke="{INK}" stroke-width="1.2" marker-end="url(#a)"/>')
    # cabang ke bawah
    x3 = 3 * (bw + gap)
    outs = [(W - 2 * (bw + 70) - 24, "app.py · Dash", ["callback → KPI, G1–G5, tabel audit", "assets/: CSS, ikon, motion.js, ui.js",
                                         "Flask WSGI app:server → HTTPS"]),
            (W - (bw + 70) - 1, "scripts/build_report.py", ["SVG dari fungsi grafik yang sama", "screenshot UI produksi",
                                                  "→ PDF laporan ini"])]
    for x, title, lines in outs:
        out.append(f'<rect x="{x+0.5}" y="124.5" width="{bw+70}" height="{bh}" fill="{SURFACE}" stroke="{INK}" stroke-width="1"/>')
        out.append(f'<text x="{x+10}" y="144" font-weight="700" fill="{INK}">{e(title)}</text>')
        for k, ln in enumerate(lines):
            out.append(f'<text x="{x+10}" y="{162+k*14}" fill="{INK_2}" font-size="9.5">{e(ln)}</text>')
        out.append(f'<line x1="{x3+bw/2}" y1="90" x2="{x+(bw+70)/2}" y2="122" stroke="{INK}" stroke-width="1.2" marker-end="url(#a)"/>')
    out.append(f'<text x="0" y="150" fill="{INK_2}" font-size="9.5">Pengunduhan hanya saat ETL;</text>')
    out.append(f'<text x="0" y="164" fill="{INK_2}" font-size="9.5">halaman produksi tidak</text>')
    out.append(f'<text x="0" y="178" fill="{INK_2}" font-size="9.5">menghubungi OJK.</text>')
    out.append("</svg>")
    return "".join(out)


def build(app_url: str, repo_url: str, shot_url: str | None = None):
    BUILD.mkdir(parents=True, exist_ok=True)
    p = panel()
    M = meta()
    src = sources()
    F = findings(p)
    shots = screenshots(shot_url or app_url)
    pdf_url = f"{repo_url}/raw/main/reports/Laporan_Teknis_Atlas_Kredit.pdf"
    roster_path = ROOT / "data" / "kelompok.json"
    roster = json.loads(roster_path.read_text()) if roster_path.exists() else None
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).strftime("%d-%m-%Y")

    logo = "data:image/svg+xml;base64," + base64.b64encode((ROOT / "assets" / "logo.svg").read_bytes()).decode()
    t1, t2, t3 = F["t1"], F["t2"], F["t3"]
    d = t3["d"]
    det = d["detail"].sort_values("within")
    top_within = det.iloc[0]

    # ringkasan precision penuh untuk catatan audit
    audit = {
        "snapshot_hash": M["snapshot_hash"], "generated_wib": today,
        "t1": {k: t1[k] for k in ("R0", "R1", "C0", "C1", "yoy", "dr_yoy")},
        "t2": {"n": t2["n"], "m": t2["m"],
               "both": t2["both"][["sector_id", "growth_yoy", "dratio_yoy", "credit"]].to_dict("records")},
        "t3": {k: d[k] for k in ("R0", "R1", "delta", "within", "mix", "residual")},
    }
    (OUT / "temuan_presisi_penuh.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False))

    if roster:
        ident = (f"{e(roster.get('kelompok', 'Kelompok'))} · " + "; ".join(
            f"{e(a['nama'])} ({e(a.get('nim', '—'))}){' — ketua' if a.get('ketua') else ''}" for a in roster["anggota"]))
    else:
        ident = ("Proyek kelompok Universitas Sebelas April (UNSAP). <b>Nama, NIM, dan ketua belum diberikan "
                 "kepada penyusun</b>; lengkapi melalui data/kelompok.json lalu jalankan ulang generator.")

    def folio(n):
        return (f'<div class="folio"><span>Atlas Kredit Indonesia · Laporan teknis</span>'
                f'<span>Halaman {n} dari __TOTAL__</span></div>')

    def page(n, body):
        return f'<section class="page">{body}{folio(n)}</section>'

    both_txt = "; ".join(f"{r.short} ({fmt.pct(r.growth_yoy, 2, True)}; {fmt.pp(r.dratio_yoy)})"
                         for r in t2["both"].itertuples())
    rank = t2["rank"]
    perd = rank[rank.sector_id == "LU07"].iloc[0]
    tt = t2["table"]
    bi = tt[tt.sector_id == "LU17"].iloc[0]
    n_down = int(((tt.growth_yoy > 0) & (tt.dratio_yoy < 0)).sum())
    max_up = t2["both"].dratio_yoy.max()
    big = tt[tt.credit > 100_000]
    perd_top = big.sort_values("ratio", ascending=False).iloc[0].sector_id == "LU07"

    # ---------------- halaman 1
    p1 = f"""
<div class="kicker">Laporan teknis · Visualisasi Data dan Informasi · Tema 4: Perbankan</div>
<div style="display:flex;align-items:center;gap:4mm"><img src="{logo}" style="width:14mm;height:14mm">
<h1 style="margin:0">Atlas Kredit Indonesia</h1></div>
<p class="lead">Kredit/pembiayaan dan kredit bermasalah (<i>non-performing loan</i>, NPL / <i>non-performing financing</i>, NPF)
bank umum menurut lapangan usaha, Januari 2022–Desember 2024.</p>
<p class="small muted">{ident}</p>
<div class="rule"></div>
<div class="grid3">
<div>
<h3>Tautan</h3>
<p class="small">Dashboard: <a href="{e(app_url)}">{e(app_url)}</a><br>
Repositori: <a href="{e(repo_url)}">{e(repo_url)}</a><br>
PDF ini: <a href="{e(pdf_url)}">{e(pdf_url)}</a></p>
<h3>Cakupan</h3>
<p class="small">Bank umum; kredit kepada pihak ketiga bukan bank; kelompok penerima <b>lapangan usaha</b> pada
Tabel 3.1.a Statistik Perbankan Indonesia (OJK). Panel {M['panel_months']} bulan × {M['selectable_sectors']} sektor,
0 sel hilang, data akhir {fmt.month_long(M['last_month'])}. Kredit rumah tangga dan bukan lapangan usaha lainnya
di luar penyebut. Sektor 18 (“belum jelas batasannya”) bersaldo nol sepanjang panel sehingga tidak dipilih.</p>
<h3>Lima pertanyaan analitis</h3>
<ol class="q small">
<li><b>G1 garis</b> — bagaimana saldo atau rasio portofolio pilihan berubah selama rentang?</li>
<li><b>G2 batang horizontal</b> — sektor mana tertinggi pada bulan akhir?</li>
<li><b>G3 heatmap</b> — pada bulan dan sektor mana tekanan kredit paling terlihat?</li>
<li><b>G4 scatter</b> — sektor mana tumbuh setahun terakhir sekaligus rasionya naik?</li>
<li><b>G5 waterfall</b> — berapa perubahan rasio dari dalam sektor vs pergeseran komposisi?</li>
</ol>
</div>
<div>
<h3>Ringkasan hasil</h3>
<div class="box box--dark small"><b>1.</b> Rasio NPL/NPF seluruh lapangan usaha turun dari {fmt.pct(t1['R0'])}
(Jan 2022) menjadi {fmt.pct(t1['R1'])} (Des 2024), {fmt.pp(t1['R1'] - t1['R0'])}, sementara saldo kredit
naik {fmt.pct(100 * (t1['C1'] / t1['C0'] - 1), 2, True)}.</div>
<div class="box small" style="margin-top:2mm"><b>2.</b> Pada Des 2024 dibanding Des 2023, hanya {t2['n']} dari {t2['m']}
sektor tumbuh sekaligus rasionya naik: {e(both_txt)}.</div>
<div class="box small" style="margin-top:2mm"><b>3.</b> Dari penurunan {fmt.pp(d['delta'])} (Des 2022 → Des 2024),
{fmt.pp(d['within'])} berasal dari perbaikan rasio di dalam sektor dan {fmt.pp(d['mix'])} dari pergeseran komposisi.</div>
<h3>Teknologi</h3>
<p class="small">Python 3.11 (Vercel memakai 3.12), Plotly Dash 4.5, Plotly Graph Objects, tema kustom
<span class="tok">atlas/theme.py</span>, SQLite read-only, hosting HTTPS Vercel (layanan Flask/WSGI) tanpa login.</p>
</div>
</div>
<figure style="margin-top:3mm"><img class="shot" src="{shots['ui_top']}">
<figcaption>Gambar 1. Dashboard pada viewport referensi 1229 × 873 px, filter awal: Jan 2023–Des 2024, 17 sektor,
metrik rasio. Halaman lengkap pada Gambar 3.</figcaption></figure>
"""

    # ---------------- halaman 2: arsitektur + data
    src_rows = "".join(
        f"<tr><td>{e(r.edition)}</td><td>{e(r.role)}</td><td>{e(r.sheet)}</td>"
        f"<td class='n'>{e(r.months.replace('..', '–'))}</td><td class='tok'>{e(r.sha256[:12])}…</td></tr>"
        for r in src.itertuples())
    p2 = f"""
<h2>1. Arsitektur sistem</h2>
<div class="arch">{arch_svg()}</div>
<p class="small muted">Gambar 2. Alur produksi sesuai kode di repositori. Satu implementasi rumus
(<span class="tok">atlas/metrics.py</span>) dipakai callback Dash, tabel audit, dan laporan ini. Cache pembacaan
berbasis hash snapshot; keadaan filter milik masing-masing pengunjung (callback tanpa state server).</p>
<h2>2. Sumber, pembersihan, dan verifikasi</h2>
<table><tr><th>Edisi SPI (OJK)</th><th>Peran</th><th>Sheet</th><th class="n">Kolom bulan</th><th>SHA-256</th></tr>{src_rows}</table>
<p class="small" style="margin-top:2mm"><b>Pembacaan.</b> Parser membaca header tahun bertingkat dan label bulan;
kolom tahunan tanpa label bulan dilewati karena bukan observasi bulanan. Setiap baris sektor dipasangkan dengan baris
“NPL/NPF” di bawahnya; bagian bukan lapangan usaha dipisahkan. Nilai XLSX disimpan pada presisi penuh (Rp miliar,
desimal); format cetak Indonesia (523.784) hanya dipakai saat render. Tanda “-” menjadi data hilang, bukan nol;
penanda “*)” (mis. “Mar *)” edisi 2024) dicatat di kolom <span class="tok">notes</span>.</p>
<p class="small"><b>Verifikasi.</b> Kunci (bulan, sektor) unik; 0 ≤ saldo bermasalah ≤ saldo kredit untuk semua 612 baris.
Bulan yang muncul di dua edisi memakai edisi paling mutakhir; {M['overlaps_checked']} observasi tumpang tindih diperiksa,
{M['revised_overlaps']} berbeda. Angka acuan Pertanian, perburuan dan kehutanan (XLSX = PDF hlm. 124): Des 2023
497.658 / 9.271, Des 2024 523.784 / 10.180 → rasio 1,94%, pertumbuhan YoY +5,25%, perubahan rasio +0,08 poin
persentase, efek komposisi 0,00 (diuji otomatis). Tabel 3.1.a tidak memuat subtotal lapangan usaha, sehingga rekonsiliasi
dilakukan lewat sampel sel awal, tengah, dan akhir panel terhadap PDF. ETL dijalankan dua kali dengan hash isi logis identik
(<span class="tok">{M['snapshot_hash'][:16]}…</span>).</p>
<p class="small"><b>Agregasi.</b> Rasio = 100 × Σ saldo bermasalah / Σ saldo kredit (berbobot saldo, bukan rerata rasio).
Pertumbuhan YoY membandingkan bulan kalender yang sama setahun sebelumnya; pembanding 2021 diambil dari edisi Desember 2021
meski di luar rentang layar. Dekomposisi titik tengah: efek dalam sektor = Σ ½(w₀+w₁)(r₁−r₀), efek komposisi =
Σ ½(r₀+r₁)(w₁−w₀); identitas diperiksa dengan toleransi 10⁻⁶ poin persentase.</p>
<p class="small"><b>Keterbatasan.</b> Data agregat bank umum per lapangan usaha; tidak memuat debitur, wilayah, atau
restrukturisasi. Sektor bersaldo sangat kecil (Badan internasional, Rp0,01 triliun) dapat memiliki rasio ekstrem.
Analisis bersifat deskriptif dan tidak menyatakan sebab ekonomi.</p>
"""

    # ---------------- halaman 3–4: tema
    br = snapshot_breaks(p)
    labels = class_labels(br)
    legend_rows = "".join(f"<tr><td><span class='sw' style='background:{g}'></span></td><td class='tok'>{g}</td>"
                          f"<td>{e(l)}</td></tr>" for g, l in zip(HEAT_COLORS, labels))
    tokens = [("--c-bg", "#FFFFFF", "sidebar, bilah atas, kartu"), ("--c-canvas", "#F7F7F7", "bidang konten, kartu mini"),
              ("--c-surface", "#F9F9F9", "kaki kartu KPI, kepala tabel, kolom cari"),
              ("--c-ink", "#1A1A1A", "teks, angka"), ("--c-ink-2", "#6B6B6B", "teks sekunder, sumbu"),
              ("--c-rule", "#EAEAEA", "garis kartu 1 px, kontrol"),
              ("--c-green", "#04693E", "kartu KPI utama, tombol utama, pil aktif, garis G1"),
              ("--c-green-2", "#1A9658", "sorotan gradien kartu hijau"),
              ("--c-green-bg", "#E6F4EC", "lencana membaik, tag grafik"),
              ("--c-red", "#D64545", "lencana/status memburuk, seri risiko G4"),
              ("--c-lav", "#EEEBFE", "kotak ikon kartu KPI putih"),
              ("menu aktif", "#2E2E2E→#141414", "gradien hitam menu aktif sidebar")]
    tok_rows = "".join(f"<tr><td><span class='sw' style='background:{v.split('→')[0]}'></span>{e(k)}</td>"
                       f"<td class='tok'>{e(v)}</td><td>{e(u)}</td></tr>" for k, v, u in tokens)
    p3 = f"""
<h2>3. Panduan tema kustom</h2>
<p class="small">Tema mengikuti referensi desain pemilik (dashboard fintech hijau) secara 1:1 pada desktop; referensi ini
menggantikan aturan monokrom, radius 4 px, dan larangan gradien/kapsul pada PRD awal. Warna, ukuran, dan jarak diukur
langsung dari gambar referensi (1844 × 1310 px = 1229 × 873 CSS px pada 1,5×), lalu dicocokkan lewat screenshot
berdampingan dan overlay 50% pada viewport yang sama. Token ditetapkan sekali di <span class="tok">atlas/theme.py</span>
(template Plotly “atlas”) dan <span class="tok">assets/style.css</span> (CSS custom properties).</p>
<div class="grid2">
<div>
<table><tr><th>Token</th><th>Nilai</th><th>Pemakaian</th></tr>{tok_rows}</table>
</div>
<div>
<h3 style="margin-top:0">Tata letak (CSS px)</h3>
<p class="small">Sidebar putih 248 · bilah atas 72 · bidang konten #F7F7F7 dengan sudut kiri atas 16 · tiga kartu KPI
sejajar tinggi 165 (badan 128 + kaki 37), jarak 22 · baris kedua 40/60 (357 : 559) tinggi 339: ringkasan sektor dengan
empat kartu mini 2 × 2, dan grafik utama yang langsung terlihat saat dibuka · tabel audit bergaya “aktivitas terbaru” ·
panel analitik G2–G5 · Metode. Daftar 17 sektor berada di popover “Filter sektor” (⌘/Ctrl K).</p>
<h3>Tipografi</h3>
<p class="small">Inter bila tersedia, lalu <span class="tok">system-ui</span>; bobot 400/500. Judul halaman 21 px,
judul kartu 17 px, angka KPI 25 px, angka grafik utama 30 px, isi 13–14 px. Semua angka memakai
<span class="tok">tabular-nums</span> dan format Indonesia (1.234,56; Rp triliun; %; pp).</p>
<h3>Logo dan komponen</h3>
<p class="small">Logo <span class="tok">assets/logo.svg</span>: huruf A (Atlas) putih dengan palang hijau muda dan titik
data, di atas ubin hijau bergradien; dipakai di sidebar, favicon, dan sampul laporan. Radius kartu 16 px, kontrol 10 px, pil penuh. Garis 1 px #EAEAEA, tanpa bayangan pada kartu; popover
berbayang lembut. Ikon garis 1,8 px (gaya lucide) sebagai CSS mask. Lencana perubahan: hijau = membaik
(kredit naik; saldo/rasio bermasalah turun), merah = memburuk, dengan panah arah. Fokus keyboard: garis hijau 2 px.</p>
<h3>Legenda sel heatmap G3 (5 kelas hijau)</h3>
<table class="legend">{legend_rows}<tr><td><span class='sw' style='border:0.6pt dashed #8A8A8A'></span></td><td></td><td>Tidak tersedia</td></tr></table>
<p class="small muted">Batas kelas = kuantil 20/40/60/80 dari seluruh 612 sel rasio sektor × bulan di snapshot,
dibulatkan ke 0,25 dan tetap untuk semua filter.</p>
</div>
</div>
<h3>Interaksi dan gerak</h3>
<p class="small">Angka KPI dan angka grafik utama beranimasi ±500 ms ease-out dari angka yang sedang tampil ke nilai terbaru;
bila filter berubah cepat, animasi lama dibatalkan dan animasi baru berlanjut dari angka yang terlihat (tidak kembali ke 0).
Lebar angka dicadangkan selama animasi agar tata letak tidak bergeser. Grafik memudar halus 200 ms selama data dimuat (tanpa
morph data yang bisa patah), popover dan tooltip 150–250 ms. Teks panjang tiap grafik dilipat di “Cara membaca”. Angka perantara <span class="tok">aria-hidden</span>; pembaca layar menerima nilai akhir. Dengan
<span class="tok">prefers-reduced-motion</span> semua nilai tampil seketika dan transisi nol; mode cetak memakai nilai akhir.</p>
"""
    p3b = f"""
<h2 style="margin-bottom:1.5mm">Panduan tema — tampilan</h2>
<figure><img class="shot" src="{shots['ui_fold']}">
<figcaption>Gambar 3. Layar pertama pada viewport referensi 1229 × 873 px: sidebar berikon dengan menu aktif hitam,
header ringkas (periode + Reset), tiga kartu KPI, ringkasan sektor (40%) dan grafik utama (60%), tabel audit.</figcaption></figure>
<div class="grid3">
<div>
<figure><img class="shot" src="{shots['ui_pop']}" style="max-height:56mm; width:auto; margin:0 auto">
<figcaption>Gambar 4. Popover “Filter sektor”: pencarian, Pilih semua/Kosongkan, 17 kotak centang.</figcaption></figure>
<figure><img class="shot" src="{shots['ui_g3']}" style="max-height:44mm; width:auto; margin:0 auto"><figcaption>Gambar 5. Panel G3 dengan legenda kelas hijau.</figcaption></figure>
</div>
<figure><img class="shot" src="{shots['ui_mobile']}" style="max-height:104mm; width:auto; margin:0 auto">
<figcaption>Gambar 6. Ponsel 390 px: sidebar menjadi menu laci, kartu menumpuk satu kolom.</figcaption></figure>
</div>
"""

    # ---------------- halaman 4: temuan 1 & 2
    g1svg = svg(t1["fig"], 760, 255)
    g4svg = svg(t2["fig"], 760, 315)
    p4 = f"""
<h2>4. Temuan</h2>
<div class="find"><div class="num">Temuan 1 · tren agregat (G1)</div>
<h2>Rasio NPL/NPF seluruh lapangan usaha turun {fmt.num(abs(t1['R1'] - t1['R0']))} poin persentase dalam tiga tahun</h2>
<p class="small">Rasio berbobot saldo 17 sektor turun dari <b>{fmt.pct(t1['R0'])}</b> (Januari 2022) menjadi
<b>{fmt.pct(t1['R1'])}</b> (Desember 2024), {fmt.pp(t1['R1'] - t1['R0'])}. Pada periode yang sama saldo kredit naik dari
{fmt.triliun(t1['C0'])} menjadi {fmt.triliun(t1['C1'])} dan saldo bermasalah turun dari {fmt.triliun(t1['B0'])} menjadi
{fmt.triliun(t1['B1'])}. Pertumbuhan kredit Des 2024 terhadap Des 2023 {fmt.pct(t1['yoy'], 2, True)}, dengan perubahan rasio
{fmt.pp(t1['dr_yoy'])}. Penurunan rasio terjadi karena pembilang turun dan penyebut naik sekaligus.</p></div>
<figure>{g1svg}<figcaption>Gambar 7. G1, metrik Rasio NPL/NPF, filter: Dari Jan 2022, Sampai Des 2024, seluruh 17 sektor.
Satuan %. Sumber: OJK, SPI Tabel 3.1.a.</figcaption></figure>
<div class="find"><div class="num">Temuan 2 · perbandingan sektor (G4, G2)</div>
<h2>Hanya {t2['n']} dari {t2['m']} sektor tumbuh sekaligus rasionya naik dalam setahun</h2>
<p class="small">Membandingkan Des 2024 dengan Des 2023: {e(both_txt)}. Ketiganya berada di kuadran kanan atas tetapi
kenaikan rasionya kecil (paling besar {fmt.pp(max_up, 2, False)}). Perdagangan besar dan eceran patut diperhatikan karena bersaldo
{fmt.triliun(perd['credit'])} (peringkat saldo ke-{int(perd['rank'])}) dan rasionya {fmt.pct(perd['ratio'])}{', tertinggi di antara sektor bersaldo di atas Rp100 triliun' if perd_top else ''}.
{n_down} sektor lain tumbuh dengan rasio turun. Badan internasional (saldo {fmt.triliun(bi.credit)})
berubah {fmt.pct(bi.growth_yoy, 2, True)} dengan rasio {fmt.pp(bi.dratio_yoy)}; nilainya ekstrem karena penyebut sangat kecil.</p></div>
<figure>{g4svg}<figcaption>Gambar 8. G4, bulan akhir Des 2024 (pembanding Des 2023), seluruh 17 sektor. X: pertumbuhan
kredit YoY (%); Y: perubahan rasio YoY (poin persentase).</figcaption></figure>
"""

    # ---------------- halaman 5: temuan 3 + refs
    g5svg = svg(t3["fig"], 800, 240)
    rows = "".join(
        f"<tr><td>{e(r.short)}</td><td class='n'>{fmt.num(r.w0)}</td><td class='n'>{fmt.num(r.w1)}</td>"
        f"<td class='n'>{fmt.num(r.r0)}</td><td class='n'>{fmt.num(r.r1)}</td><td class='n'>{fmt.num(r.within, 3, True)}</td>"
        f"<td class='n'>{fmt.num(r.mix, 3, True)}</td></tr>"
        for r in d["detail"].sort_values("total").head(5).itertuples())
    p5 = f"""
<div class="find"><div class="num">Temuan 3 · komposisi vs dalam sektor (G5)</div>
<h2>Sekitar {fmt.num(100 * d['within'] / d['delta'], 0)}% penurunan rasio berasal dari perbaikan di dalam sektor</h2>
<p class="small">Seluruh 17 sektor, posisi Des 2022 → Des 2024: rasio {fmt.pct(d['R0'])} → {fmt.pct(d['R1'])}, perubahan
<b>{fmt.pp(d['delta'])}</b>. Efek dalam sektor <b>{fmt.pp(d['within'])}</b>; efek komposisi <b>{fmt.pp(d['mix'])}</b>
(selisih identitas {abs(d['residual']):.1e}). Kontributor dalam sektor terbesar adalah {e(top_within.short)}
({fmt.pp(top_within.within, 3)}; rasio {fmt.pct(top_within.r0)} → {fmt.pct(top_within.r1)}). Efek komposisi negatif
karena porsi kredit bergeser dari sektor berasio tinggi (industri pengolahan, perdagangan, konstruksi) ke sektor berasio
rendah (pertambangan, transportasi, perantara keuangan). Kedua komponen searah, jadi tidak ada yang mengimbangi.</p></div>
<div>
<figure>{g5svg}<figcaption>Gambar 9. G5, filter: Dari Des 2022, Sampai Des 2024, seluruh 17 sektor. Satuan % dan
poin persentase (pp).</figcaption></figure>
<table><tr><th>Sektor</th><th class="n">w₀ %</th><th class="n">w₁ %</th><th class="n">r₀ %</th><th class="n">r₁ %</th>
<th class="n">dalam</th><th class="n">komp.</th></tr>{rows}</table>
<p class="small muted" style="margin-top:1.5mm">Tabel 2. Lima kontribusi total terbesar (pp). Rincian lengkap: G5 → “Rincian per sektor”.</p>
</div>
<p class="small"><b>Batas inferensi.</b> Dekomposisi memisahkan perubahan rasio secara aritmetis; ia tidak menjelaskan
penyebab (mis. hapus buku, restrukturisasi, atau perubahan kebijakan). Hasil bergantung pada rentang dan sektor terpilih;
semua angka di atas dapat diulang di dashboard dengan filter yang tertera dan dicocokkan di tabel audit.</p>
<h2>5. Reproduksi dan referensi</h2>
<p class="small">Klon repositori → <span class="tok">pip install -r requirements-dev.txt</span> →
<span class="tok">python scripts/build_data.py</span> (unduh dan bangun snapshot) →
<span class="tok">python -m pytest</span> → <span class="tok">python app.py</span> →
<span class="tok">python scripts/build_report.py</span>. Nilai presisi penuh temuan:
<span class="tok">reports/temuan_presisi_penuh.json</span> (snapshot {M['snapshot_hash'][:16]}…). Laporan dibuat {today} WIB.</p>
<ol class="refs">
""" + "".join(
        f"<li>Otoritas Jasa Keuangan. <i>Statistik Perbankan Indonesia, {e(r.edition)}</i>, Tabel 3.1.a"
        f"{' (PDF hlm. ' + str(int(r.pdf_page)) + ')' if r.pdf_page == r.pdf_page and r.pdf_page else ''}. "
        f"<a href=\"{e(r.page_url)}\">{e(r.page_url)}</a>. Diakses {e(r.accessed_at[:10])}.</li>"
        for r in src.itertuples()) + """
<li>Plotly Technologies Inc. <i>Dash</i> dan <i>Plotly Graph Objects</i> (Python). https://dash.plotly.com</li>
</ol>
"""
    pages = [page(1, p1), page(2, p2), page(3, p3), page(4, p3b), page(5, p4), page(6, p5)]
    doc = f"<!DOCTYPE html><html lang='id'><head><meta charset='utf-8'><title>Laporan Teknis Atlas Kredit Indonesia</title><style>{CSS}</style></head><body>{''.join(pages)}</body></html>"
    doc = doc.replace("__TOTAL__", str(len(pages)))
    (BUILD / "laporan.html").write_text(doc)

    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome")
        pg = b.new_page()
        pg.goto((BUILD / "laporan.html").as_uri(), wait_until="load")
        # cek luapan konten per halaman
        overflow = pg.evaluate("""() => [...document.querySelectorAll('.page')].map((p,i) => {
            const fol = p.querySelector('.folio').getBoundingClientRect().top;
            let maxb = 0; p.querySelectorAll(':scope > *:not(.folio)').forEach(c => {
              maxb = Math.max(maxb, c.getBoundingClientRect().bottom); });
            return {page: i+1, gap_px: Math.round(fol - maxb)}; })""")
        pg.pdf(path=str(PDF), format="A4", print_background=True, prefer_css_page_size=True)
        b.close()
    print(json.dumps(overflow))
    return overflow


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-url", default="https://atlas-kredit-indonesia.vercel.app")
    ap.add_argument("--repo-url", default="https://github.com/KingTezet/atlas-kredit-indonesia")
    ap.add_argument("--shot-url", default=None, help="URL untuk screenshot (default: --app-url)")
    a = ap.parse_args()
    ov = build(a.app_url.rstrip("/"), a.repo_url.rstrip("/"), a.shot_url)
    from pypdf import PdfReader
    n = len(PdfReader(str(PDF)).pages)
    print(f"{PDF} · {n} halaman")
    bad = [o for o in ov if o["gap_px"] < 0]
    if bad or n > 6:
        sys.exit(f"tata letak meluap: {bad}, halaman {n}")
