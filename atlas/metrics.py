"""Satu implementasi rumus untuk dashboard, tabel audit, dan laporan PDF.

Satuan masukan: Rp miliar (presisi sumber). Rasio dalam persen,
perubahan rasio dalam poin persentase. Tidak ada pembulatan di sini.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import pandas as pd

METRICS = {
    "credit": "Saldo kredit/pembiayaan",
    "npl": "Saldo bermasalah",
    "ratio": "Rasio NPL/NPF",
}


def add_months(month: str, k: int) -> str:
    y, m = map(int, month.split("-"))
    t = y * 12 + (m - 1) + k
    return f"{t // 12:04d}-{t % 12 + 1:02d}"


def month_range(start: str, end: str) -> list[str]:
    out, m = [], start
    while m <= end:
        out.append(m)
        m = add_months(m, 1)
    return out


@dataclass
class Value:
    value: float | None
    reason: str | None = None

    @property
    def ok(self) -> bool:
        return self.value is not None


@dataclass
class Panel:
    credit: dict  # (month, sector_id) -> float|None
    npl: dict
    sectors: list[str]  # sektor yang bisa dipilih, urutan sumber
    names: dict = field(default_factory=dict)
    short: dict = field(default_factory=dict)
    panel_start: str = "2022-01"
    panel_end: str = "2024-12"

    @classmethod
    def from_frame(cls, df: pd.DataFrame, sectors: list[str], names=None, short=None,
                   panel_start="2022-01", panel_end="2024-12") -> "Panel":
        c, b = {}, {}
        for r in df.itertuples(index=False):
            c[(r.month, r.sector_id)] = None if pd.isna(r.credit) else float(r.credit)
            b[(r.month, r.sector_id)] = None if pd.isna(r.npl) else float(r.npl)
        return cls(c, b, list(sectors), names or {}, short or {}, panel_start, panel_end)

    @property
    def months(self) -> list[str]:
        return month_range(self.panel_start, self.panel_end)

    def normalize(self, sectors: Iterable[str] | None) -> list[str]:
        """Urutan deterministik; buang id yang tidak dikenal."""
        if sectors is None:
            return list(self.sectors)
        s = set(sectors)
        return [x for x in self.sectors if x in s]

    # ---------- agregat ----------
    def aggregate(self, sectors: list[str], month: str) -> dict:
        """C, B, R berbobot saldo. Tidak tersedia bila ada sektor tanpa data."""
        if not sectors:
            return {"C": Value(None, "tidak ada sektor dipilih"),
                    "B": Value(None, "tidak ada sektor dipilih"),
                    "R": Value(None, "tidak ada sektor dipilih")}
        missing = [s for s in sectors
                   if self.credit.get((month, s)) is None or self.npl.get((month, s)) is None]
        if missing:
            why = f"data {', '.join(self.short.get(s, s) for s in missing)} tidak ada untuk {month}"
            return {"C": Value(None, why), "B": Value(None, why), "R": Value(None, why)}
        C = sum(self.credit[(month, s)] for s in sectors)
        B = sum(self.npl[(month, s)] for s in sectors)
        R = Value(100 * B / C) if C > 0 else Value(None, "saldo kredit nol (pembagi nol)")
        return {"C": Value(C), "B": Value(B), "R": R}

    def metric(self, sectors: list[str], month: str, metric: str) -> Value:
        a = self.aggregate(sectors, month)
        return {"credit": a["C"], "npl": a["B"], "ratio": a["R"]}[metric]

    def series(self, sectors: list[str], start: str, end: str, metric: str) -> list[tuple[str, Value]]:
        return [(m, self.metric(sectors, m, metric)) for m in month_range(start, end)]

    def yoy_growth(self, sectors: list[str], month: str) -> Value:
        prev = add_months(month, -12)
        a1, a0 = self.aggregate(sectors, month), self.aggregate(sectors, prev)
        if not a1["C"].ok:
            return Value(None, a1["C"].reason)
        if not a0["C"].ok:
            return Value(None, f"pembanding {prev} tidak ada di snapshot")
        if a0["C"].value == 0:
            return Value(None, f"saldo {prev} nol (pembagi nol)")
        return Value(100 * (a1["C"].value / a0["C"].value - 1))

    def ratio_change_yoy(self, sectors: list[str], month: str) -> Value:
        prev = add_months(month, -12)
        r1, r0 = self.aggregate(sectors, month)["R"], self.aggregate(sectors, prev)["R"]
        if not r1.ok:
            return Value(None, r1.reason)
        if not r0.ok:
            return Value(None, f"rasio pembanding {prev} tidak tersedia: {r0.reason}")
        return Value(r1.value - r0.value)

    # ---------- per sektor ----------
    def sector_table(self, sectors: list[str], month: str) -> pd.DataFrame:
        rows = []
        for s in sectors:
            a = self.aggregate([s], month)
            rows.append({
                "sector_id": s, "name": self.names.get(s, s), "short": self.short.get(s, s),
                "credit": a["C"].value, "npl": a["B"].value, "ratio": a["R"].value,
                "growth_yoy": self.yoy_growth([s], month).value,
                "dratio_yoy": self.ratio_change_yoy([s], month).value,
                "order": self.sectors.index(s),
            })
        return pd.DataFrame(rows)

    def ranking(self, sectors: list[str], month: str, metric: str) -> pd.DataFrame:
        """Urut besar→kecil; seri diputus nama sektor (deterministik)."""
        t = self.sector_table(sectors, month)
        if t.empty:
            return t
        t = t[t[metric].notna()].copy()
        t = t.sort_values([metric, "name"], ascending=[False, True], kind="mergesort")
        t["rank"] = range(1, len(t) + 1)
        return t.reset_index(drop=True)

    def heatmap(self, sectors: list[str], start: str, end: str) -> pd.DataFrame:
        months = month_range(start, end)
        data = {}
        for s in sectors:
            data[s] = [self.aggregate([s], m)["R"].value for m in months]
        return pd.DataFrame(data, index=months).T  # sektor × bulan

    def peak(self, sectors: list[str], start: str, end: str) -> dict | None:
        """Sel rasio tertinggi; seri: bulan terawal lalu nama sektor."""
        best = []
        for s in sectors:
            for m in month_range(start, end):
                r = self.aggregate([s], m)["R"].value
                if r is not None:
                    best.append((r, s, m))
        if not best:
            return None
        top = max(b[0] for b in best)
        ties = sorted([b for b in best if b[0] == top], key=lambda b: (b[2], self.names.get(b[1], b[1])))
        return {"ratio": top, "sector_id": ties[0][1], "month": ties[0][2], "ties": len(ties)}

    # ---------- dekomposisi G5 ----------
    def decompose(self, sectors: list[str], m0: str, m1: str) -> dict:
        if not sectors:
            return {"ok": False, "reason": "tidak ada sektor dipilih"}
        bad = []
        for s in sectors:
            for m in (m0, m1):
                c, b = self.credit.get((m, s)), self.npl.get((m, s))
                if c is None or b is None or c <= 0:
                    bad.append(f"{self.short.get(s, s)} ({m})")
        if bad:
            return {"ok": False, "reason": "rasio tidak terdefinisi untuk " + ", ".join(bad)}
        C0 = sum(self.credit[(m0, s)] for s in sectors)
        C1 = sum(self.credit[(m1, s)] for s in sectors)
        rows = []
        within = mix = 0.0
        for s in sectors:
            w0, w1 = self.credit[(m0, s)] / C0, self.credit[(m1, s)] / C1
            r0 = 100 * self.npl[(m0, s)] / self.credit[(m0, s)]
            r1 = 100 * self.npl[(m1, s)] / self.credit[(m1, s)]
            wi = (w0 + w1) / 2 * (r1 - r0)
            mx = (r0 + r1) / 2 * (w1 - w0)
            within += wi
            mix += mx
            rows.append({"sector_id": s, "name": self.names.get(s, s), "short": self.short.get(s, s),
                         "w0": 100 * w0, "w1": 100 * w1, "r0": r0, "r1": r1,
                         "within": wi, "mix": mx, "total": wi + mx})
        R0 = self.aggregate(sectors, m0)["R"].value
        R1 = self.aggregate(sectors, m1)["R"].value
        resid = (R1 - R0) - (within + mix)
        assert abs(resid) < 1e-6, f"identitas dekomposisi gagal: {resid}"
        return {"ok": True, "R0": R0, "R1": R1, "delta": R1 - R0, "within": within, "mix": mix,
                "residual": resid, "detail": pd.DataFrame(rows), "m0": m0, "m1": m1}


def decompose_frame(C0, B0, C1, B1) -> dict:
    """Bantu uji: dekomposisi dari daftar saldo sintetis."""
    n = len(C0)
    ids = [f"S{i}" for i in range(n)]
    c, b = {}, {}
    for i, s in enumerate(ids):
        c[("2000-01", s)], b[("2000-01", s)] = C0[i], B0[i]
        c[("2000-02", s)], b[("2000-02", s)] = C1[i], B1[i]
    p = Panel(c, b, ids, panel_start="2000-01", panel_end="2000-02")
    return p.decompose(ids, "2000-01", "2000-02")
