"""ETL: arsip OJK -> validasi -> data/atlas.sqlite + data/manifest.json.

Jalankan:  python scripts/build_data.py            (unduh bila belum ada)
           python scripts/build_data.py --offline  (pakai data/raw saja)
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import sqlite3
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import openpyxl  # noqa: E402

from atlas.etl import parse_table_31a  # noqa: E402
from atlas.sectors import SECTORS  # noqa: E402

RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "atlas.sqlite"
MANIFEST = ROOT / "data" / "manifest.json"
PANEL_START, PANEL_END = "2022-01", "2024-12"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131 Safari/537.36")
BASE = "https://ojk.go.id/id/kanal/perbankan/data-dan-statistik/statistik-perbankan-indonesia"

# Urutan = prioritas naik; edisi paling mutakhir menang untuk bulan tumpang tindih.
SOURCES = [
    {
        "source_id": "SPI-2021-12", "edition": "Desember 2021", "rank": 1,
        "role": "pembanding YoY 2021 (di luar panel)",
        "page_url": f"{BASE}/Pages/Statistik-Perbankan-Indonesia---Desember-2021.aspx",
        "attachment_url": f"{BASE}/Documents/Pages/Statistik-Perbankan-Indonesia---Desember-2021/STATISTIK%20PERBANKAN%20INDONESIA%20-%20DESEMBER%202021.xlsx",
        "raw": "spi2021.xlsx", "pdf_page": None,
    },
    {
        "source_id": "SPI-2022-12", "edition": "Desember 2022", "rank": 2,
        "role": "observasi Jan–Des 2022",
        "page_url": f"{BASE}/Pages/Statistik-Perbankan-Indonesia---Desember-2022.aspx",
        "attachment_url": f"{BASE}/Documents/Pages/Statistik-Perbankan-Indonesia---Desember-2022/STATISTIK%20PERBANKAN%20INDONESIA%20-%20DESEMBER%202022.zip",
        "raw": "spi2022.zip", "pdf_page": 124,
    },
    {
        "source_id": "SPI-2023-12", "edition": "Desember 2023", "rank": 3,
        "role": "observasi Jan–Des 2023; revisi Des 2022",
        "page_url": f"{BASE}/Pages/Statistik-Perbankan-Indonesia---Desember-2023.aspx",
        "attachment_url": f"{BASE}/Documents/Pages/Statistik-Perbankan-Indonesia---Desember-2023/STATISTIK%20PERBANKAN%20INDONESIA%20-%20DESEMBER%202023.zip",
        "raw": "spi2023.zip", "pdf_page": 124,
    },
    {
        "source_id": "SPI-2024-12", "edition": "Desember 2024", "rank": 4,
        "role": "observasi Jan–Des 2024; revisi Des 2023",
        "page_url": f"{BASE}/Pages/Statistik-Perbankan-Indonesia---Desember-2024.aspx",
        "attachment_url": f"{BASE}/Documents/Pages/Statistik-Perbankan-Indonesia---Desember-2024/STATISTIK%20PERBANKAN%20INDONESIA%20-Desember%202024.xlsx",
        "raw": "spi2024.xlsx", "pdf_page": 124,
    },
]


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def fetch(src: dict, offline: bool) -> tuple[bytes, str]:
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / src["raw"]
    log_path = RAW / "_download.json"
    log = json.loads(log_path.read_text()) if log_path.exists() else {}
    if not path.exists():
        if offline:
            raise SystemExit(f"{path} tidak ada dan --offline dipakai")
        req = urllib.request.Request(src["attachment_url"], headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        path.write_bytes(data)
        log[src["raw"]] = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
        log_path.write_text(json.dumps(log, indent=2))
    accessed = log.get(src["raw"]) or dt.datetime.fromtimestamp(
        path.stat().st_mtime, dt.timezone.utc).replace(microsecond=0).isoformat()
    return path.read_bytes(), accessed


def open_workbook(raw: bytes, name: str):
    inner = None
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            xl = [n for n in z.namelist() if n.lower().endswith(".xlsx")]
            if len(xl) != 1:
                raise ValueError(f"ZIP {name} berisi {len(xl)} xlsx")
            inner = xl[0]
            raw = z.read(inner)
    if raw[:2] != b"PK":
        raise ValueError(f"{name} bukan berkas XLSX yang sah")
    return openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True), inner


def find_sheet(wb) -> str:
    for n in wb.sheetnames:
        if "3.1.a" in n and "Kredit LU" in n and "Lok" not in n:
            return n
    raise ValueError("sheet Kredit LU_3.1.a tidak ditemukan")


def build(offline: bool = False) -> dict:
    parsed = []
    sources_rows = []
    for src in SOURCES:
        raw, accessed = fetch(src, offline)
        wb, inner = open_workbook(raw, src["raw"])
        sheet = find_sheet(wb)
        rows = list(wb[sheet].iter_rows(values_only=True))
        res = parse_table_31a(rows, sheet)
        parsed.append((src, res))
        sources_rows.append({
            "source_id": src["source_id"], "publisher": "Otoritas Jasa Keuangan (OJK)",
            "edition": src["edition"], "role": src["role"],
            "page_url": src["page_url"], "attachment_url": src["attachment_url"],
            "inner_file": inner, "sheet": sheet, "table_title": res["title"],
            "accessed_at": accessed, "sha256": sha256(raw), "unit": res["unit"],
            "months": f"{res['months'][0]}..{res['months'][-1]}",
            "revision_note": "; ".join(res["footnotes"]) or None,
            "skipped_annual_columns": ", ".join(res["skipped_annual_columns"]),
            "pdf_page": src["pdf_page"],
        })

    # Kumpulkan semua observasi; edisi berperingkat tertinggi menang.
    all_obs = {}
    revisions = []
    for src, res in sorted(parsed, key=lambda p: p[0]["rank"]):
        for o in res["observations"]:
            key = (o.month, o.scope, o.code)
            revisions.append((o.month, o.scope, o.code, src["source_id"], o.credit, o.npl,
                              o.cell_credit, o.cell_npl, ",".join(o.notes) or None))
            all_obs[key] = (src["source_id"], o)

    # Validasi nama sektor konsisten lintas edisi (alias dicatat)
    aliases: dict[str, set] = {}
    for (_, scope, code), (_, o) in all_obs.items():
        if scope == "lapangan_usaha":
            aliases.setdefault(code, set()).add(o.name_source)
    missing_codes = set(SECTORS) - set(aliases)
    if missing_codes:
        raise SystemExit(f"sektor hilang: {missing_codes}")

    panel_months = sorted({m for (m, s, _) in all_obs if PANEL_START <= m <= PANEL_END})
    issues = []
    # sektor tidak aktif: saldo nol/hilang di seluruh panel
    inactive = []
    for code in SECTORS:
        vals = [all_obs.get((m, "lapangan_usaha", code)) for m in panel_months]
        if all(v is None or not v[1].credit for v in vals):
            inactive.append(code)

    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    con.executescript("""
    CREATE TABLE source(
      source_id TEXT PRIMARY KEY, publisher TEXT, edition TEXT, role TEXT,
      page_url TEXT, attachment_url TEXT, inner_file TEXT, sheet TEXT,
      table_title TEXT, accessed_at TEXT, sha256 TEXT, unit TEXT, months TEXT,
      revision_note TEXT, skipped_annual_columns TEXT, pdf_page INTEGER);
    CREATE TABLE sector(
      sector_id TEXT PRIMARY KEY, code TEXT, name_id TEXT, short_name TEXT,
      name_source TEXT, aliases TEXT, sort_order INTEGER, scope TEXT, in_selection INTEGER, note TEXT);
    CREATE TABLE exposure(
      month TEXT, sector_id TEXT, credit REAL, npl REAL, source_id TEXT,
      cell_credit TEXT, cell_npl TEXT, notes TEXT, in_panel INTEGER,
      PRIMARY KEY(month, sector_id));
    CREATE TABLE observation_trail(
      month TEXT, scope TEXT, code TEXT, source_id TEXT, credit REAL, npl REAL,
      cell_credit TEXT, cell_npl TEXT, notes TEXT);
    CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
    CREATE INDEX ix_exposure_sector ON exposure(sector_id, month);
    CREATE INDEX ix_exposure_month ON exposure(month);
    """)
    con.executemany("INSERT INTO source VALUES (:source_id,:publisher,:edition,:role,:page_url,"
                    ":attachment_url,:inner_file,:sheet,:table_title,:accessed_at,:sha256,:unit,"
                    ":months,:revision_note,:skipped_annual_columns,:pdf_page)", sources_rows)
    for code, (name, short) in SECTORS.items():
        al = sorted(aliases[code])
        note = None
        sel = 1
        if code in inactive:
            sel = 0
            note = "Saldo nol pada seluruh panel 2022–2024; rasio tidak terdefinisi, dikeluarkan dari pilihan."
        con.execute("INSERT INTO sector VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (f"LU{int(code):02d}", code, name, short, al[-1], " | ".join(al), int(code),
                     "lapangan_usaha", sel, note))
    blu = sorted({(c, o.name_source) for (m, s, c), (_, o) in all_obs.items() if s == "bukan_lapangan_usaha"})
    for i, (c, nm) in enumerate(dict(blu).items(), 1):
        con.execute("INSERT INTO sector VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (c, None, nm.split(" / ")[0], nm.split(" / ")[0], nm, nm, 100 + i,
                     "bukan_lapangan_usaha", 0, "Di luar cakupan dan penyebut dashboard."))

    rows = []
    for (m, scope, code), (sid, o) in sorted(all_obs.items()):
        sector_id = f"LU{int(code):02d}" if scope == "lapangan_usaha" else code
        # data kualitas
        if o.credit is not None and o.npl is not None and not (0 <= o.npl <= o.credit):
            if o.credit > 0 or o.npl > 0:
                issues.append(f"{m} {sector_id}: NPL {o.npl} di luar 0..kredit {o.credit}")
        rows.append((m, sector_id, o.credit, o.npl, sid, o.cell_credit, o.cell_npl,
                     ",".join(o.notes) or None, int(PANEL_START <= m <= PANEL_END)))
    con.executemany("INSERT INTO exposure VALUES (?,?,?,?,?,?,?,?,?)", rows)
    con.executemany("INSERT INTO observation_trail VALUES (?,?,?,?,?,?,?,?,?)", revisions)

    # Rekonsiliasi revisi (observasi sama dari dua edisi)
    rev = con.execute("""
      SELECT a.month, a.code, a.source_id, b.source_id, a.credit, b.credit, a.npl, b.npl
      FROM observation_trail a JOIN observation_trail b
        ON a.month=b.month AND a.code=b.code AND a.scope=b.scope AND a.source_id<b.source_id
      WHERE a.scope='lapangan_usaha'""").fetchall()
    revised = [r for r in rev if abs((r[4] or 0) - (r[5] or 0)) > 1e-6 or abs((r[6] or 0) - (r[7] or 0)) > 1e-6]

    # Cakupan panel
    sel_ids = [f"LU{int(c):02d}" for c in SECTORS if c not in inactive]
    missing = con.execute(f"""
      SELECT month, sector_id FROM exposure
      WHERE in_panel=1 AND sector_id IN ({','.join('?' * len(sel_ids))})
        AND (credit IS NULL OR npl IS NULL)""", sel_ids).fetchall()
    n_panel = con.execute(f"""SELECT COUNT(*) FROM exposure WHERE in_panel=1
        AND sector_id IN ({','.join('?' * len(sel_ids))})""", sel_ids).fetchone()[0]
    dup = con.execute("SELECT COUNT(*) FROM (SELECT month, sector_id, COUNT(*) c FROM exposure GROUP BY 1,2 HAVING c>1)").fetchone()[0]
    if dup:
        raise SystemExit("kunci (month, sector_id) tidak unik")
    if issues:
        raise SystemExit("cek kualitas gagal:\n" + "\n".join(issues))

    # Uji angka acuan §5 PRD
    bench = {r[0]: (r[1], r[2]) for r in con.execute(
        "SELECT month, credit, npl FROM exposure WHERE sector_id='LU01' AND month IN ('2023-12','2024-12')")}
    assert round(bench["2023-12"][0]) == 497658 and round(bench["2023-12"][1]) == 9271, bench
    assert round(bench["2024-12"][0]) == 523784 and round(bench["2024-12"][1]) == 10180, bench

    # Hash isi logis (tanpa waktu akses) untuk keterlacakan laporan
    h = hashlib.sha256()
    for r in con.execute("SELECT month, sector_id, credit, npl, source_id FROM exposure ORDER BY 1,2"):
        h.update(repr(r).encode())
    for r in con.execute("SELECT source_id, sha256 FROM source ORDER BY 1"):
        h.update(repr(r).encode())
    snapshot_hash = h.hexdigest()
    meta = {
        "panel_start": PANEL_START, "panel_end": PANEL_END,
        "panel_months": str(len(panel_months)),
        "first_month": panel_months[0], "last_month": panel_months[-1],
        "selectable_sectors": str(len(sel_ids)),
        "panel_rows": str(n_panel), "missing_rows": str(len(missing)),
        "snapshot_hash": snapshot_hash,
        "inactive_sectors": ",".join(f"LU{int(c):02d}" for c in inactive),
        "revised_overlaps": str(len(revised)),
        "overlaps_checked": str(len(rev)),
        "unit": "Miliar Rp",
    }
    con.executemany("INSERT INTO meta VALUES (?,?)", list(meta.items()))
    con.commit()
    con.execute("VACUUM")
    con.close()

    manifest = {
        "snapshot": "data/atlas.sqlite", "snapshot_hash": snapshot_hash,
        "meta": meta, "sources": sources_rows,
        "missing_cells": [f"{m} {s}" for m, s in missing],
        "revisions": [
            {"month": r[0], "code": r[1], "old": r[2], "new": r[3],
             "credit_old": r[4], "credit_new": r[5], "npl_old": r[6], "npl_new": r[7]}
            for r in revised],
        "notes": [
            "Hanya kolom berlabel bulan yang dibaca; kolom tahunan dilewati.",
            "Bulan tumpang tindih memakai edisi paling mutakhir; jejak di tabel observation_trail.",
            "Tanda '*)' pada sumber (mis. 'Mar *)' edisi 2024, '12*)' edisi 2022) dicatat di kolom notes; tabel tidak memuat legendanya.",
        ],
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    return manifest


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    m = build(a.offline)
    print(json.dumps(m["meta"], indent=2))
    print("revisi:", len(m["revisions"]), "sel hilang:", len(m["missing_cells"]))
