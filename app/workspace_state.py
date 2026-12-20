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


from src import storage as S     # noqa: E402

_FILES = ("weekly.csv", "checks.json", "profile.json")         # the files the forecast depends on


def store():
    """Where this visitor's workspaces live.
    Local: data/hospitals/ on disk (as before).
    Cloud (FLUWATCH_CLOUD=1 or Streamlit Community Cloud): a MemoryStore in THIS visitor's session only,
    so nothing is written to disk and visitors never see each other's data."""
    if not S.cloud_mode():
        return S.DiskStore(C.HOSPITALS_DIR)
    if "_fluwatch_store" not in st.session_state:
        st.session_state["_fluwatch_store"] = S.MemoryStore()
    return st.session_state["_fluwatch_store"]


def open_workspace(ws):
    """Remember `ws` as the open hospital for this browser session."""
    st.session_state.hospital_slug, st.session_state.hospital_name = ws.slug, ws.name


def create_workspace(name):
    """A new (or existing, same name) hospital workspace in this visitor's store."""
    return H.Workspace.create(name, store=store())


def load_demo(key):
    """One click: a fresh demo workspace (pinned to its country-level snapshot), then open it.
    data/demo/ is only read; the copy goes into this visitor's store."""
    open_workspace(DM.load_demo(key, store=store()))


def current():
    """The open Workspace, or None."""
    slug = st.session_state.get("hospital_slug")
    st_ = store()
    if not slug or not st_.exists(slug, "profile.json"):
        return None
    return H.Workspace.open(slug, store=st_)


@st.cache_data(show_spinner=False, max_entries=32)
def _run(_ws, store_id, slug, version):
    """Cached on (store id, slug, file versions). The store id is unique per cloud visitor, so one visitor's
    results are never served to another. `_ws` (leading underscore) is not hashed by Streamlit."""
    ws = _ws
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
    return _run(ws, ws.store.id, ws.slug, ws.store.version(ws.slug, _FILES))
