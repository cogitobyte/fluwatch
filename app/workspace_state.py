"""Which hospital is open, and the (cached) engine results for it. Shared by the hospital-flow pages.

The engine (src/hospital.py) does all the work; this file only remembers the open workspace in the session
and caches the results so a page re-run (e.g. ticking a checkbox) doesn't recompute the forecast.
"""
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src import config as C      # noqa: E402
from src import demo as DM       # noqa: E402
from src import hospital as H    # noqa: E402


def open_workspace(ws):
    """Remember `ws` as the open hospital for this browser session."""
    st.session_state.hospital_slug, st.session_state.hospital_name = ws.path.name, ws.name


def load_demo(key):
    """One click: a fresh demo workspace (pinned to its country-level snapshot), then open it."""
    open_workspace(DM.load_demo(key))


def current():
    """The open Workspace, or None."""
    slug = st.session_state.get("hospital_slug")
    if not slug or not (C.HOSPITALS_DIR / slug / "profile.json").exists():
        return None
    return H.Workspace.open(slug)


def _stamp(ws):
    return tuple((ws.path / n).stat().st_mtime if (ws.path / n).exists() else 0
                 for n in ("weekly.csv", "checks.json", "profile.json"))


@st.cache_data(show_spinner=False)
def _run(path, stamp):
    ws = H.Workspace(Path(path))
    f = H.forecast_hospital(ws)
    bt = H.backtest_hospital(ws) if f.status == "forecast" else None
    feat = None
    series = ws.series()
    report = ws.checks()
    if series is not None and (report is None or report.ok):
        feat, _ = H.prepare(series, ws.national(int(series["yw"].iloc[-1])))
    return f, bt, feat


def results(ws):
    """(forecast, backtest or None, feature table or None) for the workspace; recomputed only when its files change."""
    return _run(str(ws.path), _stamp(ws))
