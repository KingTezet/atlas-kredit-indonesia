import math

import pytest

from atlas import fmt
from atlas.etl import normalize_number, parse_month_label, parse_table_31a
from atlas.metrics import Panel, add_months, decompose_frame


# ---------- normalisasi angka & parser ----------
@pytest.mark.parametrize("cell,value,note", [
    (523783.734544673, 523783.734544673, None),
    ("523.784", 523784.0, None),
    ("1.234,56", 1234.56, None),
    ("12*)", 12.0, "*)"),
    ("-", None, "-"),
    (None, None, None),
    (0, 0.0, None),
])
def test_normalize_number(cell, value, note):
    n = normalize_number(cell)
    assert n.value == value and n.note == note


def test_normalize_rejects_text():
    with pytest.raises(ValueError):
        normalize_number("abc")


def test_month_label():
    assert parse_month_label("Mar *)") == (3, "*)")
    assert parse_month_label("Agt") == (8, None)
    assert parse_month_label(None) == (None, None)


def _sheet():
    title = "Tabel 3.1.a.\nKredit/Pembiayaan ... \nMiliar Rp (Billion Rp) "
    return [
        (title,),
        ("Keterangan / Items", None, "2020", 2023, 2024, None, None),
        (None, None, None, "Des", "Jan", "Feb", None),
        ("Penerima Kredit/Pembiayaan Lapangan Usaha / Loans",),
        ("1.", "Pertanian / Agri", 1.0, 497658.389345451, 495430.7, 496076.4),
        (None, "    NPL/NPF", 0.1, 9270.588659361, 10005.0, "-"),
        ("Penerima Kredit/Pembiayaan Bukan Lapangan Usaha / Non",),
        ("-", "Rumah / Home", 5.0, 10.0, 11.0, 12.0),
        (None, "    NPL/NPF", 1.0, 1.0, 1.0, 1.0),
        ("r) Angka-angka diperbaiki", None, None, None, 99.0),
        ("Tabel 3.2.a. lain",),
    ]


def test_parse_table_headers_and_rows():
    r = parse_table_31a(_sheet(), "S")
    assert r["months"] == ["2023-12", "2024-01", "2024-02"]  # kolom tahunan 2020 dilewati
    assert r["skipped_annual_columns"] == ["C:2020"]
    lu = [o for o in r["observations"] if o.scope == "lapangan_usaha"]
    assert len(lu) == 3
    dec = next(o for o in lu if o.month == "2023-12")
    assert round(dec.credit) == 497658 and round(dec.npl) == 9271
    assert dec.cell_credit == "S!D5" and dec.cell_npl == "S!D6"
    feb = next(o for o in lu if o.month == "2024-02")
    assert feb.npl is None  # strip -> hilang, bukan nol
    blu = [o for o in r["observations"] if o.scope == "bukan_lapangan_usaha"]
    assert {o.code for o in blu} == {"BLU1"}
    assert r["footnotes"] == ["r) Angka-angka diperbaiki"]


# ---------- agregasi ----------
def _panel(data, sectors):
    c = {(m, s): v[0] for (m, s), v in data.items()}
    b = {(m, s): v[1] for (m, s), v in data.items()}
    return Panel(c, b, sectors, names={s: s for s in sectors}, short={s: s for s in sectors},
                 panel_start="2023-01", panel_end="2024-12")


def test_weighted_ratio_differs_from_simple_mean():
    p = _panel({("2024-12", "A"): (900, 9), ("2024-12", "B"): (100, 10)}, ["A", "B"])
    r = p.aggregate(["A", "B"], "2024-12")["R"].value
    assert math.isclose(r, 1.9)  # 19/1000
    assert not math.isclose(r, (1 + 10) / 2)


def test_zero_denominator_and_missing():
    p = _panel({("2024-12", "A"): (0, 0), ("2024-12", "B"): (None, None)}, ["A", "B"])
    assert p.aggregate(["A"], "2024-12")["R"].value is None
    assert "pembagi nol" in p.aggregate(["A"], "2024-12")["R"].reason
    agg = p.aggregate(["A", "B"], "2024-12")["C"]
    assert agg.value is None and "tidak ada" in agg.reason  # hilang tidak dianggap nol
    assert p.aggregate([], "2024-12")["C"].value is None


def test_yoy_across_year_boundary_and_outside_range():
    assert add_months("2024-01", -12) == "2023-01"
    assert add_months("2024-01", -1) == "2023-12"
    data = {("2023-01", "A"): (100, 1), ("2024-01", "A"): (110, 3)}
    p = _panel(data, ["A"])
    assert math.isclose(p.yoy_growth(["A"], "2024-01").value, 10.0)
    assert math.isclose(p.ratio_change_yoy(["A"], "2024-01").value, 3 / 110 * 100 - 1)
    miss = p.yoy_growth(["A"], "2023-01")
    assert miss.value is None and "2022-01" in miss.reason


def test_ranking_ties_use_name():
    p = _panel({("2024-12", "Beta"): (100, 5), ("2024-12", "Alfa"): (200, 10)}, ["Beta", "Alfa"])
    t = p.ranking(["Beta", "Alfa"], "2024-12", "ratio")
    assert list(t["sector_id"]) == ["Alfa", "Beta"]


# ---------- dekomposisi ----------
def test_decomposition_pure_composition():
    # bobot 80/20 -> 20/80, rasio tetap 2% / 8%
    d = decompose_frame([80, 20], [1.6, 1.6], [20, 80], [0.4, 6.4])
    assert math.isclose(d["R0"], 3.2) and math.isclose(d["R1"], 6.8)
    assert abs(d["within"]) < 1e-12
    assert math.isclose(d["mix"], 3.6)
    assert abs(d["residual"]) < 1e-6
    assert fmt.num(d["R0"]) == "3,20" and fmt.num(d["R1"]) == "6,80"
    assert fmt.num(d["within"], 2, True) == "±0,00" or fmt.num(d["within"]) == "0,00"
    assert fmt.pp(d["mix"]) == "+3,60 poin persentase"


def test_decomposition_identity_random():
    import random
    rnd = random.Random(7)
    for _ in range(50):
        n = rnd.randint(2, 8)
        C0 = [rnd.uniform(1, 1000) for _ in range(n)]
        C1 = [rnd.uniform(1, 1000) for _ in range(n)]
        B0 = [c * rnd.uniform(0, .1) for c in C0]
        B1 = [c * rnd.uniform(0, .1) for c in C1]
        d = decompose_frame(C0, B0, C1, B1)
        assert abs(d["delta"] - d["within"] - d["mix"]) < 1e-6


def test_decomposition_identical_months_and_undefined():
    d = decompose_frame([10, 20], [1, 2], [10, 20], [1, 2])
    assert d["within"] == 0 and d["mix"] == 0
    bad = decompose_frame([10, 0], [1, 0], [10, 5], [1, 1])
    assert bad["ok"] is False and "S1" in bad["reason"]


# ---------- skenario OJK §5 PRD pada snapshot ----------
def test_ojk_benchmark_from_snapshot():
    from atlas.data import panel
    p = panel()
    s = ["LU01"]
    a23, a24 = p.aggregate(s, "2023-12"), p.aggregate(s, "2024-12")
    assert round(a23["C"].value) == 497658 and round(a23["B"].value) == 9271
    assert round(a24["C"].value) == 523784 and round(a24["B"].value) == 10180
    assert fmt.pct(a24["R"].value) == "1,94%"
    assert fmt.pct(p.yoy_growth(s, "2024-12").value) == "5,25%"
    assert fmt.pp(p.ratio_change_yoy(s, "2024-12").value) == "+0,08 poin persentase"
    d = p.decompose(s, "2023-12", "2024-12")
    assert fmt.num(d["mix"]) == "0,00"


def test_snapshot_complete_panel():
    from atlas.data import meta, panel
    m = meta()
    assert m["panel_months"] == "36" and m["missing_rows"] == "0"
    p = panel()
    assert len(p.sectors) == 17
    for s in p.sectors:
        for mo in p.months:
            c, b = p.credit[(mo, s)], p.npl[(mo, s)]
            assert 0 <= b <= c


def test_format_indonesia():
    assert fmt.num(1234.567) == "1.234,57"
    assert fmt.num(-0.5, 2) == "−0,50"
    assert fmt.triliun(523783.73) == "Rp523,78 triliun"
    assert fmt.month_long("2024-03") == "Maret 2024"
