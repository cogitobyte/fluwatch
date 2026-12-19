"""One place for session-state defaults, plus helpers that keep widget values across pages.

Why the helpers: in a multipage Streamlit app a widget's value is forgotten when you leave its page.
So every setting lives in a permanent key (e.g. "threshold"), and the widget uses a separate key
("_w_threshold") that is re-seeded from the permanent key each time the widget is drawn.
"""
import streamlit as st

import guidance as G
from data import DEFAULT_STATE

DEFAULTS = {
    "active_state": DEFAULT_STATE,          # the state the Overview shows (header selector)
    "service_area": [DEFAULT_STATE],        # Settings: may hold several states; Overview uses the first
    "view": "Facility",                     # header switch: Facility | Public
    "threshold_pct": int(G.WATCH_P_HIGH_H2 * 100),   # Settings: "watch closely" threshold, in %
    "groups": list(G.GROUPS),               # Settings: recipient groups
    "workspace": "Demo Health System",      # Settings: workspace name
    "alert_log": [],                        # Alerts: drafted / approved alerts (newest first)
    "ticks": {},                            # Overview: checklist ticks {item key: True/False}
    "alert_prefill": None,                  # Overview "Draft an alert" -> states to preselect
}


def init(states):
    """Create missing keys with their defaults (runs on every page load, cheap)."""
    for k, v in DEFAULTS.items():
        if k not in st.session_state:
            st.session_state[k] = list(v) if isinstance(v, list) else (dict(v) if isinstance(v, dict) else v)
    # keep the saved states valid if the data changes
    if st.session_state.active_state not in states:
        st.session_state.active_state = DEFAULT_STATE if DEFAULT_STATE in states else states[0]
    st.session_state.service_area = [s for s in st.session_state.service_area if s in states] or \
        [st.session_state.active_state]


def threshold():
    return st.session_state.threshold_pct / 100


# ---------------------------------------------------------------------------
# Widget <-> permanent key binding
# ---------------------------------------------------------------------------
def _copy(wkey, key, keep_if_none):
    value = st.session_state[wkey]
    if value is None and keep_if_none:          # e.g. segmented control clicked off: keep the old value
        st.session_state[wkey] = st.session_state[key]
        return
    st.session_state[key] = value
    if key == "active_state":                   # the header state leads the service area
        set_value("active_state", value)
    if key == "service_area" and value:         # first service-area state becomes the active one
        set_value("active_state", value[0])


def bind(key, keep_if_none=False):
    """kwargs for a widget that should remember `key` across pages: st.selectbox(..., **bind("x"))."""
    wkey = "_w_" + key
    if wkey not in st.session_state or st.session_state.pop("_sync_" + key, False):
        st.session_state[wkey] = st.session_state[key]
    return dict(key=wkey, on_change=_copy, args=(wkey, key, keep_if_none))


def set_value(key, value):
    """Change a setting from code (e.g. a map click). Takes effect on the next run (call st.rerun())."""
    st.session_state[key] = value
    st.session_state["_sync_" + key] = True
    if key == "active_state":
        # the header state is the service area's MAIN (first) state: move it to the front if it is
        # already in the area, otherwise it replaces the old main state (it does not pile up)
        area = list(st.session_state.service_area)
        if value in area:
            area.remove(value)
        elif area:
            area.pop(0)
        st.session_state.service_area = [value] + area
        st.session_state["_sync_service_area"] = True


def bind_tick(item_key):
    """kwargs for a checklist checkbox whose tick is kept in st.session_state.ticks."""
    wkey = "_w_tick_" + item_key
    if wkey not in st.session_state:
        st.session_state[wkey] = st.session_state.ticks.get(item_key, False)
    return dict(key=wkey, on_change=_copy_tick, args=(wkey, item_key))


def _copy_tick(wkey, item_key):
    st.session_state.ticks[item_key] = st.session_state[wkey]
