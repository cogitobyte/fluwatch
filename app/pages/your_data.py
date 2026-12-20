"""Your data: workspace, add one week / upload a file, data check, full history (UI_SPEC_V4.md section 5).

The engine does the checking and storing (src/hospital.py Workspace.upload / add_week); this page only
collects the input and shows the result.
"""
from datetime import date

import streamlit as st

import components as K
import data_in as DI
import theme as T
import workspace_state as W
from src import config as C
from src import demo as DM
from src import hospital as H

ws = W.current()
series = ws.series() if ws is not None else None
K.header("Your data", ws, series["week_start_date"].iloc[-1] if series is not None else None)

# ---------------------------------------------------------------- workspace card
left, right = st.columns(2)
with left, st.container(key="wcard_workspace"):
    st.html("<div class='fw-title'>Your hospital</div>"
            f"<div class='fw-small'>{'Open: <b>' + K.esc(ws.name) + '</b>' if ws else 'No hospital open yet.'}</div>")
    with st.form("open_ws", border=False):
        name = st.text_input("Hospital name", placeholder="e.g. City General Hospital", label_visibility="collapsed")
        if st.form_submit_button("Open or create", type="primary") and name.strip():
            W.open_workspace(W.create_workspace(name.strip()))
            st.rerun()
    st.html("<div class='fw-label' style='margin-top:6px'>Or load a demo hospital</div>")
    with st.container(horizontal=True):
        for key, d in DM.DEMOS.items():
            if st.button(d["name"], key=f"demo_{key}"):
                W.load_demo(key)
                st.rerun()

# ---------------------------------------------------------------- add data card
with right, st.container(key="wcard_add"):
    st.html("<div class='fw-title'>Add data</div>"
            "<div class='fw-small'>Weekly totals only, never patient data.</div>")
    tabs = ["Add one week", "Upload file"]
    t_week, t_file = st.tabs(tabs, default=st.session_state.pop("your_data_tab", None) or tabs[0])
    with t_week:
        with st.form("one_week", border=False):
            wk = st.date_input("Week starting", value=date.today(), format="YYYY-MM-DD")
            a, b = st.columns(2)
            fl = a.number_input("Flu-like visits", min_value=0, step=1)
            tot = b.number_input("Total visits", min_value=0, step=1)
            if st.form_submit_button("Add this week", type="primary", disabled=ws is None):
                ws.add_week(wk.isoformat(), int(fl), int(tot))
                st.rerun()
    with t_file:
        st.html("<div class='fw-small' style='font-size:15px'>Drop a CSV or Excel file, see a preview, then "
                "FluWatch checks it and learns your normal.</div>")
        with st.container(horizontal=True):
            if st.button("Upload a file →", type="primary", key="open_upload"):
                DI.open_step1()
            st.download_button("Download template", (C.TEMPLATES_DIR / "hospital_weekly_template.csv").read_bytes(),
                               "hospital_weekly_template.csv", "text/csv")
        st.html("<div class='fw-small'>Columns: <b>week_start</b> (date) · <b>flu_like_visits</b> · "
                "<b>total_visits</b>. One row per week.</div>")
    if ws is None:
        st.html("<div class='fw-small'>Open or create a hospital first.</div>")

if ws is None:
    K.footer(None)
    st.stop()

# ---------------------------------------------------------------- data check card
report = ws.checks()
with st.container(key="wcard_check"):
    chip, bg, fg = K.check_status(report)
    st.html(f"<div style='display:flex;align-items:center;gap:14px;flex-wrap:wrap'>"
            f"<span class='fw-title' style='margin:0'>Data check</span>"
            f"{K.pill(chip, bg, fg, extra='font-size:16px;padding:8px 18px;font-weight:700')}</div>")
    if report is None:
        st.html("<div class='fw-small'>Add a week or upload a file to run the checks.</div>")
    elif report.blocking or report.warnings:
        st.html(K.check_rows(report))
        if not report.ok:
            st.html("<div class='fw-small'>No forecast until the red items are fixed. Upload a corrected file.</div>")
    else:
        st.html(f"<div class='fw-small'>All checks passed: {len(series)} weeks, last week "
                f"{K.day(series['week_start_date'].iloc[-1])}.</div>")

# ---------------------------------------------------------------- history card
f, bt, feat = W.results(ws)
if feat is not None:
    with st.container(key="wcard_history"):
        st.html("<div class='fw-title'>Your history</div>"
                "<div class='fw-small'>Weekly flu-like share with your lines. Estimated lines are dashed.</div>")
        st.plotly_chart(K.full_chart(feat, f, series), width="stretch", config={"displayModeBar": False})
        if bt is not None:
            st.html(f"<div style='font-size:15px'><b>How FluWatch would have done for you.</b> {K.esc(bt.headline)}</div>")
            strip = K.backtest_strip(bt)
            if strip is not None:
                st.plotly_chart(strip, width="stretch", config={"displayModeBar": False})
            st.html(f"<div class='fw-small'>{K.esc(bt.model_note)}</div>")

K.footer(ws)
