"""FluWatch: flu outlook and alert desk (Streamlit entry point).

Launch:  python run.py app      (same as: streamlit run app/dashboard.py)

This file only builds the frame every page shares:
  sidebar  = navigation rail (logo, pages, workspace info)
  header   = page title (+ hospital name) on the main pages;
             legacy pages: page title | service-area state | Facility/Public switch + status pills
  page     = one of app/pages/*.py, each answering one question
  footer   = the disclaimer, once
All data is READ from data/processed/ (see data.py); nothing is trained here.
"""
import sys
import traceback
from html import escape
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))   # so pages can "import style, data, ..."
import data as D      # noqa: E402
import state as S     # noqa: E402
import style as UI    # noqa: E402

st.set_page_config(page_title="FluWatch", page_icon=str(UI.MARK_PNG), layout="wide")
UI.apply()

FOOTER = ("FluWatch demo · built on CDC ILINet aggregate data · population-level planning support only · "
          "not a diagnostic tool and not a pandemic prediction")
NEUTRAL_FOOTER = ("FluWatch · weekly totals only, no patient data · population-level planning support only · "
                  "not a diagnostic tool and not a pandemic prediction")

# ---------------------------------------------------------------------------
# Navigation: the hospital flow is home; the old state-based pages sit in a separate "Legacy" group,
# so nothing with state names appears unless someone opens that group.
# ---------------------------------------------------------------------------
MAIN = [
    st.Page("pages/hospital.py", title="Hospital forecast", icon=":material/local_hospital:", default=True),
    st.Page("pages/how_it_works.py", title="How it works", icon=":material/help:"),
]
LEGACY = [
    st.Page("pages/overview.py", title="Overview", icon=":material/space_dashboard:"),
    st.Page("pages/map.py", title="Map", icon=":material/map:"),
    st.Page("pages/alerts.py", title="Alerts", icon=":material/campaign:"),
    st.Page("pages/briefing.py", title="Weekly briefing", icon=":material/description:"),
    st.Page("pages/performance.py", title="Model performance", icon=":material/insights:"),
    st.Page("pages/settings.py", title="Settings", icon=":material/tune:"),
    st.Page("pages/about.py", title="About", icon=":material/info:"),
]
page = st.navigation({"FluWatch": MAIN, "Legacy (US states)": LEGACY})
st.logo(str(UI.LOGO_SVG), size="large", icon_image=str(UI.MARK_PNG))
is_legacy = page.title in {p.title for p in LEGACY}

# Session defaults for the legacy pages are always set up (this draws nothing on screen), so a legacy page
# works however it is opened. Their state names are only SHOWN in the legacy frame below.
pred = D.load_predictions()
if pred is not None and not pred.empty:
    S.init(sorted(pred["state"].dropna().unique()))

if is_legacy:
    # -----------------------------------------------------------------------
    # Legacy frame (unchanged): state forecasts, service-area selector, status pills
    # -----------------------------------------------------------------------
    if pred is None or pred.empty:
        st.error("FluWatch has no forecast data yet. Run `python run.py predict` to create "
                 "data/processed/predictions_latest.csv, then reload this page.")
        st.stop()

    states = sorted(pred["state"].dropna().unique())

    area = st.session_state.service_area
    more = f" +{len(area) - 1} more" if len(area) > 1 else ""
    st.sidebar.html(f"<div class='fw-ws'>Workspace<br><b>{st.session_state.workspace}</b><br>"
                    f"Service area<br><b>{st.session_state.active_state}{more}</b></div>")

    with st.container(key="hdr"):
        left, mid, right = st.columns([2.9, 2.2, 4.9], vertical_alignment="center")
        with left:
            st.markdown(f"# {page.title}")
            st.html(f"<div class='fw-muted'>Workspace: <i>{st.session_state.workspace}</i> · "
                    f"Service area: <i>{st.session_state.active_state}{more}</i></div>")
        with mid:
            st.selectbox("Service area state", states, label_visibility="collapsed", **S.bind("active_state"))
        with right:
            with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", gap="small"):
                st.segmented_control("View", ["Facility", "Public"], label_visibility="collapsed", required=True,
                                     width="content", **S.bind("view", keep_if_none=True))
                st.html("<div class='fw-pills'>"
                        + UI.pill(f"Data updated {D.fdate(D.data_date(pred))} · next update expected weekly", "live")
                        + "<br>" + UI.pill("Demo mode", "demo") + "</div>", width="content")
else:
    # -----------------------------------------------------------------------
    # Neutral frame for the hospital flow: title and hospital name only (no regions anywhere)
    # -----------------------------------------------------------------------
    hospital = escape(st.session_state.get("hospital_name") or "")     # typed by the user: escape before HTML
    if hospital:
        st.sidebar.html(f"<div class='fw-ws'>Hospital<br><b>{hospital}</b></div>")
    with st.container(key="hdr"):
        st.markdown(f"# {page.title}")
        st.html(f"<div class='fw-muted'>{'Hospital: <i>' + hospital + '</i>' if hospital else 'No hospital selected yet'}</div>")

# ---------------------------------------------------------------------------
# The page itself. Errors become a friendly message, never a raw traceback.
# ---------------------------------------------------------------------------
try:
    page.run()
except Exception as exc:  # noqa: BLE001
    if type(exc).__name__ in ("RerunException", "StopException"):   # Streamlit control flow, not errors
        raise
    st.error("Something went wrong while drawing this page. The data files may be incomplete. "
             + ("Try another state or re-run `python run.py predict`." if is_legacy else
                "Try loading the hospital again, or check the uploaded file."))
    traceback.print_exc()                  # full details go to the terminal for the developer
    print(f"[FluWatch] page error on {page.title}: {exc!r}", file=sys.stderr)

st.html(f"<div class='fw-footer'>{FOOTER if is_legacy else NEUTRAL_FOOTER}</div>")
