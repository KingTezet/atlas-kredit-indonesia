"""Tema kustom Atlas Kredit Indonesia (Plotly + token CSS).

Palet, radius, dan proporsi diambil langsung dari referensi desain pemilik
(dashboard keuangan hijau). Token yang sama ada di assets/style.css dan
dipakai laporan PDF.
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

WHITE = "#FFFFFF"
CANVAS = "#F7F7F7"      # bidang konten
SURFACE = "#F9F9F9"     # kepala tabel, kartu mini, kaki kartu
INK = "#1A1A1A"         # teks utama
INK_2 = "#6B6B6B"       # teks sekunder
RULE = "#EAEAEA"        # garis tipis
MID = "#A8A8A8"
GREEN = "#04693E"       # aksen utama (kartu saldo, tombol aktif)
GREEN_2 = "#1A9658"     # sorotan gradien kartu hijau
GREEN_SOFT = "#DDEAE1"  # batang/area muda
GREEN_BG = "#E6F4EC"    # latar lencana positif
RED = "#D64545"
RED_BG = "#FDECEC"
LAVENDER = "#EEEBFE"    # kotak ikon kartu putih
TOOLTIP = "#262626"

# 5 kelas heatmap rasio, muda -> tua (hijau berurutan, satu rona)
HEAT_COLORS = ["#EEF5F1", "#C9E3D3", "#86C3A1", "#2E8F5E", "#04512F"]
HEAT_TEXT = [INK, INK, INK, WHITE, WHITE]
HEAT_GRAYS = HEAT_COLORS  # nama lama, dipakai laporan

FONT = "Inter, system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"

TOKENS = {
    "--c-bg": WHITE, "--c-canvas": CANVAS, "--c-surface": SURFACE, "--c-ink": INK, "--c-ink-2": INK_2,
    "--c-rule": RULE, "--c-green": GREEN, "--c-green-2": GREEN_2, "--c-green-bg": GREEN_BG,
    "--c-red": RED, "--radius-card": "16px", "--radius-ctl": "10px", "--font": FONT,
}

TRANSITION_MS = 200


def _template() -> go.layout.Template:
    t = go.layout.Template()
    t.layout = go.Layout(
        font=dict(family=FONT, size=12, color=INK_2),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        colorway=[GREEN, "#7FB89A", INK_2, MID],
        margin=dict(l=8, r=12, t=8, b=8),
        hoverlabel=dict(bgcolor=TOOLTIP, bordercolor=TOOLTIP, align="left",
                        font=dict(family=FONT, color=WHITE, size=12)),
        xaxis=dict(showgrid=False, zeroline=False, showline=False, ticks="",
                   tickfont=dict(color=INK_2, size=12), title=dict(font=dict(color=INK_2, size=12)),
                   automargin=True),
        yaxis=dict(showgrid=True, gridcolor="#EFEFEF", gridwidth=1, zeroline=False, showline=False,
                   tickfont=dict(color=INK_2, size=12), title=dict(font=dict(color=INK_2, size=12)),
                   automargin=True),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, font=dict(size=12, color=INK_2)),
        separators=",.",  # desimal koma, ribuan titik
        hovermode="closest",
        dragmode=False,
    )
    t.data.scatter = [go.Scatter(line=dict(color=GREEN, width=2.25), marker=dict(color=GREEN, size=7))]
    t.data.bar = [go.Bar(marker=dict(color=GREEN, line=dict(width=0)))]
    return t


pio.templates["atlas"] = _template()
pio.templates.default = "atlas"


def css_variables() -> str:
    return ":root{" + ";".join(f"{k}:{v}" for k, v in TOKENS.items()) + "}"
