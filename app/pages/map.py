"""Map: where in the country is activity building?

Horizon switch -> US map (click a state to make it the service area) | States to watch.
"""
import streamlit as st

import charts as C
import data as D
import state as S
import style as UI

pred = D.load_predictions().copy()
pred["code"] = pred["state"].map(D.STATE_CODES)

HORIZONS = {"This week": ("band_now", "this week"), "Next week": ("pred_h1", "next week"),
            "In 2 weeks": ("pred_h2", "in 2 weeks")}
if "map_h" not in st.session_state:
    st.session_state.map_h = "Next week"
choice = st.segmented_control("Horizon", list(HORIZONS), key="map_h", label_visibility="collapsed") or "Next week"
col, words = HORIZONS[choice]

counts = pred[col].value_counts()
n = {b: int(counts.get(b, 0)) for b in D.BANDS}
headline = (f"{n['High']} state{'s' if n['High'] != 1 else ''} High {words}" if n["High"]
            else f"No state is High {words}; {n['Medium']} are Medium")

left, right = st.columns([2.3, 1], gap="medium")
with left:
    with st.container(key="card_map"):
        st.html(f"<div class='fw-section'>{headline}</div>"
                f"<div class='fw-muted'>{n['Low']} Low · {n['Medium']} Medium · {n['High']} High {words}. "
                "Grey states have older data. Click a state to open it.</div>")
        event = UI.show(C.us_map_figure(pred, col), key="usmap", on_select="rerun", selection_mode="points")

# a click on the map makes that state the service area
try:
    points = event.selection.points if event else []
except AttributeError:
    points = []
if points:
    p = points[0]
    clicked = D.CODE_TO_STATE.get(p.get("location")) or (p.get("customdata") or [None])[0]
    if clicked and clicked != st.session_state.active_state:
        S.set_value("active_state", clicked)
        st.rerun()

with right:
    with st.container(key="card_watch"):
        st.html("<div class='fw-section'>States to watch</div>"
                "<div class='fw-muted'>Highest chance of High in 2 weeks</div>")
        top = pred.sort_values("p_high_h2", ascending=False).head(8)
        rows = []
        for _, r in top.iterrows():
            stale = " <span class='fw-chip' style='background:#E5E7EB;color:#4B5563'>stale</span>" if r["stale"] else ""
            rows.append(f"<div class='fw-row'><span class='name'>{r['state']}{stale}</span>"
                        f"{UI.chip(D.band_or_none(r['pred_h2']))}<span class='num'>{D.pct(r['p_high_h2'])}</span></div>")
        st.html("".join(rows) + "<div class='fw-muted' style='margin-top:8px'>Chip: forecast band in 2 weeks.</div>")

with st.expander("Not shown on map"):
    unmapped = pred[pred["code"].isna()]
    if not unmapped.empty:
        st.html("<div class='fw-label'>No position on the US map</div>")
        st.dataframe(unmapped.assign(**{"Band": unmapped[col], "Data through": unmapped["date"].apply(D.fdate)})
                     [["state", "Band", "Data through"]].rename(columns={"state": "Area"}),
                     hide_index=True, width="stretch")
    stale = pred[pred["stale"]].sort_values("state")
    if not stale.empty:
        st.html("<div class='fw-label' style='margin-top:8px'>Stale: data older than the rest</div>"
                "<div class='fw-muted'>" + ", ".join(f"{s} ({D.fdate(d)})" for s, d in zip(stale["state"], stale["date"]))
                + "</div>")
