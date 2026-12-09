"""Akses snapshot SQLite (read-only) dan cache per versi snapshot."""
from __future__ import annotations

import os
import sqlite3
from functools import lru_cache
from pathlib import Path

import pandas as pd

from .metrics import Panel

DB_PATH = Path(os.environ.get("ATLAS_DB", Path(__file__).resolve().parents[1] / "data" / "atlas.sqlite"))


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro&immutable=1", uri=True, check_same_thread=False)


@lru_cache(maxsize=1)
def meta() -> dict:
    with _connect() as con:
        return dict(con.execute("SELECT key, value FROM meta").fetchall())


@lru_cache(maxsize=2)
def _load(snapshot_hash: str) -> dict:
    with _connect() as con:
        exp = pd.read_sql_query(
            "SELECT e.month, e.sector_id, e.credit, e.npl, e.source_id, e.cell_credit, e.cell_npl, "
            "e.notes, e.in_panel FROM exposure e JOIN sector s USING(sector_id) "
            "WHERE s.scope='lapangan_usaha'", con)
        sectors = pd.read_sql_query("SELECT * FROM sector ORDER BY sort_order", con)
        sources = pd.read_sql_query("SELECT * FROM source ORDER BY source_id", con)
    return {"exposure": exp, "sectors": sectors, "sources": sources}


def bundle() -> dict:
    return _load(meta()["snapshot_hash"])


@lru_cache(maxsize=1)
def panel() -> Panel:
    b = bundle()
    sec = b["sectors"]
    sel = sec[(sec.scope == "lapangan_usaha") & (sec.in_selection == 1)]
    return Panel.from_frame(b["exposure"], list(sel.sector_id),
                            names=dict(zip(sec.sector_id, sec.name_id)),
                            short=dict(zip(sec.sector_id, sec.short_name)),
                            panel_start=meta()["panel_start"], panel_end=meta()["panel_end"])


def sources() -> pd.DataFrame:
    return bundle()["sources"]


def exposure_frame() -> pd.DataFrame:
    return bundle()["exposure"]
