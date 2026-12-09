"""Atlas Kredit Indonesia — dashboard Plotly Dash.

WSGI: app:server  (gunicorn --bind 0.0.0.0:$PORT app:server); `app` juga menunjuk Flask server.
"""
from __future__ import annotations

import os

import pandas as pd
from dash import Dash, Input, Output, State, ctx, dash_table, dcc, html, no_update

from atlas import fmt
from atlas import theme  # noqa: F401  (mendaftarkan template Plotly "atlas")
from atlas.charts import (SOURCE_NOTE, g1_trend, g2_rank, g3_heatmap, g4_scatter, g5_waterfall,
                          selection_label)
from atlas.data import exposure_frame, meta, panel, sources
from atlas.metrics import METRICS, add_months, month_range

P = panel()
META = meta()
MONTHS = P.months
LAST = MONTHS[-1]
# Reset: dua tahun kalender terakhir dalam snapshot
DEFAULT_START = f"{int(LAST[:4]) - 1}-01"
DEFAULT_END = f"{LAST[:4]}-12" if f"{LAST[:4]}-12" in MONTHS else LAST
DEFAULT_METRIC = "ratio"
REPO_URL = os.environ.get("ATLAS_REPO_URL", "https://github.com/KingTezet/atlas-kredit-indonesia")
REPORT_URL = os.environ.get(
    "ATLAS_REPORT_URL", f"{REPO_URL}/raw/main/reports/Laporan_Teknis_Atlas_Kredit.pdf")

dash_app = Dash(__name__, title="Atlas Kredit Indonesia", update_title=None,
           meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"},
                      {"name": "description", "content": "Kredit dan pembiayaan bermasalah bank umum "
                       "menurut lapangan usaha, Januari 2022–Desember 2024. Data OJK."}])
server = dash_app.server
app = server  # WSGI Flask; gunicorn app:server dan deteksi Flask Vercel

MONTH_OPTS = [{"label": fmt.month_short(m), "value": m} for m in MONTHS]
SECTOR_OPTS = [{"label": P.names[s], "value": s} for s in P.sectors]
GRAPH_CFG = {"displayModeBar": False, "responsive": True, "locale": "id"}


# ------------------------------------------------------------------ komponen
def kpi(idx: int, label: str, sub: str, dark=False):
    return html.Section(className="kpi" + (" kpi--dark" if dark else ""), **{"aria-labelledby": f"kpi{idx}-l"}, children=[
        html.Div(className="kpi__head", children=[
            html.Div(className="kpi__mark", children=str(idx), **{"aria-hidden": "true"}),
            html.Div([html.H2(label, id=f"kpi{idx}-l", className="kpi__label"),
                      html.P(sub, className="kpi__sub")]),
        ]),
        html.Div(className="kpi__value", children=[
            html.Span(id=f"kpi{idx}-num", className="num", **{"aria-hidden": "true"}),
            html.Span(id=f"kpi{idx}-unit", className="kpi__unit", **{"aria-hidden": "true"}),
            html.Span(id=f"kpi{idx}-sr", className="sr-only"),
        ]),
        html.Div(id=f"kpi{idx}-foot", className="kpi__foot"),
    ])


def panel_box(gid: str, question: str, graph_id: str, extra=None, cls=""):
    return html.Section(className=f"panel {cls}", id=f"sec-{gid.lower()}",
                        **{"aria-labelledby": f"{gid}-title"}, children=[
        html.Div(className="panel__eyebrow", children=[html.Span(gid, className="tag"), html.Span(question)]),
        html.H3(id=f"{gid}-title", className="panel__title"),
        html.P(id=f"{gid}-text", className="panel__text"),
        html.Div(className="panel__chart", children=dcc.Graph(id=graph_id, config=GRAPH_CFG,
                                                               className="graph")),
        *(extra or []),
        html.P(id=f"{gid}-meta", className="panel__meta"),
    ])


def table_style():
    return dict(
        style_as_list_view=True,
        style_table={"overflowX": "auto"},
        style_cell={"fontFamily": "var(--font)", "fontSize": "14px", "padding": "8px 10px",
                    "border": "none", "borderBottom": "1px solid #D6D6D6", "color": "#161616",
                    "backgroundColor": "#FFFFFF", "whiteSpace": "normal", "height": "auto",
                    "textAlign": "left", "minWidth": "90px"},
        style_header={"fontWeight": "600", "color": "#555555", "backgroundColor": "#F5F5F5",
                      "borderBottom": "1px solid #161616", "fontSize": "13px"},
        style_data_conditional=[
            {"if": {"state": "active"}, "backgroundColor": "#F5F5F5", "border": "1px solid #161616"},
            {"if": {"state": "selected"}, "backgroundColor": "#F5F5F5", "border": "1px solid #161616"},
            {"if": {"filter_query": '{Sektor} = "Agregat pilihan"'}, "fontWeight": "600"},
        ],
    )


def num_cols(cols):
    return [{"if": {"column_id": c}, "textAlign": "right", "fontVariantNumeric": "tabular-nums"} for c in cols]


src = sources()
SOURCE_ITEMS = [
    html.Li([html.A(f"OJK, Statistik Perbankan Indonesia — {r.edition}", href=r.page_url, target="_blank",
                    rel="noopener"),
             f" · {r.role}; sheet “{r.sheet}”"
             + (f", PDF hlm. {int(r.pdf_page)}" if pd.notna(r.pdf_page) else "")
             + f"; SHA-256 {r.sha256[:12]}…; diakses {r.accessed_at[:10]}."])
    for r in src.itertuples()
]

sidebar = html.Aside(className="side", children=[
    html.A(className="brand", href="#ringkasan", children=[
        html.Span("AK", className="brand__mark", **{"aria-hidden": "true"}),
        html.Span("Atlas Kredit Indonesia", className="brand__name")]),
    html.Nav(className="nav", **{"aria-label": "Bagian"}, children=[
        html.P("Menu", className="side__label"),
        html.A("Ringkasan", href="#ringkasan", className="nav__link"),
        html.A("Perbandingan sektor", href="#perbandingan", className="nav__link"),
        html.A("Metode & sumber", href="#metode", className="nav__link"),
    ]),
    html.Details(className="side__filter", open=True, children=[
        html.Summary([html.Span("Lapangan usaha", className="side__label"),
                      html.Span(id="sector-count", className="side__count")]),
        html.Label("Cari sektor", htmlFor="sector-search", className="sr-only"),
        dcc.Input(id="sector-search", type="search", placeholder="Cari sektor…", debounce=False,
                  className="search", autoComplete="off"),
        html.Div(className="side__actions", children=[
            html.Button("Pilih semua", id="btn-all", className="linkbtn"),
            html.Button("Kosongkan", id="btn-none", className="linkbtn"),
        ]),
        dcc.Checklist(id="sectors", options=SECTOR_OPTS, value=list(P.sectors), className="checks",
                      labelClassName="checks__item", inputClassName="checks__box"),
    ]),
    html.Div(className="side__note", children=[
        html.P("Data hingga", className="side__label"),
        html.P(fmt.month_long(META["last_month"]), className="side__big"),
        html.P(f"{META['selectable_sectors']} lapangan usaha · {META['panel_months']} bulan · "
               f"snapshot {META['snapshot_hash'][:7]}", className="side__small"),
    ]),
])

topbar = html.Header(className="top", children=[
    html.Nav(className="crumb", **{"aria-label": "Lokasi"}, children=[
        html.Span("Atlas Kredit Indonesia"), html.Span("›", **{"aria-hidden": "true"}),
        html.Span("Dashboard", **{"aria-current": "page"})]),
    html.Div(className="top__actions", children=[
        html.A("Sumber OJK", href="#metode", className="btn"),
        html.A("GitHub", href=REPO_URL, target="_blank", rel="noopener", className="btn"),
        html.A("Laporan PDF", href=REPORT_URL, target="_blank", rel="noopener", className="btn btn--dark"),
    ]),
])

controls = html.Div(className="controls", role="group", **{"aria-label": "Filter"}, children=[
    html.Div(className="field", children=[
        html.Label("Dari", htmlFor="m-from", className="field__label"),
        dcc.Dropdown(id="m-from", options=MONTH_OPTS, value=DEFAULT_START, clearable=False,
                     searchable=False, className="dd")]),
    html.Div(className="field", children=[
        html.Label("Sampai", htmlFor="m-to", className="field__label"),
        dcc.Dropdown(id="m-to", options=MONTH_OPTS, value=DEFAULT_END, clearable=False,
                     searchable=False, className="dd")]),
    html.Fieldset(className="field field--metric", children=[
        html.Legend("Metrik", className="field__label"),
        dcc.RadioItems(id="metric", options=[{"label": v, "value": k} for k, v in METRICS.items()],
                       value=DEFAULT_METRIC, className="seg", labelClassName="seg__item",
                       inputClassName="seg__input")]),
    html.Button("↺ Reset", id="btn-reset", className="btn btn--reset", title="Kembalikan tampilan awal"),
])

empty_state = html.Div(id="empty", className="empty", hidden=True, role="status", children=[
    html.P("Tidak ada lapangan usaha yang dipilih. Semua angka dan grafik memerlukan minimal satu sektor."),
    html.Button("Pilih semua sektor", id="btn-empty-all", className="btn btn--dark"),
])

main = html.Main(className="main", id="main", children=[
    topbar,
    html.Div(className="canvas", children=[
        html.Div(className="head", id="ringkasan", children=[
            html.Div([
                html.H1("Ringkasan", className="head__title"),
                html.P(["Kredit/pembiayaan dan kredit bermasalah (",
                        html.I("non-performing loan"), ", NPL / ", html.I("non-performing financing"),
                        ", NPF) bank umum kepada pihak ketiga bukan bank menurut lapangan usaha."],
                       className="head__sub"),
                html.P(id="scope-line", className="head__scope"),
            ]),
            controls,
        ]),
        html.P(id="range-note", className="note", role="status"),
        empty_state,
        html.Div(className="kpis", children=[
            kpi(1, "Saldo kredit/pembiayaan", "Bulan akhir · Rp triliun", dark=True),
            kpi(2, "Saldo bermasalah", "NPL/NPF bulan akhir · Rp triliun"),
            kpi(3, "Rasio NPL/NPF", "Berbobot saldo · %"),
            kpi(4, "Pertumbuhan kredit YoY", "Bulan akhir vs 12 bulan sebelumnya · %"),
        ]),
        html.Div(id="live", className="sr-only", **{"aria-live": "polite", "aria-atomic": "true"}),
        html.Div(className="row row--wide", children=[
            panel_box("G1", "Bagaimana metrik pilihan bergerak selama rentang?", "g1", cls="panel--grow"),
            panel_box("G2", "Lapangan usaha mana tertinggi pada bulan akhir?", "g2", extra=[
                html.Details(className="more", children=[
                    html.Summary("Tabel lengkap peringkat"),
                    dash_table.DataTable(id="g2-table", page_size=20, **table_style()),
                ])]),
        ]),
        html.Div(id="perbandingan", className="anchor"),
        html.Div(className="row", children=[
            panel_box("G3", "Pada bulan dan sektor mana tekanan kredit paling terlihat?", "g3",
                      extra=[html.Div(id="g3-legend", className="legend", role="list",
                                      **{"aria-label": "Legenda kelas rasio"})], cls="panel--full"),
        ]),
        html.Div(className="row row--half", children=[
            panel_box("G4", "Sektor mana tumbuh sekaligus mengalami kenaikan rasio?", "g4"),
            panel_box("G5", "Seberapa besar efek dalam sektor dibanding efek komposisi?", "g5", extra=[
                html.Details(className="more", children=[
                    html.Summary("Rincian per sektor (bobot, rasio, kontribusi)"),
                    dash_table.DataTable(id="g5-table", page_size=20, sort_action="native", **table_style()),
                ])]),
        ]),
        html.Section(className="panel panel--full audit", id="metode", **{"aria-labelledby": "audit-title"}, children=[
            html.Div(className="audit__head", children=[
                html.Div([html.H2("Tabel audit", id="audit-title", className="panel__title"),
                          html.P("Setiap angka di grafik dapat ditelusuri ke sel OJK. Gunakan Tab untuk masuk "
                                 "ke tabel, tombol panah untuk berpindah sel, dan kotak filter di kepala kolom.",
                                 className="panel__text")]),
            ]),
            dash_table.DataTable(id="audit", page_size=15, sort_action="native", filter_action="native",
                                 export_format="csv", export_headers="display",
                                 filter_options={"case": "insensitive", "placeholder_text": "Saring…"},
                                 **table_style()),
            html.Div(className="method", children=[
                html.H2("Metode & sumber", className="panel__title"),
                html.Ul(className="method__list", children=[
                    html.Li("Cakupan: bank umum, pihak ketiga bukan bank, kelompok penerima kredit lapangan usaha "
                            "(Tabel 3.1.a). Kredit rumah tangga dan bukan lapangan usaha lainnya berada di luar "
                            "penyebut. “Seluruh lapangan usaha” = 17 sektor panel."),
                    html.Li("Sektor 18 “Kegiatan yang belum jelas batasannya” bersaldo nol sepanjang 2022–2024 "
                            "sehingga rasionya tidak terdefinisi dan tidak dapat dipilih."),
                    html.Li("Rasio NPL/NPF = 100 × Σ saldo bermasalah / Σ saldo kredit (berbobot saldo). "
                            "Pertumbuhan YoY membandingkan bulan kalender yang sama setahun sebelumnya; "
                            "pembanding 2021 diambil dari edisi Desember 2021 walau di luar rentang layar."),
                    html.Li("Dekomposisi G5 (titik tengah): efek dalam sektor = Σ ½(w₀+w₁)(r₁−r₀); "
                            "efek komposisi = Σ ½(r₀+r₁)(w₁−w₀); jumlah keduanya = R₁−R₀ (poin persentase, pp)."),
                    html.Li("Bulan tumpang tindih antaredisi memakai edisi paling mutakhir. "
                            f"{META['overlaps_checked']} observasi tumpang tindih diperiksa; "
                            f"{META['revised_overlaps']} berbeda. Sel hilang dalam panel: {META['missing_rows']}."),
                    html.Li(f"Satuan sumber Rp miliar, ditampilkan Rp triliun (÷ 1.000). Snapshot SQLite "
                            f"{META['snapshot_hash'][:16]}…"),
                ]),
                html.H3("Sumber resmi", className="method__h"),
                html.Ul(SOURCE_ITEMS, className="method__list"),
                html.P(["Kode, ETL, dan laporan: ", html.A(REPO_URL, href=REPO_URL, target="_blank", rel="noopener"),
                        ". Laporan teknis: ", html.A("PDF", href=REPORT_URL, target="_blank", rel="noopener"), "."],
                       className="panel__meta"),
            ]),
        ]),
        html.Footer(className="foot", children=[
            html.P(f"{SOURCE_NOTE} Proyek kelompok Visualisasi Data dan Informasi, Universitas Sebelas April. "
                   "Data deskriptif; tidak menyatakan sebab ekonomi."),
        ]),
    ]),
])

dash_app.layout = html.Div(className="shell", children=[
    html.A("Lewati ke konten", href="#main", className="skip"),
    dcc.Store(id="motion", data={"reduce": False}),
    dcc.Store(id="kpi-store"),
    dcc.Store(id="kpi-anim"),
    sidebar, main,
])


# ------------------------------------------------------------------ callbacks
@dash_app.callback(Output("sectors", "options"), Input("sector-search", "value"))
def filter_sector_options(q):
    if not q:
        return SECTOR_OPTS
    q = q.strip().lower()
    return [o for o in SECTOR_OPTS if q in o["label"].lower() or q in P.short[o["value"]].lower()]


@dash_app.callback(
    Output("sectors", "value"), Output("m-from", "value"), Output("m-to", "value"),
    Output("metric", "value"), Output("sector-search", "value"),
    Input("btn-all", "n_clicks"), Input("btn-none", "n_clicks"), Input("btn-empty-all", "n_clicks"),
    Input("btn-reset", "n_clicks"), State("sectors", "value"), State("sectors", "options"),
    prevent_initial_call=True)
def control_buttons(_a, _n, _e, _r, current, visible):
    t = ctx.triggered_id
    if t == "btn-reset":
        return list(P.sectors), DEFAULT_START, DEFAULT_END, DEFAULT_METRIC, ""
    if t == "btn-empty-all":
        return list(P.sectors), no_update, no_update, no_update, ""
    vis = [o["value"] for o in (visible or [])]
    cur = set(current or [])
    if t == "btn-all":
        return P.normalize(cur | set(vis)), no_update, no_update, no_update, no_update
    if t == "btn-none":
        return P.normalize(cur - set(vis)), no_update, no_update, no_update, no_update
    return no_update, no_update, no_update, no_update, no_update


def fig_meta(r):
    return f"Periode {r['period']} · Satuan: {r['unit']} · {SOURCE_NOTE}"


def audit_rows(sectors, start, end, metric):
    rows = []
    months = month_range(start, end)
    exp = exposure_frame().set_index(["month", "sector_id"])
    for m in months:
        a = P.aggregate(sectors, m)
        prev = add_months(m, -12)
        a0 = P.aggregate(sectors, prev)
        rows.append({"Bulan": fmt.month_short(m), "Sektor": "Agregat pilihan",
                     "credit": a["C"].value, "npl": a["B"].value, "ratio": a["R"].value,
                     "credit_prev": a0["C"].value, "ratio_prev": a0["R"].value,
                     "Sumber": f"Σ {len(sectors)} sektor", "_m": m, "_o": -1})
        for s in sectors:
            b = P.aggregate([s], m)
            b0 = P.aggregate([s], prev)
            e = exp.loc[(m, s)]
            rows.append({"Bulan": fmt.month_short(m), "Sektor": P.names[s],
                         "credit": b["C"].value, "npl": b["B"].value, "ratio": b["R"].value,
                         "credit_prev": b0["C"].value, "ratio_prev": b0["R"].value,
                         "Sumber": f"{e.source_id} · {e.cell_credit.split('!')[-1]}/{e.cell_npl.split('!')[-1]}"
                                   + (f" · catatan {e.notes}" if isinstance(e.notes, str) else ""),
                         "_m": m, "_o": P.sectors.index(s)})
    df = pd.DataFrame(rows).sort_values(["_m", "_o"], ascending=[False, True])
    out = pd.DataFrame({
        "Bulan": df["Bulan"], "Sektor": df["Sektor"],
        "Saldo kredit (Rp miliar)": df["credit"].map(lambda v: fmt.num(v, 3)),
        "Saldo bermasalah (Rp miliar)": df["npl"].map(lambda v: fmt.num(v, 3)),
        "Rasio NPL/NPF (%)": df["ratio"].map(lambda v: fmt.num(v, 2)),
        "Saldo 12 bln sebelumnya (Rp miliar)": df["credit_prev"].map(lambda v: fmt.num(v, 3)),
        "Rasio 12 bln sebelumnya (%)": df["ratio_prev"].map(lambda v: fmt.num(v, 2)),
        "Sumber (edisi · sel kredit/NPL)": df["Sumber"],
    })
    main_col = {"credit": "Saldo kredit (Rp miliar)", "npl": "Saldo bermasalah (Rp miliar)",
                "ratio": "Rasio NPL/NPF (%)"}[metric]
    order = ["Bulan", "Sektor", main_col] + [c for c in out.columns if c not in ("Bulan", "Sektor", main_col)]
    out = out[order]
    cols = [{"name": c, "id": c} for c in order]
    return out.to_dict("records"), cols, [c for c in order if c not in ("Bulan", "Sektor", "Sumber (edisi · sel kredit/NPL)")]


@dash_app.callback(
    Output("kpi-store", "data"),
    *[Output(f"kpi{i}-sr", "children") for i in range(1, 5)],
    *[Output(f"kpi{i}-foot", "children") for i in range(1, 5)],
    *[Output(g, "figure") for g in ("g1", "g2", "g3", "g4", "g5")],
    *[Output(f"G{i}-title", "children") for i in range(1, 6)],
    *[Output(f"G{i}-text", "children") for i in range(1, 6)],
    *[Output(f"G{i}-meta", "children") for i in range(1, 6)],
    Output("g3-legend", "children"),
    Output("g2-table", "data"), Output("g2-table", "columns"), Output("g2-table", "style_cell_conditional"),
    Output("g5-table", "data"), Output("g5-table", "columns"), Output("g5-table", "style_cell_conditional"),
    Output("audit", "data"), Output("audit", "columns"), Output("audit", "style_cell_conditional"),
    Output("empty", "hidden"), Output("range-note", "children"), Output("scope-line", "children"),
    Output("sector-count", "children"), Output("live", "children"),
    Input("m-from", "value"), Input("m-to", "value"), Input("sectors", "value"), Input("metric", "value"),
    State("motion", "data"))
def update(m_from, m_to, sectors, metric, motion):
    reduce = bool((motion or {}).get("reduce"))
    m_from = m_from if m_from in MONTHS else DEFAULT_START
    m_to = m_to if m_to in MONTHS else DEFAULT_END
    metric = metric if metric in METRICS else DEFAULT_METRIC
    note = ""
    if m_from > m_to:
        m_from, m_to = m_to, m_from
        note = "“Dari” jatuh setelah “Sampai”; rentang dibaca terbalik secara otomatis."
    s = P.normalize(sectors or [])
    count = f"{len(s)}/{len(P.sectors)}"
    scope = (f"Rentang {fmt.month_long(m_from)} – {fmt.month_long(m_to)} · {selection_label(P, s) if s else 'tanpa sektor'}"
             f" · metrik {METRICS[metric]} · data terakhir {fmt.month_long(LAST)}")
    if not s:
        blank = {"data": [], "layout": {"xaxis": {"visible": False}, "yaxis": {"visible": False}, "height": 220,
                                        "annotations": [{"text": "Pilih minimal satu sektor", "showarrow": False,
                                                         "xref": "paper", "yref": "paper", "x": .5, "y": .5}]}}
        kd = {"values": [None] * 4, "reduce": reduce}
        msg = "Tidak ada sektor dipilih"
        return (kd, *[msg] * 4, *["—"] * 4, *[blank] * 5, *["Tidak ada sektor dipilih"] * 5,
                *["Gunakan tombol “Pilih semua sektor”."] * 5, *[""] * 5, [],
                [], [], [], [], [], [], [], [], [], False, note, scope, count, msg)

    a1 = P.aggregate(s, m_to)
    a0 = P.aggregate(s, m_from)
    g = P.yoy_growth(s, m_to)
    dr = P.ratio_change_yoy(s, m_to)
    prev = add_months(m_to, -12)
    kd = {"values": [
        {"v": None if not a1["C"].ok else a1["C"].value / 1000, "d": 2, "unit": "T", "pre": "Rp"},
        {"v": None if not a1["B"].ok else a1["B"].value / 1000, "d": 2, "unit": "T", "pre": "Rp"},
        {"v": a1["R"].value, "d": 2, "unit": "%", "pre": ""},
        {"v": g.value, "d": 2, "unit": "%", "pre": "", "sign": True},
    ], "reduce": reduce}
    sr = [f"Saldo kredit {fmt.triliun(a1['C'].value)} pada {fmt.month_long(m_to)}",
          f"Saldo bermasalah {fmt.triliun(a1['B'].value)} pada {fmt.month_long(m_to)}",
          f"Rasio NPL/NPF {fmt.pct(a1['R'].value)} pada {fmt.month_long(m_to)}",
          f"Pertumbuhan kredit YoY {fmt.pct(g.value, 2, True) if g.ok else 'tidak tersedia: ' + g.reason}"]

    def chg(v1, v0, kind):
        if v1 is None or v0 is None or m_from == m_to:
            return f"{fmt.month_short(m_to)} · posisi bulan akhir"
        if kind == "ratio":
            return f"{fmt.pp(v1 - v0)} sejak {fmt.month_short(m_from)}"
        return f"{fmt.num((v1 - v0) / 1000, 2, True)} triliun sejak {fmt.month_short(m_from)}"
    foot = [
        chg(a1["C"].value, a0["C"].value, "c"), chg(a1["B"].value, a0["B"].value, "c"),
        chg(a1["R"].value, a0["R"].value, "ratio"),
        (f"Pembanding {fmt.month_short(prev)} · rasio {fmt.pp(dr.value)} YoY" if g.ok
         else f"Tidak tersedia: {g.reason}"),
    ]
    r1 = g1_trend(P, s, m_from, m_to, metric, reduce)
    r2 = g2_rank(P, s, m_to, metric, reduce)
    r3 = g3_heatmap(P, s, m_from, m_to, reduce)
    r4 = g4_scatter(P, s, m_to, reduce)
    r5 = g5_waterfall(P, s, m_from, m_to, reduce)
    rs = [r1, r2, r3, r4, r5]
    legend = [html.Div(className="legend__item", role="listitem", children=[
        html.Span(className="legend__sw", style={"background": c}), html.Span(lbl)])
        for c, lbl, _ in r3.get("classes", [])] + [
        html.Div(className="legend__item", role="listitem", children=[
            html.Span(className="legend__sw legend__sw--na"), html.Span("Tidak tersedia")])]

    t2 = r2["table"]
    g2_data = [{"#": int(r["rank"]), "Lapangan usaha": r["name"],
                "Saldo kredit (Rp triliun)": fmt.num(r["credit"] / 1000, 2),
                "Saldo bermasalah (Rp triliun)": fmt.num(r["npl"] / 1000, 2),
                "Rasio NPL/NPF (%)": fmt.num(r["ratio"], 2)} for _, r in t2.iterrows()]
    g2_cols = [{"name": c, "id": c} for c in ["#", "Lapangan usaha", "Saldo kredit (Rp triliun)",
                                              "Saldo bermasalah (Rp triliun)", "Rasio NPL/NPF (%)"]]
    g2_style = num_cols(["#", "Saldo kredit (Rp triliun)", "Saldo bermasalah (Rp triliun)", "Rasio NPL/NPF (%)"])

    d = r5["decomp"]
    if d.get("ok"):
        det = d["detail"].sort_values("total", key=lambda x: x.abs(), ascending=False)
        g5_data = [{"Lapangan usaha": r["name"], "Bobot awal (%)": fmt.num(r["w0"], 2),
                    "Bobot akhir (%)": fmt.num(r["w1"], 2), "Rasio awal (%)": fmt.num(r["r0"], 2),
                    "Rasio akhir (%)": fmt.num(r["r1"], 2), "Efek dalam sektor (pp)": fmt.num(r["within"], 3, True),
                    "Efek komposisi (pp)": fmt.num(r["mix"], 3, True)} for _, r in det.iterrows()]
        g5_data.append({"Lapangan usaha": "Jumlah", "Bobot awal (%)": "100,00", "Bobot akhir (%)": "100,00",
                        "Rasio awal (%)": fmt.num(d["R0"], 2), "Rasio akhir (%)": fmt.num(d["R1"], 2),
                        "Efek dalam sektor (pp)": fmt.num(d["within"], 3, True),
                        "Efek komposisi (pp)": fmt.num(d["mix"], 3, True)})
    else:
        g5_data = []
    g5_names = ["Lapangan usaha", "Bobot awal (%)", "Bobot akhir (%)", "Rasio awal (%)", "Rasio akhir (%)",
                "Efek dalam sektor (pp)", "Efek komposisi (pp)"]
    g5_cols = [{"name": c, "id": c} for c in g5_names]
    g5_style = num_cols(g5_names[1:])

    adata, acols, anum = audit_rows(s, m_from, m_to, metric)
    live = (f"Diperbarui. {sr[2]}. {r1['title']}.")
    return (kd, *sr, *foot, *[r["fig"] for r in rs], *[r["title"] for r in rs], *[r["text"] for r in rs],
            *[fig_meta(r) for r in rs], legend, g2_data, g2_cols, g2_style, g5_data, g5_cols, g5_style,
            adata, acols, num_cols(anum), True, note, scope, count, live)


dash_app.clientside_callback(
    "function(_){var r=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;"
    "return {reduce: !!r};}",
    Output("motion", "data"), Input("kpi-anim", "id"))

dash_app.clientside_callback(
    "function(d){ if(window.atlasAnimate){ window.atlasAnimate(d); } return window.dash_clientside.no_update; }",
    Output("kpi-anim", "data"), Input("kpi-store", "data"))


@server.get("/healthz")
def healthz():
    return {"status": "ok", "snapshot": META["snapshot_hash"], "last_month": LAST,
            "sectors": len(P.sectors), "months": len(MONTHS)}


if __name__ == "__main__":
    dash_app.run(debug=os.environ.get("DASH_DEBUG") == "1", port=int(os.environ.get("PORT", 8050)))
