"""Tema kustom monokrom Atlas Kredit Indonesia (Plotly + token CSS).

Semua warna memiliki kanal R = G = B. Token yang sama dipakai di
assets/style.css (sebagai CSS custom properties) dan laporan PDF.
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

WHITE = "#FFFFFF"
SURFACE = "#F5F5F5"
INK = "#161616"
INK_2 = "#555555"
RULE = "#D6D6D6"
MID = "#8A8A8A"

# 5 kelas heatmap, terang -> gelap
HEAT_GRAYS = ["#F5F5F5", "#D6D6D6", "#A3A3A3", "#5E5E5E", "#161616"]
HEAT_TEXT = [INK, INK, INK, WHITE, WHITE]

FONT = "Inter, system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
DASHES = ["solid", "dash", "dot", "dashdot", "longdash"]
SYMBOLS = ["circle", "square", "diamond", "triangle-up", "x"]

TOKENS = {
    "--c-bg": WHITE, "--c-surface": SURFACE, "--c-ink": INK, "--c-ink-2": INK_2,
    "--c-rule": RULE, "--c-mid": MID, "--radius": "4px",
    "--font": FONT,
}

TRANSITION_MS = 220


def _template() -> go.layout.Template:
    t = go.layout.Template()
    t.layout = go.Layout(
        font=dict(family=FONT, size=13, color=INK),
        paper_bgcolor=WHITE, plot_bgcolor=WHITE,
        colorway=[INK, INK_2, MID, "#BDBDBD"],
        margin=dict(l=8, r=16, t=8, b=8),
        hoverlabel=dict(bgcolor=INK, bordercolor=INK, font=dict(family=FONT, color=WHITE, size=12)),
        xaxis=dict(showgrid=False, zeroline=False, linecolor=INK, linewidth=1, ticks="outside",
                   tickcolor=INK, ticklen=4, tickfont=dict(color=INK_2, size=12),
                   title=dict(font=dict(color=INK_2, size=12)), automargin=True),
        yaxis=dict(showgrid=True, gridcolor=RULE, gridwidth=1, zeroline=False, linecolor=RULE,
                   tickfont=dict(color=INK_2, size=12), title=dict(font=dict(color=INK_2, size=12)),
                   automargin=True),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, font=dict(size=12, color=INK_2)),
        separators=",.",  # desimal koma, ribuan titik
        hovermode="closest",
        dragmode=False,
    )
    t.data.scatter = [go.Scatter(line=dict(color=INK, width=2), marker=dict(color=INK, size=7))]
    t.data.bar = [go.Bar(marker=dict(color=INK, line=dict(width=0)))]
    return t


pio.templates["atlas"] = _template()
pio.templates.default = "atlas"


def css_variables() -> str:
    return ":root{" + ";".join(f"{k}:{v}" for k, v in TOKENS.items()) + "}"
