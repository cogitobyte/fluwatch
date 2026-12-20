"""Data in: 1 Upload -> 2 Check & learn -> 3 Forecast (the existing Forecast page).

Step 1  a drop box (the real uploader) and two sample files (the demo hospitals' CSVs). Picking one shows a
        preview checked with the engine's own rules; NOTHING is saved until "Upload this file ->".
          - a sample chip loads exactly like the demo buttons (src/demo.load_demo: same workspace, pinned
            country-level snapshot, demo settings, demo backtest model)
          - a dropped file is always a normal user file (even a downloaded sample). It merges into an open
            non-demo hospital, never into a demo one: the hospital-name box starts empty when a demo is open,
            and a demo hospital's name can't be used.
          - blocking problems are listed here and the flow stops.
Step 2  the engine runs first, then five steps with its real numbers are sent once and revealed with CSS
        delays (all ticked at once under prefers-reduced-motion, on reruns, or when the engine was slow).
"""
import time

import streamlit as st

import components as K
import data_in as DI
import theme as T
import workspace_state as W
from src import demo as DM
from src import hospital as H
from src.hospital_checks import check_upload

st.session_state.setdefault("din_step", 1)
st.session_state.setdefault("din_pending", None)
ws = W.current()
series = ws.series() if ws is not None else None
if st.session_state.din_step == 2 and series is None:
    st.session_state.din_step = 1
t0 = time.time()
f, bt, feat = W.results(ws) if series is not None else (None, None, None)   # the real engine (cached)
slow = time.time() - t0 > DI.SLOW_SECONDS
K.header("Upload", ws, series["week_start_date"].iloc[-1] if series is not None else None)
K.step_bar(st.session_state.din_step, ws, f)

st.html(f"""<style>
.st-key-wcard_din_drop [data-testid="stFileUploaderDropzone"] {{ min-height: 150px; }}
div[class*="st-key-din_sample_"] {{ background: {T.LILAC_SOFT}; border-radius: 22px; padding: 16px 18px;
  gap: 4px !important; height: 100%; }}
div[class*="st-key-din_sample_on"] {{ background: {T.INK}; }}
div[class*="st-key-din_sample_"] [data-testid="stButton"] button {{ background: transparent !important;
  border: none !important; padding: 0 !important; min-height: 0; height: auto; justify-content: flex-start; }}
div[class*="st-key-din_sample_"] [data-testid="stButton"] button p {{ font-family: 'Outfit', sans-serif;
  font-weight: 700; font-size: 16px; color: {T.INK}; text-align: left; white-space: nowrap; }}
div[class*="st-key-din_sample_on"] [data-testid="stButton"] button p {{ color: #FFFFFF; }}
.din-years {{ font-size: 14px; color: {T.INK_SOFT}; }}
div[class*="st-key-din_sample_on"] .din-years {{ color: #CFC8E8; }}
div[class*="st-key-din_dl_"] button {{ background: transparent !important; border: none !important; min-height: 28px;
  padding: 0 !important; text-decoration: underline; font-size: 13px; }}
div[class*="st-key-din_dl_"] button p {{ color: {T.PURPLE}; font-size: 13px; }}
div[class*="st-key-din_sample_on"] div[class*="st-key-din_dl_"] button p {{ color: {T.MINT}; }}
@media (max-width: 640px) {{
  .din-fname {{ font-size: 15px; }}
}}
</style>""")

DEMO_SLUGS = {H.slugify(d["name"]) for d in DM.DEMOS.values()}


def pick_sample(key):
    st.session_state.din_pending = {"kind": "sample", "key": key}
    st.session_state.pop("din_blocked", None)


def back_to_upload():
    st.session_state.din_step = 1
    st.session_state.din_pending = None


def upload(pending):
    """Save the pending file into this visitor's store. Returns a blocking report (stay on Step 1) or None."""
    if pending["kind"] == "sample":
        W.load_demo(pending["key"])
        return None
    name = (st.session_state.get("din_name") or "").strip()
    slug = H.slugify(name)
    store = W.store()
    if slug in DEMO_SLUGS:
        return "That name belongs to a demo hospital. Use your hospital's own name."
    existing = H.Workspace.open(slug, store=store).series() if store.exists(slug, "profile.json") else None
    _, _, rep = check_upload(pending["data"], pending["name"], existing=existing, latest_national_yw=None)
    if not rep.ok:                                       # checked with the weeks it would merge into: save nothing
        return rep
    target = W.create_workspace(name)
    rep = target.upload(pending["data"], pending["name"])
    W.open_workspace(target)
    return None if rep.ok else rep


# ================================================================ Step 1: upload
if st.session_state.din_step == 1:
    left, right = st.columns(2)
    with left, st.container(key="wcard_din_drop"):
        tabs = ["Upload a file", "Add one week"]
        t_file, t_week = st.tabs(tabs, default=st.session_state.pop("din_tab", None) or tabs[0])
        with t_file:
            st.html("<div class='fw-display' style='font-weight:800;font-size:clamp(26px,3vw,34px);line-height:1.05;"
                    "letter-spacing:-0.03em'>Drop your CSV or Excel file here</div>"
                    "<div class='fw-small' style='font-size:14px'>One row per week: <b>week_start</b>, "
                    "<b>flu_like_visits</b>, <b>total_visits</b>. Weekly totals only, no patient data.</div>")
            up = st.file_uploader("Drop your CSV or Excel file here", type=["csv", "xlsx"], key="din_upload",
                                  label_visibility="collapsed")
            if up is not None and up.file_id != st.session_state.get("din_seen_upload"):
                st.session_state.din_seen_upload = up.file_id
                st.session_state.din_pending = {"kind": "file", "name": up.name, "data": up.getvalue()}
                st.session_state.din_name = DI.default_name(ws)
                st.session_state.pop("din_blocked", None)
            st.html("<div class='fw-label' style='margin-top:6px'>No data yet? Try a sample file:</div>")
            pending = st.session_state.din_pending
            with st.container(key="din_chips"):
                cols = st.columns(2)                             # two equal cards; the picked one is dark
                for col, (key, s) in zip(cols, DI.SAMPLES.items()):
                    chosen = pending is not None and pending["kind"] == "sample" and pending["key"] == key
                    with col, st.container(key=f"din_sample_{'on' if chosen else 'off'}_{key}"):
                        st.button(s["file"], key=f"din_chip_{key}", on_click=pick_sample, args=(key,), width="stretch")
                        st.html(f"<div class='din-years'>{s['label']}</div>")
                        st.download_button("Download", DI.sample_bytes(key), s["file"], "text/csv", key=f"din_dl_{key}")
        with t_week:
            st.html("<div class='fw-title'>Add one week</div>"
                    "<div class='fw-small'>Your newest week, for the hospital that's open. Weekly totals only.</div>")
            if ws is None or ws.is_demo:
                st.html("<div class='fw-small' style='font-size:15px'>Upload your own file first. "
                        "Demo hospitals can't be changed.</div>")
            else:
                st.html(f"<div class='fw-label'>Adding to <b>{K.esc(ws.name)}</b></div>")
                rep = K.add_week_form(ws, key="din_add_week")
                if rep is not None and rep.ok:
                    st.session_state.din_step = 2
                    st.session_state.din_animate = True
                    st.rerun()
                if rep is not None:
                    st.html(K.check_rows(rep) + "<div class='fw-small' style='margin-top:6px'>Nothing was saved.</div>")

    pending = st.session_state.din_pending
    with right, st.container(key="wcard_din_preview"):
        if pending is None:
            st.html("<div class='fw-title'>Preview</div>"
                    "<div class='fw-small'>Drop a file or pick a sample to see what's in it before anything is saved.</div>")
        else:
            if "preview" not in pending:                 # checked once per file, kept with it in this session
                data = DI.sample_bytes(pending["key"]) if pending["kind"] == "sample" else pending["data"]
                name = DI.SAMPLES[pending["key"]]["file"] if pending["kind"] == "sample" else pending["name"]
                pending["preview"] = DI.preview(data, name)
            p = pending["preview"]
            st.html(DI.preview_html(p))
            if pending["kind"] == "sample":
                st.html(f"<div class='fw-small'>{K.esc(DM.DEMO_UI_NOTE)} Not a real hospital.</div>")
            if not p.ok:
                st.html(K.check_rows(p.report) + "<div class='fw-small' style='margin-top:6px'>Fix these in your "
                        "file, then drop it again. Nothing was saved.</div>")
            else:
                if pending["kind"] == "file":
                    st.text_input("Hospital name", key="din_name", placeholder="e.g. City General Hospital")
                blocked = st.session_state.get("din_blocked")
                if isinstance(blocked, str):
                    st.html(f"<div class='fw-small' style='color:#8A2414;font-size:14px'>{K.esc(blocked)}</div>")
                elif blocked is not None:
                    st.html(K.check_rows(blocked) + "<div class='fw-small' style='margin-top:6px'>Nothing was "
                            "saved. Fix these, then drop the file again.</div>")
                need_name = pending["kind"] == "file" and not (st.session_state.get("din_name") or "").strip()
                if st.button("Upload this file →", type="primary", key="din_go_upload", disabled=need_name):
                    res = upload(pending)
                    if res is None:
                        st.session_state.din_step = 2
                        st.session_state.din_animate = True
                        st.session_state.din_pending = None
                        st.session_state.pop("din_blocked", None)
                    else:
                        st.session_state.din_blocked = res
                    st.rerun()
    K.footer(ws)
    st.stop()

# ================================================================ Step 2: check & learn
steps = DI.reveal_steps(f, feat, series, ws.checks())
animate = st.session_state.pop("din_animate", False) and not slow

with st.container(key="wcard_din_learn"):
    st.html(f"<div class='fw-title'>Check &amp; learn</div><div class='fw-small'>{K.esc(ws.name)}</div>")
    st.html(DI.reveal_html(steps, animate))
    with st.container(key="din_go_anim" if animate else "din_go", horizontal=True):
        if f.status == "forecast":
            if st.button("See your forecast →", type="primary", key="din_see_forecast"):
                st.switch_page("pages/forecast.py")
        elif st.button("Add more weeks →", type="primary", key="din_add_more"):
            DI.open_step1(tab="Add one week")
        st.button("← Upload another file", key="din_back", on_click=back_to_upload)
K.footer(ws)
