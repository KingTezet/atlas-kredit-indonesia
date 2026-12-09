"""Lima grafik (G1–G5) beserta judul dan interpretasi dinamis.

Setiap fungsi mengembalikan dict: fig, title, text, unit, period.
Dipakai oleh callback Dash dan generator laporan PDF.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
import plotly.graph_objects as go

from . import fmt
from .metrics import METRICS, Panel, add_months, month_range
from .theme import (GREEN, GREEN_SOFT, HEAT_GRAYS, HEAT_TEXT, INK, INK_2, MID, RED, RULE, SURFACE, 
                    WHITE)

SOURCE_NOTE = "Sumber: OJK, Statistik Perbankan Indonesia, Tabel 3.1.a (Bank Umum)."


def selection_label(p: Panel, sectors: list[str]) -> str:
    if len(sectors) == len(p.sectors):
        return "seluruh lapangan usaha"
    if len(sectors) == 1:
        return p.short.get(sectors[0], sectors[0])
    return f"{len(sectors)} lapangan usaha pilihan"


def unit_of(metric: str) -> str:
    return "%" if metric == "ratio" else "Rp triliun"


def fmt_metric(metric: str, v: float | None, d: int = 2) -> str:
    if v is None:
        return "Tidak tersedia"
    return fmt.pct(v, d) if metric == "ratio" else fmt.triliun(v, d)


def fmt_delta(metric: str, v: float | None) -> str:
    if v is None:
        return "Tidak tersedia"
    return fmt.pp(v) if metric == "ratio" else f"{fmt.num(v / 1000, 2, sign=True)} triliun rupiah"


def _scale(metric: str, v):
    if v is None:
        return None
    return v if metric == "ratio" else v / 1000


def _transition(reduce_motion: bool) -> dict:
    # Transisi data Plotly dimatikan: morph garis/waterfall/heatmap antar jumlah titik berbeda tampak patah.
    # Kehalusan diberikan CSS (fade 200 ms saat callback berjalan), lihat assets/style.css.
    return dict(duration=0)


def empty_fig(message: str, height: int = 280) -> go.Figure:
    f = go.Figure()
    f.update_layout(height=height, xaxis=dict(visible=False), yaxis=dict(visible=False),
                    annotations=[dict(text=message, x=0.5, y=0.5, xref="paper", yref="paper",
                                      showarrow=False, font=dict(color=INK_2, size=13))])
    return f


# ------------------------------------------------------------------ G1
def g1_trend(p: Panel, sectors, start, end, metric, reduce_motion=False, height=300, compact=False) -> dict:
    sel = selection_label(p, sectors)
    unit = unit_of(metric)
    series = p.series(sectors, start, end, metric)
    xs = [fmt.month_short(m) for m, _ in series]
    ys = [_scale(metric, v.value) for _, v in series]
    period = f"{fmt.month_short(start)}–{fmt.month_short(end)}" if start != end else fmt.month_short(start)
    valid = [(m, v.value) for m, v in series if v.ok]
    gaps = [m for m, v in series if not v.ok]
    name = METRICS[metric]
    if not valid:
        return {"fig": empty_fig("Tidak ada data untuk filter ini"), "title": f"{name} tidak tersedia",
                "text": "Tidak ada bulan dengan data lengkap pada pilihan ini.", "unit": unit, "period": period}
    (m0, v0), (m1, v1) = valid[0], valid[-1]
    if start == end:
        title = f"{name} {sel} {fmt_metric(metric, v1)} pada {fmt.month_long(m1)}"
        text = (f"Rentang hanya satu bulan, jadi grafik menunjukkan posisi {fmt.month_long(m1)}. "
                f"Pilih bulan “Dari” yang lebih awal untuk melihat perubahan.")
    else:
        d = v1 - v0
        verb = fmt.direction(d)
        if verb == "tetap":
            title = f"{name} {sel} tetap {fmt_metric(metric, v1)} dari {fmt.month_short(m0)} hingga {fmt.month_short(m1)}"
        else:
            title = (f"{name} {sel} {verb} dari {fmt_metric(metric, v0)} "
                     f"menjadi {fmt_metric(metric, v1)}")
        hi = max(valid, key=lambda t: (t[1], t[0]))
        lo = min(valid, key=lambda t: (t[1], t[0]))
        text = (f"Awal {fmt.month_long(m0)}: {fmt_metric(metric, v0)}. Akhir {fmt.month_long(m1)}: "
                f"{fmt_metric(metric, v1)}. Selisih {fmt_delta(metric, d)}"
                + (f" ({fmt.pct(100 * (v1 / v0 - 1), 2, sign=True)})" if metric != "ratio" and v0 else "")
                + f". Tertinggi {fmt_metric(metric, hi[1])} ({fmt.month_short(hi[0])}), terendah "
                  f"{fmt_metric(metric, lo[1])} ({fmt.month_short(lo[0])}).")
    if gaps:
        text += f" Garis terputus pada {', '.join(fmt.month_short(g) for g in gaps)} karena data tidak lengkap."
    if metric == "ratio":
        text += " Rasio dihitung berbobot saldo: total saldo bermasalah dibagi total saldo kredit."

    hover = [fmt_metric(metric, v.value) for _, v in series]
    vals_ok = [y for y in ys if y is not None]
    lo, hi = min(vals_ok), max(vals_ok)
    pad = (hi - lo) * 0.12 or abs(hi) * 0.05 or 1
    y0 = 0 if metric != "ratio" else max(0, lo - pad * 2)
    fig = go.Figure(go.Scatter(
        x=xs, y=ys, mode="lines", connectgaps=False, fill="tozeroy",
        fillcolor="rgba(4,105,62,0.09)",  # fillgradient Plotly error saat transisi (e.classed)
        line=dict(color=GREEN, width=2.5, shape="spline", smoothing=0.5),
        customdata=hover, hovertemplate="%{x}<br><b>%{customdata}</b><extra></extra>",
        name=name))
    # titik akhir disorot (bulatan hijau bertepi putih, seperti titik aktif referensi)
    if ys[-1] is not None:
        fig.add_trace(go.Scatter(x=[xs[-1]], y=[ys[-1]], mode="markers", hoverinfo="skip",
                                 marker=dict(size=11, color=GREEN, line=dict(color="#FFFFFF", width=2.5))))
    ylab = "Rasio NPL/NPF (%)" if metric == "ratio" else f"{name} (Rp triliun)"
    n = len(xs)
    step = 1 if n <= 8 else 3 if n <= 24 else 6
    fig.update_layout(
        height=height, showlegend=False, transition=_transition(reduce_motion),
        hovermode="x",
        xaxis=dict(type="category", tickmode="array", tickvals=xs[::step], ticktext=xs[::step],
                   title=dict(text=None if compact else "Bulan (posisi akhir bulan)"),
                   showspikes=True, spikemode="across", spikesnap="data", spikecolor=GREEN,
                   spikethickness=1, spikedash="solid", fixedrange=True),
        yaxis=dict(title=dict(text=None if compact else ylab), range=[y0, hi + pad],
                   ticksuffix="%" if metric == "ratio" else " T", fixedrange=True, nticks=6),
        margin=dict(l=4, r=8, t=8, b=4),
    )
    return {"fig": fig, "title": title, "text": text, "unit": unit, "period": period}


# ------------------------------------------------------------------ G2
def g2_rank(p: Panel, sectors, end, metric, reduce_motion=False, top=8) -> dict:
    t = p.ranking(sectors, end, metric)
    unit = unit_of(metric)
    period = fmt.month_short(end)
    name = METRICS[metric]
    if t.empty:
        return {"fig": empty_fig("Tidak ada data"), "title": f"Peringkat {name.lower()} tidak tersedia",
                "text": "Tidak ada sektor dengan data pada bulan akhir.", "unit": unit, "period": period,
                "table": t}
    lead = t.iloc[0]
    if len(t) == 1:
        title = f"{lead['short']}: {name} {fmt_metric(metric, lead[metric])} pada {period}"
        text = "Hanya satu sektor dipilih, sehingga tidak ada peringkat."
    else:
        second = t.iloc[1]
        tie = math.isclose(lead[metric], second[metric], rel_tol=0, abs_tol=1e-12)
        if tie:
            title = f"{lead['short']} dan {second['short']} seri di posisi teratas {name} pada {period}"
        else:
            title = f"{lead['short']} memimpin peringkat {name} pada {period}: {fmt_metric(metric, lead[metric])}"
        text = (f"Posisi kedua {second['short']} ({fmt_metric(metric, second[metric])}) dari {len(t)} sektor. ")
        if metric == "ratio":
            text += (f"Sebagai konteks, saldo kredit {lead['short']} {fmt.triliun(lead['credit'])}; "
                     f"rasio tinggi pada saldo kecil berdampak kecil pada rasio agregat.")
        else:
            tot = t[metric].sum()
            text += f"{lead['short']} mewakili {fmt.pct(100 * lead[metric] / tot, 1)} dari total pilihan."
        if len(t) > top:
            text += f" Grafik menampilkan {top} teratas; tabel lengkap di bawah grafik."
    shown = t.head(top).iloc[::-1]
    vals = [_scale(metric, v) for v in shown[metric]]
    labels = [fmt_metric(metric, v).replace("Rp", "Rp ") for v in shown[metric]]
    if metric == "ratio":
        ctx = [f"Saldo kredit {fmt.triliun(c)}" for c in shown["credit"]]
    else:
        ctx = [f"Rasio {fmt.pct(r)}" for r in shown["ratio"]]
    fig = go.Figure(go.Bar(
        x=vals, y=list(shown["short"]), orientation="h",
        marker=dict(color=[GREEN_SOFT] * (len(vals) - 1) + [GREEN], cornerradius=6),
        text=labels, textposition="outside", cliponaxis=False, textfont=dict(size=12, color=INK),
        customdata=np.stack([labels, ctx], axis=-1),
        hovertemplate="%{y}<br><b>%{customdata[0]}</b><br>%{customdata[1]}<extra></extra>"))
    xmax = max(vals) if vals else 1
    fig.update_layout(
        height=max(220, 34 * len(shown) + 70), showlegend=False, bargap=0.35,
        transition=_transition(reduce_motion),
        xaxis=dict(title=dict(text=f"{name} ({unit})"), range=[0, xmax * 1.32], showgrid=True,
                   gridcolor="#EFEFEF", rangemode="tozero", fixedrange=True),
        yaxis=dict(showgrid=False, fixedrange=True, automargin=True, tickfont=dict(color=INK, size=12)),
        margin=dict(l=8, r=8, t=8, b=8))
    return {"fig": fig, "title": title, "text": text, "unit": unit, "period": period, "table": t}


# ------------------------------------------------------------------ G3
@lru_cache(maxsize=4)
def heat_breaks(p_id: int, values: tuple) -> list[float]:
    v = np.array(values)
    qs = np.percentile(v, [20, 40, 60, 80])
    br = []
    for q in qs:
        b = math.floor(q * 4 + 0.5) / 4
        if not br or b > br[-1]:  # ambang berulang digabung
            br.append(b)
    return br


def snapshot_breaks(p: Panel) -> list[float]:
    vals = tuple(r for s in p.sectors for m in p.months
                 if (r := p.aggregate([s], m)["R"].value) is not None)
    return heat_breaks(id(p), vals)


def class_labels(br: list[float]) -> list[str]:
    edges = [None] + br + [None]
    out = []
    for i in range(len(edges) - 1):
        lo, hi = edges[i], edges[i + 1]
        if lo is None:
            out.append(f"< {fmt.num(hi)}%")
        elif hi is None:
            out.append(f"≥ {fmt.num(lo)}%")
        else:
            out.append(f"{fmt.num(lo)}–<{fmt.num(hi)}%")
    return out


def classify(v, br):
    if v is None:
        return None
    return int(np.searchsorted(br, v, side="right"))


def g3_heatmap(p: Panel, sectors, start, end, reduce_motion=False) -> dict:
    period = f"{fmt.month_short(start)}–{fmt.month_short(end)}" if start != end else fmt.month_short(start)
    if not sectors:
        return {"fig": empty_fig("Tidak ada sektor"), "title": "Heatmap tidak tersedia", "text": "",
                "unit": "%", "period": period}
    hm = p.heatmap(sectors, start, end)
    br = snapshot_breaks(p)
    labels = class_labels(br)
    ncls = len(br) + 1
    grays = HEAT_GRAYS if ncls == 5 else [HEAT_GRAYS[round(i * 4 / (ncls - 1))] for i in range(ncls)]
    z = [[classify(v, br) for v in row] for row in hm.values]
    hover = [[fmt.pct(v) if v is not None else "Tidak tersedia" for v in row] for row in hm.values]
    cls = [[labels[c] if c is not None else "—" for c in row] for row in z]
    ys = [p.short.get(s, s) for s in hm.index]
    xs = [fmt.month_short(m) for m in hm.columns]
    scale = []
    for i, g in enumerate(grays):
        scale += [(i / ncls, g), ((i + 1) / ncls, g)]
    fig = go.Figure(go.Heatmap(
        z=z, x=xs, y=ys, zmin=-0.5, zmax=ncls - 0.5, colorscale=scale, xgap=1, ygap=1,
        customdata=np.dstack([hover, cls]),
        hovertemplate="%{y} · %{x}<br><b>%{customdata[0]}</b><br>Kelas %{customdata[1]}<extra></extra>",
        showscale=False))
    n = len(xs)
    step = 1 if n <= 12 else 2 if n <= 24 else 3
    fig.update_layout(
        height=max(200, 26 * len(ys) + 70), transition=_transition(True),
        xaxis=dict(side="top", tickmode="array", tickvals=xs[::step], ticktext=xs[::step], showgrid=False,
                   linecolor=WHITE, ticks="", fixedrange=True),
        yaxis=dict(autorange="reversed", showgrid=False, linecolor=WHITE, fixedrange=True, ticks=""),
        plot_bgcolor=WHITE, margin=dict(l=8, r=8, t=8, b=8))
    pk = p.peak(sectors, start, end)
    if pk is None:
        title, text = "Tidak ada rasio yang dapat dihitung", ""
    else:
        title = (f"Tekanan tertinggi: {p.short[pk['sector_id']]} {fmt.pct(pk['ratio'])} "
                 f"pada {fmt.month_long(pk['month'])}")
        text = (f"Sel tergelap menandai rasio NPL/NPF tertinggi dalam {len(ys)} sektor × {n} bulan. ")
        if pk["ties"] > 1:
            text += f"Terdapat {pk['ties']} sel seri; urutan memakai bulan terawal lalu nama sektor. "
        # sektor dengan rata-rata tertinggi
        mean = hm.mean(axis=1, skipna=True).sort_values(ascending=False)
        if len(mean) > 1:
            text += (f"Rata-rata bulanan tertinggi: {p.short[mean.index[0]]} ({fmt.pct(mean.iloc[0])}). ")
        text += ("Kelas abu-abu tetap untuk semua filter: batas kuantil 20/40/60/80 dari seluruh "
                 "sel sektor×bulan snapshot, dibulatkan ke 0,25.")
    return {"fig": fig, "title": title, "text": text, "unit": "%", "period": period,
            "classes": list(zip(grays, labels, HEAT_TEXT if ncls == 5 else [INK] * ncls))}


# ------------------------------------------------------------------ G4
def g4_scatter(p: Panel, sectors, end, reduce_motion=False) -> dict:
    prev = add_months(end, -12)
    period = f"{fmt.month_short(end)} dibanding {fmt.month_short(prev)}"
    t = p.sector_table(sectors, end)
    if t.empty:
        return {"fig": empty_fig("Tidak ada sektor"), "title": "Scatter tidak tersedia", "text": "",
                "unit": "", "period": period}
    ok = t[t.growth_yoy.notna() & t.dratio_yoy.notna()].copy()
    excluded = t[~t.index.isin(ok.index)]
    both = ok[(ok.growth_yoy > 0) & (ok.dratio_yoy > 0)].sort_values(["dratio_yoy", "name"], ascending=[False, True])
    m, n = len(ok), len(both)
    if m == 0:
        title = f"Pembanding {fmt.month_short(prev)} tidak tersedia"
        text = "Tidak ada sektor dengan pembanding 12 bulan sebelumnya."
    else:
        if m == 1:
            r = ok.iloc[0]
            title = (f"{r['short']}: kredit {fmt.pct(r.growth_yoy, 2, True)}, rasio "
                     f"{fmt.pp(r.dratio_yoy)} dalam setahun")
        else:
            title = f"Pertumbuhan kredit dan kenaikan rasio terjadi bersamaan di {n} dari {m} sektor"
        if n:
            ex = both.iloc[0]
            text = (f"Contoh: {ex['short']} tumbuh {fmt.pct(ex.growth_yoy, 2, True)} sementara rasionya "
                    f"{fmt.pp(ex.dratio_yoy)}. ")
        else:
            text = "Tidak ada sektor yang kreditnya tumbuh sekaligus rasionya naik. "
        grow_down = ok[(ok.growth_yoy > 0) & (ok.dratio_yoy < 0)]
        text += (f"{len(grow_down)} sektor tumbuh dengan rasio turun. X = pertumbuhan saldo kredit YoY (%), "
                 f"Y = perubahan rasio YoY dalam poin persentase (pp).")
        if len(excluded):
            text += f" {len(excluded)} sektor tanpa pembanding dikeluarkan."
    q1 = (ok.growth_yoy > 0) & (ok.dratio_yoy > 0)
    if n > 1:
        text += " Kuadran kanan atas: " + ", ".join(both["short"]) + "."
    # label langsung hanya untuk titik ekstrem agar tidak bertumpuk; sisanya lewat hover/tabel
    lab_idx = set(ok.index) if len(ok) <= 5 else set()
    if len(ok) > 5:
        for col in ("growth_yoy", "dratio_yoy"):
            lab_idx |= {ok[col].idxmax(), ok[col].idxmin()}
    fig = go.Figure()
    for flag, sym, col, nm in ((True, "square", RED, "Tumbuh & rasio naik"),
                               (False, "circle", GREEN, "Lainnya")):
        d = ok[q1 == flag]
        if d.empty:
            continue
        fig.add_trace(go.Scatter(
            x=d.growth_yoy, y=d.dratio_yoy, mode="markers+text", name=nm,
            marker=dict(symbol=sym, size=10, color=col, opacity=0.85, line=dict(width=1.5, color="#FFFFFF")),
            text=[r.short if i in lab_idx else "" for i, r in d.iterrows()],
            textposition="bottom center", textfont=dict(size=11, color=INK_2), cliponaxis=False,
            customdata=np.stack([d["name"], [fmt.pct(v, 2, True) for v in d.growth_yoy],
                                 [fmt.pp(v) for v in d.dratio_yoy],
                                 [fmt.triliun(v) for v in d.credit]], axis=-1),
            hovertemplate=("%{customdata[0]}<br>Pertumbuhan kredit YoY: <b>%{customdata[1]}</b><br>"
                           "Perubahan rasio YoY: <b>%{customdata[2]}</b><br>Saldo: %{customdata[3]}"
                           "<extra></extra>")))
    for axis in ("x", "y"):
        vals = ok.growth_yoy if axis == "x" else ok.dratio_yoy
        lo, hi = (min(0, vals.min()), max(0, vals.max())) if len(vals) else (-1, 1)
        pad = (hi - lo) * 0.12 or 1
        fig.update_layout(**{f"{axis}axis": dict(range=[lo - pad, hi + pad], zeroline=True, zerolinecolor=INK_2,
                                                 zerolinewidth=1, showgrid=True, gridcolor="#EFEFEF",
                                                 fixedrange=True)})
    fig.update_layout(
        height=340, transition=_transition(reduce_motion),
        xaxis_title=dict(text="Pertumbuhan kredit YoY (%)"),
        yaxis_title=dict(text="Perubahan rasio YoY (poin persentase)"),
        legend=dict(orientation="h", y=-0.22, x=0, yanchor="top"),
        margin=dict(l=8, r=16, t=16, b=8))
    fig.add_annotation(x=1, y=1, xref="paper", yref="paper", text="tumbuh, rasio naik", showarrow=False,
                       xanchor="right", yanchor="top", font=dict(size=11, color=INK_2))
    return {"fig": fig, "title": title, "text": text, "unit": "% dan poin persentase", "period": period,
            "count": (n, m)}


# ------------------------------------------------------------------ G5
def g5_waterfall(p: Panel, sectors, start, end, reduce_motion=False) -> dict:
    period = f"{fmt.month_short(start)} → {fmt.month_short(end)}"
    d = p.decompose(sectors, start, end)
    if not d["ok"]:
        return {"fig": empty_fig("Dekomposisi tidak tersedia"), "title": "Dekomposisi tidak tersedia",
                "text": f"Dekomposisi tidak tersedia: {d['reason']}.", "unit": "poin persentase",
                "period": period, "decomp": d}
    R0, R1, wi, mx, dl = d["R0"], d["R1"], d["within"], d["mix"], d["delta"]
    if start == end:
        title = f"Rentang satu bulan: rasio {fmt.pct(R1)}, kedua efek nol"
        text = "Pilih dua bulan berbeda untuk memisahkan efek dalam sektor dan efek komposisi."
    else:
        title = (f"Rasio {fmt.direction(dl)} {fmt.num(abs(dl))} poin persentase: dalam sektor "
                 f"{fmt.num(wi, 2, True)}, komposisi {fmt.num(mx, 2, True)}")
        text = (f"Rasio portofolio {fmt.pct(R0)} ({fmt.month_short(start)}) → {fmt.pct(R1)} "
                f"({fmt.month_short(end)}), perubahan {fmt.pp(dl)}. Perubahan rasio di dalam sektor "
                f"menyumbang {fmt.pp(wi)}; pergeseran porsi kredit antarsektor menyumbang {fmt.pp(mx)}. ")
        if len(sectors) == 1:
            text += "Dengan satu sektor, efek komposisi selalu nol. "
        elif wi * mx < 0:
            big, small = ("dalam sektor", "komposisi") if abs(wi) > abs(mx) else ("komposisi", "dalam sektor")
            text += f"Kedua komponen berlawanan arah: efek {small} mengimbangi sebagian efek {big}. "
        elif abs(dl) > 0:
            share = 100 * wi / dl
            text += f"Efek dalam sektor setara {fmt.pct(share, 0)} dari perubahan total. "
        text += "Metode titik tengah; dekomposisi aritmetis, bukan penjelasan sebab."
    xs = [f"Rasio awal<br>{fmt.month_short(start)}", "Dalam<br>sektor", "Komposisi",
          f"Rasio akhir<br>{fmt.month_short(end)}"]
    texts = [fmt.pct(R0), fmt.pp_short(wi), fmt.pp_short(mx), fmt.pct(R1)]
    fig = go.Figure(go.Waterfall(
        x=xs, y=[R0, wi, mx, R1], measure=["absolute", "relative", "relative", "total"],
        text=texts, textposition="outside", cliponaxis=False, textfont=dict(size=12, color=INK),
        connector=dict(line=dict(color=MID, width=1, dash="dot")),
        increasing=dict(marker=dict(color=RED)), decreasing=dict(marker=dict(color="#7FB89A")),
        totals=dict(marker=dict(color=GREEN)),
        hovertemplate="%{x}<br><b>%{text}</b><extra></extra>"))
    top = max(R0, R1, R0 + max(wi, 0), R0 + wi + max(mx, 0))
    fig.update_layout(
        height=340, showlegend=False, transition=_transition(reduce_motion),
        yaxis=dict(title=dict(text="Rasio NPL/NPF (%)"), range=[0, top * 1.18], fixedrange=True),
        xaxis=dict(fixedrange=True), margin=dict(l=8, r=8, t=16, b=8))
    return {"fig": fig, "title": title, "text": text, "unit": "% dan poin persentase", "period": period,
            "decomp": d}


__all__ = ["g1_trend", "g2_rank", "g3_heatmap", "g4_scatter", "g5_waterfall", "selection_label",
           "SOURCE_NOTE", "snapshot_breaks", "class_labels", "month_range"]
