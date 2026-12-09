"""Parser Tabel 3.1.a Statistik Perbankan Indonesia (OJK).

Fungsi di sini murni (tanpa jaringan) agar dapat diuji. Pengunduhan dan
penulisan SQLite ada di scripts/build_data.py.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from openpyxl.utils import get_column_letter

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "mei": 5, "may": 5, "jun": 6,
    "jul": 7, "agt": 8, "agu": 8, "aug": 8, "sep": 9, "okt": 10, "oct": 10,
    "nov": 11, "des": 12, "dec": 12,
}

TABLE_TITLE = "Tabel 3.1.a"
SECTION_LU = "Penerima Kredit/Pembiayaan Lapangan Usaha"
SECTION_BLU = "Penerima Kredit/Pembiayaan Bukan Lapangan Usaha"


@dataclass
class Number:
    value: float | None
    note: str | None = None  # tanda catatan sumber, mis. "*)"


def normalize_number(cell) -> Number:
    """Ubah isi sel menjadi angka tanpa mengubah presisi sumber.

    - int/float dipertahankan apa adanya.
    - teks format Indonesia "1.234,5" -> 1234.5; "523.784" -> 523784.
    - "12*)" -> 12 dengan catatan "*)".
    - "-", "", None -> nilai hilang (None), bukan nol.
    """
    if cell is None:
        return Number(None)
    if isinstance(cell, bool):
        raise ValueError("nilai boolean tidak sah")
    if isinstance(cell, (int, float)):
        return Number(float(cell))
    s = str(cell).strip()
    if s in {"", "-", "–", "—", "n.a.", "na"}:
        return Number(None, s or None)
    m = re.match(r"^(-?[\d.\s]*\d(?:,\d+)?)\s*(\S*\))?\s*$", s)
    if not m:
        raise ValueError(f"angka tidak dikenali: {s!r}")
    num, note = m.group(1), m.group(2)
    num = num.replace(" ", "")
    if "," in num:
        num = num.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", num):
        num = num.replace(".", "")
    return Number(float(num), note)


def parse_month_label(label) -> tuple[int | None, str | None]:
    if label is None:
        return None, None
    s = str(label).strip()
    m = re.match(r"^([A-Za-z]{3})\w*\s*(\S*\))?", s)
    if not m:
        return None, None
    month = MONTHS.get(m.group(1).lower())
    return month, (m.group(2) or None)


@dataclass
class Row:
    kind: str  # "credit" / "npl"
    scope: str  # "lapangan_usaha" / "bukan_lapangan_usaha"
    code: str | None
    name: str
    excel_row: int


@dataclass
class Observation:
    month: str  # YYYY-MM
    scope: str
    code: str
    name_source: str
    credit: float | None
    npl: float | None
    cell_credit: str
    cell_npl: str
    notes: list[str] = field(default_factory=list)


def _year_of(cell) -> int | None:
    if cell is None:
        return None
    m = re.search(r"(19|20)\d{2}", str(cell))
    return int(m.group(0)) if m else None


def parse_table_31a(rows: list[tuple], sheet: str) -> dict:
    """Baca Tabel 3.1.a dari daftar baris (values_only) satu sheet.

    Mengembalikan dict berisi observasi bulanan eksplisit, kolom yang
    dilewati (kolom tahunan tanpa label bulan) dan catatan header.
    """
    start = None
    for i, r in enumerate(rows):
        if r and isinstance(r[0], str) and r[0].strip().startswith(TABLE_TITLE):
            start = i
            break
    if start is None:
        raise ValueError("Tabel 3.1.a tidak ditemukan")
    title = rows[start][0]
    unit = "Miliar Rp" if "Miliar Rp" in title else None
    if unit is None:
        raise ValueError("satuan Tabel 3.1.a tidak dikenali")

    year_row, month_row = rows[start + 1], rows[start + 2]
    width = max(len(year_row), len(month_row))
    columns: dict[int, dict] = {}
    skipped_annual: list[str] = []
    current_year = None
    for j in range(2, width):
        y = _year_of(year_row[j]) if j < len(year_row) else None
        if y is not None:
            current_year = y
        mlabel = month_row[j] if j < len(month_row) else None
        month, mnote = parse_month_label(mlabel)
        if month is None:
            if y is not None:
                skipped_annual.append(f"{get_column_letter(j + 1)}:{y}")
            continue
        if current_year is None:
            raise ValueError(f"kolom bulan tanpa tahun di {get_column_letter(j + 1)}")
        columns[j] = {"month": f"{current_year:04d}-{month:02d}", "note": mnote}

    # baris data
    labelled: list[Row] = []
    scope = None
    pending: Row | None = None
    end = len(rows)
    for i in range(start + 3, len(rows)):
        r = rows[i]
        c0 = str(r[0]).strip() if r and r[0] is not None else ""
        c1 = str(r[1]).strip() if len(r) > 1 and r[1] is not None else ""
        if c0.startswith("Tabel "):
            end = i
            break
        if c0.startswith(SECTION_LU):
            scope = "lapangan_usaha"; continue
        if c0.startswith(SECTION_BLU):
            scope = "bukan_lapangan_usaha"; continue
        if c1.startswith("NPL/NPF"):
            if pending is None:
                raise ValueError(f"baris NPL tanpa baris kredit pada baris {i + 1}")
            labelled.append(Row("npl", pending.scope, pending.code, pending.name, i + 1))
            pending = None
            continue
        if scope is None or re.match(r"^[a-z*]+\)", c0):
            continue
        if re.fullmatch(r"\d+\.", c0) and c1:
            pending = Row("credit", scope, c0.rstrip("."), c1, i + 1)
            labelled.append(pending)
        elif c0 == "-" and c1:
            pending = Row("credit", scope, None, c1, i + 1)
            labelled.append(pending)
        elif scope == "bukan_lapangan_usaha" and c0 and not c1 and any(
            isinstance(v, (int, float)) for v in r[2:]
        ):
            pending = Row("credit", scope, None, c0, i + 1)
            labelled.append(pending)

    obs: list[Observation] = []
    blu_idx = 0
    for k, row in enumerate(labelled):
        if row.kind != "credit":
            continue
        nrow = labelled[k + 1] if k + 1 < len(labelled) else None
        if nrow is None or nrow.kind != "npl":
            raise ValueError(f"baris NPL tidak ditemukan untuk {row.name}")
        code = row.code
        if code is None:
            blu_idx += 1
            code = f"BLU{blu_idx}"
        rc = rows[row.excel_row - 1]
        rn = rows[nrow.excel_row - 1]
        for j, col in columns.items():
            c = normalize_number(rc[j] if j < len(rc) else None)
            n = normalize_number(rn[j] if j < len(rn) else None)
            notes = [x for x in (col["note"], c.note, n.note) if x]
            letter = get_column_letter(j + 1)
            obs.append(Observation(
                month=col["month"], scope=row.scope, code=code, name_source=row.name,
                credit=c.value, npl=n.value,
                cell_credit=f"{sheet}!{letter}{row.excel_row}",
                cell_npl=f"{sheet}!{letter}{nrow.excel_row}",
                notes=notes,
            ))
    footnotes = []
    for i in range(start + 3, end):
        c0 = rows[i][0] if rows[i] else None
        if isinstance(c0, str) and re.match(r"^[a-z*]+\)", c0.strip()):
            footnotes.append(c0.strip())
    return {
        "title": " ".join(title.split()),
        "unit": unit,
        "months": sorted({c["month"] for c in columns.values()}),
        "skipped_annual_columns": skipped_annual,
        "footnotes": footnotes,
        "observations": obs,
    }
