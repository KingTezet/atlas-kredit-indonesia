"""Atlas Kredit Indonesia — dashboard Plotly Dash.

WSGI: app:server  (gunicorn --bind 0.0.0.0:$PORT app:server); `app` juga menunjuk Flask server.
Tata letak mengikuti referensi desain pemilik: sidebar berikon, tiga kartu KPI,
panel ringkasan sektor + grafik utama, tabel audit, lalu panel analitik G2–G5.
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
OJK_URL = sources().iloc[-1].page_url

dash_app = Dash(__name__, title="Atlas Kredit Indonesia", update_title=None,
                meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"},
                           {"name": "description", "content": "Kredit dan pembiayaan bermasalah bank umum "
                            "menurut lapangan usaha, Januari 2022–Desember 2024. Data OJK."}])
dash_app.index_string = dash_app.index_string.replace(
    "{%favicon%}", "{%favicon%}<link rel=\"icon\" type=\"image/svg+xml\" href=\"/assets/logo.svg\">"
    "<link rel=\"apple-touch-icon\" href=\"/assets/apple-touch-icon.png\"><meta name=\"theme-color\" content=\"#04693E\">")
server = dash_app.server
app = server  # WSGI Flask; gunicorn app:server dan deteksi Flask Vercel

MONTH_OPTS = [{"label": fmt.month_short(m), "value": m} for m in MONTHS]
SECTOR_OPTS = [{"label": P.names[s], "value": s} for s in P.sectors]
GRAPH_CFG = {"displayModeBar": False, "responsive": True, "locale": "id"}
METRIC_SHORT = {"credit": "Saldo", "npl": "NPL", "ratio": "Rasio"}


def ic(name: str, cls: str = ""):
    return html.Span(className=f"ic ic-{name} {cls}".strip(), **{"aria-hidden": "true"})


def pop_trigger(children, target: str, cls: str, **kw):
    return html.Button(children, className=cls, type="button",
                       **{"data-pop": target, "aria-haspopup": "dialog", "aria-controls": target,
                          "aria-expanded": "false"}, **kw)


# ------------------------------------------------------------------ sidebar
def nav_item(icon, label, href, badge=None, active=False, **kw):
    kids = [ic(icon), html.Span(label, className="nav__text")]
    if badge is not None:
        kids.append(html.Span(badge, className="nav__badge"))
    return html.A(kids, href=href, className="nav__item" + (" is-active" if active else ""), **kw)


sidebar = html.Aside(className="side", id="side", children=[
    html.Div(className="side__brand", children=[
        html.A(className="brand", href="#ringkasan", children=[
            html.Img(src=dash_app.get_asset_url("logo.svg"), className="brand__mark", alt="", width=39, height=39),
            html.Span("Atlas Kredit", className="brand__name")]),
        html.Button(ic("x"), className="side__close", id="side-close", type="button",
                    **{"aria-label": "Tutup menu"}),
    ]),
    pop_trigger([ic("search"), html.Span("Cari sektor", className="side-search__text"),
                 html.Kbd("⌘"), html.Kbd("K")], "pop-sectors", "side-search",
                **{"data-focus": "sector-search", "aria-label": "Cari dan filter sektor (Ctrl/⌘ K)"}),
    html.Nav(className="nav", **{"aria-label": "Navigasi"}, children=[
        html.P("MENU UTAMA", className="nav__label"),
        nav_item("grid", "Dashboard", "#ringkasan", active=True),
        nav_item("chart", "Analitik", "#perbandingan", badge="5"),
        nav_item("table", "Tabel audit", "#audit"),
        nav_item("file", "Metode", "#metode"),
        html.P("FITUR", className="nav__label nav__label--gap"),
        html.A([ic("layers"), html.Span("Filter sektor", className="nav__text"),
                html.Span(id="nav-sector-count", className="nav__badge")],
               href="#", className="nav__item", role="button",
               **{"data-pop": "pop-sectors", "data-focus": "sector-search", "aria-haspopup": "dialog",
                  "aria-controls": "pop-sectors"}),
        nav_item("scatter", "Tumbuh vs rasio", "#sec-g4"),
        nav_item("waterfall", "Dekomposisi", "#sec-g5"),
        html.P("UMUM", className="nav__label nav__label--gap"),
        nav_item("database", "Sumber OJK", OJK_URL, target="_blank", rel="noopener"),
        nav_item("help", "Bantuan", "#metode"),
        nav_item("code", "Kode GitHub", REPO_URL, target="_blank", rel="noopener"),
    ]),
    html.Div(className="promo", children=[
        html.P("Laporan teknis", className="promo__title"),
        html.P("Arsitektur, panduan tema, dan tiga temuan dalam PDF.", className="promo__text"),
        html.Div(className="promo__actions", children=[
            html.A([ic("download"), "Unduh PDF"], href=REPORT_URL, target="_blank", rel="noopener",
                   className="btn btn--green btn--sm"),
            html.A("Metode", href="#metode", className="btn btn--sm"),
        ]),
    ]),
])

topbar = html.Header(className="top", children=[
    html.Button(ic("menu"), className="iconbtn top__menu", id="side-open", type="button",
                **{"aria-label": "Buka menu"}),
    html.Div(className="top__nav", children=[
        html.Button(ic("arrow-left"), id="shift-back", className="iconbtn iconbtn--sm", type="button",
                    title="Geser rentang satu bulan ke belakang", **{"aria-label": "Geser rentang mundur satu bulan"}),
        html.Button(ic("arrow-right"), id="shift-fwd", className="iconbtn iconbtn--sm", type="button",
                    title="Geser rentang satu bulan ke depan", **{"aria-label": "Geser rentang maju satu bulan"}),
        html.Nav(className="crumb", **{"aria-label": "Lokasi"}, children=[
            html.Span("Atlas Kredit"), ic("chev-right", "crumb__sep"),
            html.Span("Dashboard", **{"aria-current": "page"})]),
    ]),
    html.Div(className="top__actions", children=[
        html.A(ic("help"), href="#metode", className="iconbtn", title="Metode & bantuan",
               **{"aria-label": "Metode dan bantuan"}),
        html.A(ic("file"), href=REPORT_URL, target="_blank", rel="noopener", className="iconbtn",
               title="Laporan teknis PDF", **{"aria-label": "Laporan teknis PDF"}),
        html.A(ic("code"), href=REPO_URL, target="_blank", rel="noopener", className="iconbtn",
               title="Repositori GitHub", **{"aria-label": "Repositori GitHub"}),
        html.A([html.Span("OJK", className="src__mark"), ic("updown", "src__chev")], href=OJK_URL,
               target="_blank", rel="noopener", className="src",
               title="Sumber data: OJK, Statistik Perbankan Indonesia", **{"aria-label": "Sumber data OJK"}),
        html.Button(["Bagikan", ic("share")], id="btn-share", className="btn btn--green btn--share", type="button",
                    **{"data-url": "https://atlas-kredit-indonesia.vercel.app"}),
    ]),
])


# ------------------------------------------------------------------ popover
pop_sectors = html.Div(id="pop-sectors", className="pop pop--sectors", role="dialog",
                       **{"aria-modal": "false", "aria-labelledby": "pop-sectors-title"}, children=[
    html.Div(className="pop__head", children=[
        html.P("Filter sektor", id="pop-sectors-title", className="pop__title"),
        html.Span(id="sector-count", className="pop__count"),
        html.Button(ic("x"), className="iconbtn iconbtn--ghost", type="button",
                    **{"data-pop-close": "1", "aria-label": "Tutup"}),
    ]),
    html.Div(className="field-search", children=[
        ic("search"),
        html.Label("Cari sektor", htmlFor="sector-search", className="sr-only"),
        dcc.Input(id="sector-search", type="search", placeholder="Cari lapangan usaha…", debounce=False,
                  className="field-search__input", autoComplete="off"),
    ]),
    html.Div(className="pop__actions", children=[
        html.Button("Pilih semua", id="btn-all", className="linkbtn", type="button"),
        html.Button("Kosongkan", id="btn-none", className="linkbtn", type="button"),
    ]),
    dcc.Checklist(id="sectors", options=SECTOR_OPTS, value=list(P.sectors), className="checks",
                  labelClassName="checks__item", inputClassName="checks__box"),
])

pop_period = html.Div(id="pop-period", className="pop pop--period", role="dialog",
                      **{"aria-modal": "false", "aria-labelledby": "pop-period-title"}, children=[
    html.Div(className="pop__head", children=[
        html.P("Periode", id="pop-period-title", className="pop__title"),
        html.Button(ic("x"), className="iconbtn iconbtn--ghost", type="button",
                    **{"data-pop-close": "1", "aria-label": "Tutup"}),
    ]),
    html.Div(className="period", children=[
        html.Div(className="field", children=[
            html.Label("Dari", htmlFor="m-from", className="field__label"),
            dcc.Dropdown(id="m-from", options=MONTH_OPTS, value=DEFAULT_START, clearable=False,
                         searchable=False, className="dd")]),
        html.Div(className="field", children=[
            html.Label("Sampai", htmlFor="m-to", className="field__label"),
            dcc.Dropdown(id="m-to", options=MONTH_OPTS, value=DEFAULT_END, clearable=False,
                         searchable=False, className="dd")]),
    ]),
    html.Div(className="presets", children=[
        html.Button("12 bulan terakhir", id="preset-12", className="chipbtn", type="button"),
        html.Button("2 tahun terakhir", id="preset-24", className="chipbtn", type="button"),
        html.Button("Seluruh panel", id="preset-all", className="chipbtn", type="button"),
    ]),
    html.P("Rentang inklusif. Pertumbuhan YoY memakai bulan kalender yang sama setahun sebelumnya.",
           className="pop__hint"),
])


# ------------------------------------------------------------------ kartu
def kpi_card(idx: int, icon: str, title: str, sub: str, href: str, green=False):
    return html.Section(className="kpi" + (" kpi--green" if green else ""),
                        **{"aria-labelledby": f"kpi{idx}-l"}, children=[
        html.Div(className="kpi__body", children=[
            html.Div(className="kpi__head", children=[
                html.Span(ic(icon), className="kpi__icon"),
                html.Div(className="kpi__titles", children=[
                    html.H2(title, id=f"kpi{idx}-l", className="kpi__title"),
                    html.P(sub, id=f"kpi{idx}-sub", className="kpi__sub")]),
                html.A(ic("more"), className="kpi__more", href="#metode", title="Definisi di Metode",
                       **{"aria-label": f"Definisi {title}"}),
            ]),
            html.Div(className="kpi__value", children=[
                html.Span(id=f"kpi{idx}-num", className="num", **{"aria-hidden": "true"}),
                html.Span(id=f"kpi{idx}-badge", className="badge", **{"aria-hidden": "true"}),
                html.Span(id=f"kpi{idx}-sr", className="sr-only"),
            ]),
        ]),
        html.A([html.Span(id=f"kpi{idx}-foot"), ic("arrow-right")], href=href, className="kpi__foot"),
    ])


def mini(idx: str, icon: str, label: str):
    return html.Div(className="mini", children=[
        html.Div(className="mini__head", children=[
            html.Span(ic(icon), className="mini__icon"), html.Span(label, className="mini__label"),
            html.Span(ic("more"), className="mini__more", **{"aria-hidden": "true"})]),
        html.P(id=f"mini{idx}-val", className="mini__val"),
        html.P(id=f"mini{idx}-sub", className="mini__sub"),
        html.P(id=f"mini{idx}-st", className="mini__st"),
    ])


def table_style():
    return dict(
        style_as_list_view=True,
        style_table={"overflowX": "auto"},
        style_cell={"fontFamily": "var(--font)", "fontSize": "13.5px", "padding": "9px 12px",
                    "border": "none", "borderBottom": "1px solid #F0F0F0", "color": "#1A1A1A",
                    "backgroundColor": "#FFFFFF", "whiteSpace": "nowrap", "height": "auto",
                    "textAlign": "left", "minWidth": "84px"},
        style_header={"fontWeight": "400", "color": "#6B6B6B", "backgroundColor": "#F9F9F9",
                      "border": "none", "fontSize": "13.5px", "padding": "11px 12px"},
        style_data_conditional=[
            {"if": {"state": "active"}, "backgroundColor": "#F4FAF6", "border": "1px solid #04693E"},
            {"if": {"state": "selected"}, "backgroundColor": "#F4FAF6", "border": "1px solid #04693E"},
            {"if": {"filter_query": '{Sektor} = "Agregat pilihan"'}, "fontWeight": "600"},
            {"if": {"filter_query": '{Status} contains "Membaik"', "column_id": "Status"}, "color": "#1F8A4C"},
            {"if": {"filter_query": '{Status} contains "Memburuk"', "column_id": "Status"}, "color": "#D64545"},
        ],
    )


def num_cols(cols):
    return [{"if": {"column_id": c}, "textAlign": "right", "fontVariantNumeric": "tabular-nums"} for c in cols]


def panel_box(gid: str, name: str, question: str, graph_id: str, extra=None, cls=""):
    """Kartu grafik ringkas: label + judul temuan + grafik; penjelasan panjang dilipat di "Cara membaca"."""
    return html.Section(className=f"card chart {cls}", id=f"sec-{gid.lower()}",
                        **{"aria-labelledby": f"{gid}-title"}, children=[
        html.Div(className="chart__eyebrow", children=[html.Span(gid, className="tag"), html.Span(name)]),
        html.H3(id=f"{gid}-title", className="chart__title"),
        html.Div(className="chart__plot", children=dcc.Graph(id=graph_id, config=GRAPH_CFG, className="graph")),
        *(extra or []),
        html.Details(className="explain", children=[
            html.Summary([ic("help"), "Cara membaca"]),
            html.P(question, className="explain__q"),
            html.P(id=f"{gid}-text", className="explain__text"),
            html.P(id=f"{gid}-meta", className="explain__meta"),
        ]),
    ])


src = sources()
SOURCE_ITEMS = [
    html.Li([html.A(f"OJK, Statistik Perbankan Indonesia — {r.edition}", href=r.page_url, target="_blank",
                    rel="noopener"),
             f" · {r.role}; sheet “{r.sheet}”"
             + (f", PDF hlm. {int(r.pdf_page)}" if pd.notna(r.pdf_page) else "")
             + f"; SHA-256 {r.sha256[:12]}…; diakses {r.accessed_at[:10]}."])
    for r in src.itertuples()
]

head = html.Div(className="head", id="ringkasan", children=[
    html.Div(className="head__text", children=[
        html.H1("Ringkasan", className="head__title"),
        html.P(id="scope-line", className="head__sub"),
    ]),
    html.Div(className="head__actions", children=[
        pop_trigger([html.Span(id="period-label"), ic("chev-down")], "pop-period", "btn btn--period",
                    **{"aria-label": "Ubah periode"}),
        html.Button([ic("reset"), "Reset"], id="btn-reset", className="btn btn--reset", type="button",
                    title="Kembalikan tampilan awal: Jan 2023–Des 2024, semua sektor, metrik rasio"),
    ]),
])

empty_state = html.Div(id="empty", className="empty", hidden=True, role="status", children=[
    html.P("Tidak ada lapangan usaha yang dipilih. Semua angka dan grafik memerlukan minimal satu sektor."),
    html.Button("Pilih semua sektor", id="btn-empty-all", className="btn btn--green", type="button"),
])

kpis = html.Div(className="kpis", children=[
    kpi_card(1, "wallet", "Saldo kredit", "Kredit/pembiayaan", "#flow", green=True),
    kpi_card(2, "alert", "Saldo bermasalah", "NPL/NPF", "#sec-g2"),
    kpi_card(3, "percent", "Rasio NPL/NPF", "Berbobot saldo", "#sec-g5"),
])

sector_panel = html.Section(className="card sum", **{"aria-labelledby": "sum-title"}, children=[
    html.Div(className="sum__head", children=[
        html.Div([html.H2("Ringkasan sektor", id="sum-title", className="card__title"),
                  html.P(id="sum-sub", className="card__sub")]),
        pop_trigger([ic("plus"), "Filter"], "pop-sectors", "btn btn--pill", **{"data-focus": "sector-search"}),
    ]),
    html.Div(className="minis", children=[
        mini("4", "trend", "Kredit YoY"),
        mini("5", "percent", "Rasio YoY"),
        mini("6", "alert", "Tertinggi"),
        mini("7", "layers", "Tumbuh & naik"),
    ]),
])

flow_panel = html.Section(className="card flow", id="flow", **{"aria-labelledby": "G1-title"}, children=[
    html.Div(className="flow__head", children=[
        html.Div(className="flow__titles", children=[
            html.P(id="g1-label", className="flow__label"),
            html.P(className="flow__big", children=[
                html.Span(id="g1-big", className="num", **{"aria-hidden": "true"}),
                html.Span(id="g1-big-sr", className="sr-only")]),
        ]),
        html.Fieldset(className="seg", children=[
            html.Legend("Metrik grafik", className="sr-only"),
            dcc.RadioItems(id="metric", options=[{"label": METRIC_SHORT[k], "value": k} for k in METRICS],
                           value=DEFAULT_METRIC, className="pills", labelClassName="pills__item",
                           inputClassName="pills__input"),
        ]),
    ]),
    html.Div(className="flow__plot", children=dcc.Graph(id="g1", config=GRAPH_CFG, className="graph")),
    html.Div(className="flow__cap", children=[html.H2(id="G1-title", className="flow__title"),
                                              html.P(id="G1-text", className="flow__text")]),
    html.P(id="G1-meta", className="sr-only"),
])

audit = html.Section(className="card audit", id="audit", **{"aria-labelledby": "audit-title"}, children=[
    html.Div(className="audit__head", children=[
        html.H2("Tabel audit", id="audit-title", className="card__title card__title--lg"),
        html.Div(className="audit__tools", children=[
            html.Div(className="field-search field-search--box", children=[
                ic("search"),
                html.Label("Cari bulan atau sektor", htmlFor="audit-search", className="sr-only"),
                dcc.Input(id="audit-search", type="search", placeholder="Cari", debounce=True,
                          className="field-search__input", autoComplete="off"),
            ]),
            pop_trigger(["Filter", ic("lines")], "pop-sectors", "btn btn--filter",
                        **{"data-focus": "sector-search"}),
            html.Button([ic("download"), "CSV"], id="audit-csv", className="btn btn--filter", type="button",
                        title="Unduh tabel audit sebagai CSV", **{"data-export": "audit-table"}),
        ]),
    ]),
    dash_table.DataTable(id="audit-table", page_size=8, sort_action="native",
                         export_format="csv", export_headers="display", **table_style()),
])

analytics = html.Div(className="analytics", id="perbandingan", children=[
    html.Div(className="section-head", children=[
        html.H2("Analitik sektor", className="section-title"),
        html.P("Rentang dan sektor mengikuti filter di atas. Klik “Cara membaca” di tiap grafik untuk penjelasan.",
               className="card__sub")]),
    html.Div(className="grid2", children=[
        panel_box("G2", "Peringkat sektor", "Lapangan usaha mana tertinggi pada bulan akhir?", "g2", extra=[
            html.Details(className="more", children=[
                html.Summary("Tabel lengkap peringkat"),
                dash_table.DataTable(id="g2-table", page_size=20, **table_style()),
            ])]),
        panel_box("G4", "Tumbuh vs rasio", "Sektor mana tumbuh sekaligus mengalami kenaikan rasio?", "g4"),
    ]),
    panel_box("G3", "Peta rasio per bulan", "Pada bulan dan sektor mana tekanan kredit paling terlihat?", "g3",
              extra=[html.Div(id="g3-legend", className="legend", role="list",
                              **{"aria-label": "Legenda kelas rasio"})], cls="chart--full"),
    panel_box("G5", "Dekomposisi perubahan rasio", "Seberapa besar efek dalam sektor dibanding efek komposisi?", "g5", cls="chart--full", extra=[
        html.Details(className="more", children=[
            html.Summary("Rincian per sektor (bobot, rasio, kontribusi)"),
            dash_table.DataTable(id="g5-table", page_size=20, sort_action="native", **table_style()),
        ])]),
])

method = html.Section(className="card method", id="metode", **{"aria-labelledby": "metode-title"}, children=[
    html.H2("Metode & sumber", id="metode-title", className="card__title card__title--lg"),
    html.P(["Data: kredit dan kredit bermasalah (NPL/NPF) bank umum menurut lapangan usaha, OJK Statistik Perbankan "
            "Indonesia Tabel 3.1.a, Jan 2022–Des 2024."], className="method__lead"),
    html.Div(className="defs", children=[
        html.Div(className="def", children=[html.P("Rasio NPL/NPF", className="def__k"),
                                            html.P("Σ saldo bermasalah ÷ Σ saldo kredit × 100", className="def__v")]),
        html.Div(className="def", children=[html.P("Pertumbuhan YoY", className="def__k"),
                                            html.P("Dibanding bulan yang sama setahun sebelumnya", className="def__v")]),
        html.Div(className="def", children=[html.P("Dekomposisi (G5)", className="def__k"),
                                            html.P("Perubahan rasio = efek dalam sektor + efek komposisi", className="def__v")]),
        html.Div(className="def", children=[html.P("Warna lencana", className="def__k"),
                                            html.P("Hijau = membaik, merah = memburuk", className="def__v")]),
    ]),
    html.Details(className="explain", children=[
        html.Summary([ic("book"), "Catatan data lengkap"]),
        html.Ul(className="method__list", children=[
            html.Li("Cakupan: bank umum, pihak ketiga bukan bank, kelompok penerima kredit lapangan usaha. Kredit "
                    "rumah tangga dan bukan lapangan usaha lainnya berada di luar penyebut. “Seluruh lapangan usaha” "
                    "= 17 sektor panel."),
            html.Li("Sektor 18 “Kegiatan yang belum jelas batasannya” bersaldo nol sepanjang 2022–2024 sehingga "
                    "rasionya tidak terdefinisi dan tidak dapat dipilih."),
            html.Li("Rasio NPL/NPF = 100 × Σ saldo bermasalah / Σ saldo kredit (berbobot saldo). Pertumbuhan YoY "
                    "membandingkan bulan kalender yang sama setahun sebelumnya; pembanding 2021 diambil dari edisi "
                    "Desember 2021 walau di luar rentang layar."),
            html.Li("Dekomposisi G5 (titik tengah): efek dalam sektor = Σ ½(w₀+w₁)(r₁−r₀); efek komposisi = "
                    "Σ ½(r₀+r₁)(w₁−w₀); jumlah keduanya = R₁−R₀ dalam poin persentase (pp)."),
            html.Li(f"Bulan tumpang tindih antaredisi memakai edisi paling mutakhir. {META['overlaps_checked']} "
                    f"observasi tumpang tindih diperiksa; {META['revised_overlaps']} berbeda. Sel hilang dalam panel: "
                    f"{META['missing_rows']}."),
            html.Li(f"Satuan sumber Rp miliar, ditampilkan Rp triliun (÷ 1.000; “T” = triliun). Snapshot SQLite "
                    f"{META['snapshot_hash'][:16]}…, data terakhir {fmt.month_long(LAST)}."),
            html.Li("Tabel audit: kolom Sumber = edisi OJK · sel kredit/NPL; “t−12” = bulan yang sama setahun "
                    "sebelumnya; Status membandingkan rasio dengan t−12. Tab masuk ke tabel, tombol panah berpindah sel."),
            html.Li("Lencana pada kartu KPI membandingkan bulan akhir dengan bulan yang sama setahun sebelumnya. "
                    "Hijau = membaik (kredit naik; saldo atau rasio bermasalah turun), merah = memburuk."),
        ]),
    ]),
    html.Details(className="explain", children=[
        html.Summary([ic("database"), "Sumber resmi (4 edisi OJK)"]),
        html.Ul(SOURCE_ITEMS, className="method__list"),
    ]),
    html.P(["Kode, ETL, dan laporan: ", html.A("GitHub", href=REPO_URL, target="_blank", rel="noopener"),
            " · ", html.A("Laporan PDF", href=REPORT_URL, target="_blank", rel="noopener"),
            ". Data deskriptif; tidak menyatakan sebab ekonomi. Proyek kelompok Visualisasi Data dan Informasi, "
            "Universitas Sebelas April."], className="card__sub method__foot"),
])

main = html.Main(className="main", id="main", children=[
    topbar,
    html.Div(className="canvas", children=[
        head,
        html.P(id="range-note", className="note", role="status"),
        empty_state,
        kpis,
        html.Div(id="live", className="sr-only", **{"aria-live": "polite", "aria-atomic": "true"}),
        html.Div(className="row2", children=[sector_panel, flow_panel]),
        audit,
        analytics,
        method,
    ]),
])

dash_app.layout = html.Div(className="shell", children=[
    html.A("Lewati ke konten", href="#main", className="skip"),
    dcc.Store(id="motion", data={"reduce": False}),
    dcc.Store(id="kpi-store"),
    dcc.Store(id="kpi-anim"),
    sidebar, main, pop_sectors, pop_period,
    html.Div(className="scrim", id="scrim"),
    html.Div(id="toast", className="toast", role="status", **{"aria-live": "polite"}),
])


# ------------------------------------------------------------------ callbacks
@dash_app.callback(Output("sectors", "options"), Input("sector-search", "value"))
def filter_sector_options(q):
    if not q:
        return SECTOR_OPTS
    q = q.strip().lower()
    return [o for o in SECTOR_OPTS if q in o["label"].lower() or q in P.short[o["value"]].lower()]


def _clamp_shift(a, b, k):
    i, j = MONTHS.index(a), MONTHS.index(b)
    if i > j:
        i, j = j, i
    k = max(-i, min(k, len(MONTHS) - 1 - j))
    return MONTHS[i + k], MONTHS[j + k]


@dash_app.callback(
    Output("sectors", "value"), Output("m-from", "value"), Output("m-to", "value"),
    Output("metric", "value"), Output("sector-search", "value"),
    Input("btn-all", "n_clicks"), Input("btn-none", "n_clicks"), Input("btn-empty-all", "n_clicks"),
    Input("btn-reset", "n_clicks"), Input("shift-back", "n_clicks"), Input("shift-fwd", "n_clicks"),
    Input("preset-12", "n_clicks"), Input("preset-24", "n_clicks"), Input("preset-all", "n_clicks"),
    State("sectors", "value"), State("sectors", "options"), State("m-from", "value"), State("m-to", "value"),
    prevent_initial_call=True)
def control_buttons(_a, _n, _e, _r, _b, _f, _p12, _p24, _pa, current, visible, m_from, m_to):
    t = ctx.triggered_id
    nu = no_update
    if t == "btn-reset":
        return list(P.sectors), DEFAULT_START, DEFAULT_END, DEFAULT_METRIC, ""
    if t == "btn-empty-all":
        return list(P.sectors), nu, nu, nu, ""
    if t in ("shift-back", "shift-fwd"):
        a, b = _clamp_shift(m_from or DEFAULT_START, m_to or DEFAULT_END, -1 if t == "shift-back" else 1)
        return nu, a, b, nu, nu
    if t == "preset-12":
        return nu, MONTHS[-12], LAST, nu, nu
    if t == "preset-24":
        return nu, DEFAULT_START, DEFAULT_END, nu, nu
    if t == "preset-all":
        return nu, MONTHS[0], LAST, nu, nu
    vis = [o["value"] for o in (visible or [])]
    cur = set(current or [])
    if t == "btn-all":
        return P.normalize(cur | set(vis)), nu, nu, nu, nu
    if t == "btn-none":
        return P.normalize(cur - set(vis)), nu, nu, nu, nu
    return nu, nu, nu, nu, nu


def fig_meta(r):
    return f"Periode {r['period']} · Satuan: {r['unit']} · {SOURCE_NOTE}"


def _norm(m_from, m_to, metric):
    m_from = m_from if m_from in MONTHS else DEFAULT_START
    m_to = m_to if m_to in MONTHS else DEFAULT_END
    metric = metric if metric in METRICS else DEFAULT_METRIC
    swapped = m_from > m_to
    if swapped:
        m_from, m_to = m_to, m_from
    return m_from, m_to, metric, swapped


def audit_rows(sectors, start, end, metric, query=""):
    rows = []
    exp = exposure_frame().set_index(["month", "sector_id"])

    def status(r1, r0):
        if r1 is None or r0 is None:
            return "—"
        d = r1 - r0
        if abs(d) < 0.005:
            return "● Tetap"
        return f"● {'Memburuk' if d > 0 else 'Membaik'} {fmt.num(d, 2, True)} pp"
    for m in month_range(start, end):
        a = P.aggregate(sectors, m)
        prev = add_months(m, -12)
        a0 = P.aggregate(sectors, prev)
        rows.append({"Bulan": fmt.month_short(m), "Sektor": "Agregat pilihan",
                     "credit": a["C"].value, "npl": a["B"].value, "ratio": a["R"].value,
                     "credit_prev": a0["C"].value, "Status": status(a["R"].value, a0["R"].value),
                     "Sumber": f"Σ {len(sectors)} sektor", "_m": m, "_o": -1})
        for s in sectors:
            b = P.aggregate([s], m)
            b0 = P.aggregate([s], prev)
            e = exp.loc[(m, s)]
            rows.append({"Bulan": fmt.month_short(m), "Sektor": P.names[s],
                         "credit": b["C"].value, "npl": b["B"].value, "ratio": b["R"].value,
                         "credit_prev": b0["C"].value, "Status": status(b["R"].value, b0["R"].value),
                         "Sumber": f"{e.source_id} · {e.cell_credit.split('!')[-1]}/{e.cell_npl.split('!')[-1]}"
                                   + (f" · catatan {e.notes}" if isinstance(e.notes, str) else ""),
                         "_m": m, "_o": P.sectors.index(s)})
    df = pd.DataFrame(rows).sort_values(["_m", "_o"], ascending=[False, True])
    if query:
        q = query.strip().lower()
        df = df[df["Bulan"].str.lower().str.contains(q, regex=False)
                | df["Sektor"].str.lower().str.contains(q, regex=False)]
    out = pd.DataFrame({
        "Bulan": df["Bulan"], "Sektor": df["Sektor"],
        "Kredit (Rp miliar)": df["credit"].map(lambda v: fmt.num(v, 3)),
        "Bermasalah (Rp miliar)": df["npl"].map(lambda v: fmt.num(v, 3)),
        "Rasio (%)": df["ratio"].map(lambda v: fmt.num(v, 2)),
        "Kredit t−12 (Rp miliar)": df["credit_prev"].map(lambda v: fmt.num(v, 3)),
        "Status": df["Status"],
        "Sumber": df["Sumber"],
    })
    main_col = {"credit": "Kredit (Rp miliar)", "npl": "Bermasalah (Rp miliar)", "ratio": "Rasio (%)"}[metric]
    order = ["Bulan", "Sektor", main_col] + [c for c in out.columns if c not in ("Bulan", "Sektor", main_col)]
    out = out[order]
    cols = [{"name": c, "id": c} for c in order]
    numeric = [c for c in order if c not in ("Bulan", "Sektor", "Status", "Sumber")]
    return out.to_dict("records"), cols, numeric


@dash_app.callback(
    Output("audit-table", "data"), Output("audit-table", "columns"),
    Output("audit-table", "style_cell_conditional"), Output("audit-table", "page_current"),
    Input("m-from", "value"), Input("m-to", "value"), Input("sectors", "value"), Input("metric", "value"),
    Input("audit-search", "value"))
def update_audit(m_from, m_to, sectors, metric, query):
    m_from, m_to, metric, _ = _norm(m_from, m_to, metric)
    s = P.normalize(sectors or [])
    if not s:
        return [], [], [], 0
    data, cols, numeric = audit_rows(s, m_from, m_to, metric, query or "")
    return data, cols, num_cols(numeric), 0


def badge(value, kind, good_when_up=True):
    """Lencana perubahan YoY: teks + kelas arah (naik/turun) dan makna (baik/buruk)."""
    if value is None:
        return "—", "badge badge--na"
    txt = fmt.pp_short(value) if kind == "pp" else fmt.pct(value, 1, True)
    if abs(value) < 1e-9:
        return txt, "badge badge--flat"
    up = value > 0
    good = up == good_when_up
    return txt, f"badge {'badge--good' if good else 'badge--bad'} {'badge--up' if up else 'badge--down'}"


@dash_app.callback(
    Output("kpi-store", "data"),
    *[Output(f"kpi{i}-sr", "children") for i in range(1, 4)],
    *[Output(f"kpi{i}-badge", "children") for i in range(1, 4)],
    *[Output(f"kpi{i}-badge", "className") for i in range(1, 4)],
    *[Output(f"kpi{i}-foot", "children") for i in range(1, 4)],
    *[Output(f"kpi{i}-sub", "children") for i in range(1, 4)],
    *[Output(f"mini{i}-{k}", "children") for i in range(4, 8) for k in ("val", "sub", "st")],
    *[Output(f"mini{i}-st", "className") for i in range(4, 8)],
    Output("sum-sub", "children"), Output("g1-big-sr", "children"), Output("g1-label", "children"),
    *[Output(g, "figure") for g in ("g1", "g2", "g3", "g4", "g5")],
    *[Output(f"G{i}-title", "children") for i in range(1, 6)],
    *[Output(f"G{i}-text", "children") for i in range(1, 6)],
    *[Output(f"G{i}-meta", "children") for i in range(1, 6)],
    Output("g3-legend", "children"),
    Output("g2-table", "data"), Output("g2-table", "columns"), Output("g2-table", "style_cell_conditional"),
    Output("g5-table", "data"), Output("g5-table", "columns"), Output("g5-table", "style_cell_conditional"),
    Output("empty", "hidden"), Output("range-note", "children"), Output("scope-line", "children"),
    Output("period-label", "children"), Output("sector-count", "children"),
    Output("nav-sector-count", "children"), Output("live", "children"),
    Input("m-from", "value"), Input("m-to", "value"), Input("sectors", "value"), Input("metric", "value"),
    State("motion", "data"))
def update(m_from, m_to, sectors, metric, motion):
    reduce = bool((motion or {}).get("reduce"))
    m_from, m_to, metric, swapped = _norm(m_from, m_to, metric)
    note = "“Dari” jatuh setelah “Sampai”; rentang dibaca terbalik secara otomatis." if swapped else ""
    s = P.normalize(sectors or [])
    count = f"{len(s)}/{len(P.sectors)}"
    period = (f"{fmt.month_short(m_from)} – {fmt.month_short(m_to)}" if m_from != m_to
              else fmt.month_short(m_to))
    sel = selection_label(P, s) if s else "tanpa sektor"
    scope = f"Bank umum · {sel} · data OJK s.d. {fmt.month_short(LAST)}"
    prev = add_months(m_to, -12)
    if not s:
        blank = {"data": [], "layout": {"xaxis": {"visible": False}, "yaxis": {"visible": False}, "height": 200,
                                        "paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)",
                                        "annotations": [{"text": "Pilih minimal satu sektor", "showarrow": False,
                                                         "xref": "paper", "yref": "paper", "x": .5, "y": .5}]}}
        kd = {"values": [{"id": i, "v": None} for i in ("kpi1-num", "kpi2-num", "kpi3-num", "g1-big")],
              "reduce": reduce}
        msg = "Tidak ada sektor dipilih"
        return (kd, *[msg] * 3, *["—"] * 3, *["badge badge--na"] * 3, *["Pilih sektor"] * 3, *[msg] * 3,
                *(["—", "", ""] * 4), *["mini__st"] * 4, msg, msg, msg,
                *[blank] * 5, *[msg] * 5, *["Gunakan tombol “Pilih semua sektor”."] * 5, *[""] * 5, [],
                [], [], [], [], [], [], False, note, scope, period, count, "0", msg)

    a1 = P.aggregate(s, m_to)
    a0y = P.aggregate(s, prev)
    g = P.yoy_growth(s, m_to)
    dr = P.ratio_change_yoy(s, m_to)
    dB = (None if a1["B"].value is None or not a0y["B"].value
          else 100 * (a1["B"].value / a0y["B"].value - 1))
    b1, c1 = badge(g.value, "pct", True)
    b2, c2 = badge(dB, "pct", False)
    b3, c3 = badge(dr.value, "pp", False)
    subs = [f"Rp triliun · {fmt.month_short(m_to)}", f"NPL/NPF · {fmt.month_short(m_to)}",
            f"Berbobot saldo · {fmt.month_short(m_to)}"]
    foots = ["Lihat tren saldo", "Lihat peringkat sektor", "Lihat dekomposisi"]

    # kartu mini ringkasan sektor
    t = P.sector_table(s, m_to)
    rk = P.ranking(s, m_to, "ratio")
    lead = rk.iloc[0] if len(rk) else None
    ok = t[t.growth_yoy.notna() & t.dratio_yoy.notna()]
    n_both = int(((ok.growth_yoy > 0) & (ok.dratio_yoy > 0)).sum())
    minis = [
        (fmt.pct(g.value, 2, True) if g.ok else "Tidak tersedia", f"vs {fmt.month_short(prev)}",
         (("Naik" if g.value > 0 else "Turun") if g.ok else (g.reason or "")),
         ("mini__st " + ("is-good" if g.value > 0 else "is-bad")) if g.ok else "mini__st"),
        (fmt.pp_short(dr.value) if dr.ok else "Tidak tersedia", f"vs {fmt.month_short(prev)}",
         (("Membaik" if dr.value < 0 else "Memburuk" if dr.value > 0 else "Tetap") if dr.ok else (dr.reason or "")),
         ("mini__st " + ("is-good" if dr.value <= 0 else "is-bad")) if dr.ok else "mini__st"),
        (fmt.pct(lead["ratio"]) if lead is not None else "—", lead["short"] if lead is not None else "",
         "Saldo kecil" if lead is not None and lead["credit"] < 1000 else "", "mini__st is-muted"),
        (f"{n_both} dari {len(ok)}", "sektor",
         "Perlu dicermati" if n_both else "Tidak ada", "mini__st " + ("is-bad" if n_both else "is-good")),
    ]
    mini_out = [x for m in minis for x in m[:3]]
    mini_cls = [m[3] for m in minis]

    r1 = g1_trend(P, s, m_from, m_to, metric, reduce, height=206, compact=True)
    r2 = g2_rank(P, s, m_to, metric, reduce)
    r3 = g3_heatmap(P, s, m_from, m_to, reduce)
    r4 = g4_scatter(P, s, m_to, reduce)
    r5 = g5_waterfall(P, s, m_from, m_to, reduce)
    rs = [r1, r2, r3, r4, r5]
    endv = P.metric(s, m_to, metric).value
    big = ({"id": "g1-big", "v": endv, "d": 2, "pre": "", "suf": "%"} if metric == "ratio" else
           {"id": "g1-big", "v": None if endv is None else endv / 1000, "d": 2, "pre": "Rp", "suf": " T"})
    kd = {"values": [
        {"id": "kpi1-num", "v": None if not a1["C"].ok else a1["C"].value / 1000, "d": 2, "pre": "Rp", "suf": " T"},
        {"id": "kpi2-num", "v": None if not a1["B"].ok else a1["B"].value / 1000, "d": 2, "pre": "Rp", "suf": " T"},
        {"id": "kpi3-num", "v": a1["R"].value, "d": 2, "pre": "", "suf": "%"},
        big,
    ], "reduce": reduce}
    sr = [f"Saldo kredit {fmt.triliun(a1['C'].value)} pada {fmt.month_long(m_to)}; YoY {b1}",
          f"Saldo bermasalah {fmt.triliun(a1['B'].value)} pada {fmt.month_long(m_to)}; YoY {b2}",
          f"Rasio NPL/NPF {fmt.pct(a1['R'].value)} pada {fmt.month_long(m_to)}; YoY "
          + (fmt.pp(dr.value) if dr.ok else "tidak tersedia")]
    big_sr = f"{METRICS[metric]} {fmt.month_long(m_to)}: " + (fmt.pct(endv) if metric == "ratio" else fmt.triliun(endv))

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
    g2_names = ["#", "Lapangan usaha", "Saldo kredit (Rp triliun)", "Saldo bermasalah (Rp triliun)",
                "Rasio NPL/NPF (%)"]
    g2_cols = [{"name": c, "id": c} for c in g2_names]
    g2_style = num_cols([c for c in g2_names if c != "Lapangan usaha"])

    d = r5["decomp"]
    g5_names = ["Lapangan usaha", "Bobot awal (%)", "Bobot akhir (%)", "Rasio awal (%)", "Rasio akhir (%)",
                "Efek dalam sektor (pp)", "Efek komposisi (pp)"]
    if d.get("ok"):
        det = d["detail"].sort_values("total", key=lambda x: x.abs(), ascending=False)
        g5_data = [dict(zip(g5_names, [r["name"], fmt.num(r["w0"], 2), fmt.num(r["w1"], 2), fmt.num(r["r0"], 2),
                                        fmt.num(r["r1"], 2), fmt.num(r["within"], 3, True),
                                        fmt.num(r["mix"], 3, True)])) for _, r in det.iterrows()]
        g5_data.append(dict(zip(g5_names, ["Jumlah", "100,00", "100,00", fmt.num(d["R0"], 2), fmt.num(d["R1"], 2),
                                            fmt.num(d["within"], 3, True), fmt.num(d["mix"], 3, True)])))
    else:
        g5_data = []
    g5_cols = [{"name": c, "id": c} for c in g5_names]
    g5_style = num_cols(g5_names[1:])

    live = f"Diperbarui. {sr[2]}. {r1['title']}."
    return (kd, *sr, b1, b2, b3, c1, c2, c3, *foots, *subs, *mini_out, *mini_cls,
            f"{fmt.month_long(m_to)} · {count} sektor dipilih", big_sr,
            f"{METRICS[metric]} · {fmt.month_short(m_to)}",
            *[r["fig"] for r in rs], *[r["title"] for r in rs], *[r["text"] for r in rs],
            *[fig_meta(r) for r in rs], legend, g2_data, g2_cols, g2_style, g5_data, g5_cols, g5_style,
            True, note, scope, period, count, str(len(s)), live)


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
