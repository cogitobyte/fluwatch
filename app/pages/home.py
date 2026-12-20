"""Home: a SIMPLE PLACEHOLDER (to be designed properly later; replace this file freely).

Logo, title, one line, "Get started" (-> Step 1 Upload), a "How it works" link, and
"Continue with <hospital> ->" when a hospital is already open in this session (-> Forecast, or Step 2
if it has no forecast yet).
"""
import streamlit as st

import components as K
import data_in as DI
import theme as T
import workspace_state as W

ws = W.current()

st.html(f"""<style>
.st-key-home {{ max-width: 640px; margin: 8vh auto 0 auto; align-items: center; text-align: center; }}
.st-key-home_actions [data-testid="stPageLink"] a {{ background: #FFFFFF; border: 1px solid {T.CARD_BORDER}; }}
</style>""")

with st.container(key="home"):
    st.html(f"<div style='display:flex;flex-direction:column;align-items:center;gap:18px'>"
            f"{K.svg_img(K.LOGO_SVG, 'FluWatch', 'width:72px;height:72px')}"
            f"<div class='fw-display' style='font-weight:800;font-size:clamp(46px,8vw,76px);line-height:0.95;"
            f"letter-spacing:-0.04em;color:{T.INK}'>FluWatch</div>"
            f"<div style='font-size:19px;font-weight:500;color:{T.INK_SOFT};max-width:460px'>"
            f"Flu early warning for hospitals, from your own weekly numbers.</div></div>")
    with st.container(key="home_actions", horizontal=True, horizontal_alignment="center", gap="small"):
        if ws is not None:
            if st.button(f"Continue with {ws.name} →", type="primary", key="home_continue"):
                if K.reached_step(ws, W.results(ws)[0]) == 4:     # a forecast exists -> Forecast
                    st.switch_page("pages/forecast.py")
                st.session_state["din_step"] = 2                  # otherwise -> Step 2 (says what's missing)
                st.switch_page("pages/data_in.py")
        if st.button("Get started", type="secondary" if ws is not None else "primary", key="home_start"):
            DI.open_step1()
        st.page_link("pages/how_it_works.py", label="How it works")

K.footer(ws)
