"""FluWatch: flu outlook and alert desk (Streamlit entry point).

Launch:  python run.py app      (same as: streamlit run app/dashboard.py)

This file only picks the page and its frame:
  hospital flow = Home -> 1 Upload -> 2 Check & learn -> 3 Forecast -> 4 Prepare, plus How it works
      (UI v4 "pastel bento", theme.py, components.py). Streamlit's own navigation is hidden; each page draws
      the top bar (logo -> Home, How it works) and, on the four steps, the step bar.
  legacy US-state pages = the old frame (sidebar, state selector, status pills, footer). NOT registered any
      more, so unreachable in the app; the files and the frame code below are kept in the repo.
All data is READ from data/processed/ (see data.py); nothing is trained here.
"""
import sys
import traceback
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))   # so pages can "import style, data, ..."
if str(Path(__file__).resolve().parents[1]) not in sys.path:   # the repo root, for "from src import ..."
    sys.path.append(str(Path(__file__).resolve().parents[1]))   # (after app/, so "import data" is app/data.py)
import reload_guard   # noqa: E402
reload_guard.drop_stale_modules(Path(__file__).resolve().parents[1])   # src/ changed since loaded -> import fresh
import data as D      # noqa: E402
import state as S     # noqa: E402
import style as UI    # noqa: E402
import theme          # noqa: E402

st.set_page_config(page_title="FluWatch", page_icon=str(UI.MARK_PNG), layout="wide")

FOOTER = ("FluWatch demo · built on CDC ILINet aggregate data · population-level planning support only · "
          "not a diagnostic tool and not a pandemic prediction")
# ---------------------------------------------------------------------------
# Navigation: hidden (position="hidden"). The hospital flow has its own step bar (components.step_bar).
# ---------------------------------------------------------------------------
MAIN = [
    st.Page("pages/home.py", title="Home", icon=":material/home:", default=True),     # placeholder home
    st.Page("pages/forecast.py", title="Forecast", icon=":material/partly_cloudy_day:"),
    st.Page("pages/prepare.py", title="Prepare", icon=":material/inventory_2:"),
    st.Page("pages/how_it_works.py", title="How it works", icon=":material/help:"),
    st.Page("pages/data_in.py", title="Upload", icon=":material/upload:"),     # Step 1-2 of the data-in flow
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
# The legacy US-state pages are NOT registered: unreachable in the app (their files stay in the repo).
page = st.navigation(MAIN, position="hidden")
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
    UI.apply()
    st.logo(str(UI.LOGO_SVG), size="large", icon_image=str(UI.MARK_PNG))
    with st.sidebar:
        st.page_link("pages/forecast.py", label="← Back to FluWatch")
        st.caption("Legacy views (US states)")
        for p in LEGACY:
            st.page_link(p, label=p.title, icon=p.icon)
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
    # Hospital flow: UI v4 theme only. Each page draws its own top bar (logo, pill nav, hospital pills)
    # and footer; no regions anywhere.
    # -----------------------------------------------------------------------
    theme.inject()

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
finally:                                   # also after st.stop() / a page switch
    reload_guard.drop_stale_modules(Path(__file__).resolve().parents[1])   # note the times of src/ modules just loaded

if is_legacy:
    st.html(f"<div class='fw-footer'>{FOOTER}</div>")
