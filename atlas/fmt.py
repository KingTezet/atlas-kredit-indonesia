"""Format angka dan tanggal Indonesia. Dipakai UI dan laporan."""
from __future__ import annotations

import math

BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember"]
BLN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agt", "Sep", "Okt", "Nov", "Des"]
MINUS = "−"  # tanda minus tipografis


def num(x: float | None, d: int = 2, sign: bool = False) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "Tidak tersedia"
    s = f"{abs(x):,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if round(abs(x), d) == 0:
        return ("±" if sign else "") + s
    if x < 0:
        return MINUS + s
    return ("+" + s) if sign else s


def month_long(m: str) -> str:
    y, mm = m.split("-")
    return f"{BULAN[int(mm) - 1]} {y}"


def month_short(m: str) -> str:
    y, mm = m.split("-")
    return f"{BLN[int(mm) - 1]} {y}"


def triliun(miliar: float | None, d: int = 2) -> str:
    return "Tidak tersedia" if miliar is None else f"Rp{num(miliar / 1000, d)} triliun"


def pct(x: float | None, d: int = 2, sign: bool = False) -> str:
    return "Tidak tersedia" if x is None else f"{num(x, d, sign)}%"


def pp(x: float | None, d: int = 2, sign: bool = True) -> str:
    return "Tidak tersedia" if x is None else f"{num(x, d, sign)} poin persentase"


def pp_short(x: float | None, d: int = 2, sign: bool = True) -> str:
    return "Tidak tersedia" if x is None else f"{num(x, d, sign)} pp"


def direction(x: float | None, up="naik", down="turun", flat="tetap") -> str:
    if x is None:
        return "tidak dapat dibandingkan"
    if abs(x) < 1e-12:
        return flat
    return up if x > 0 else down
