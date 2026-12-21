"""Home: what EpiTrend does, one button (-> Step 1 Upload), and a real example (app/home_example.py).

    [ pill, headline, one line, Get started, note ] [ example chart + "Get ready for next week" pills ]
    [ three fact cards ]
    [ footer line ]
Two columns on desktop, stacked on small screens.
"""
import streamlit as st

import components as K
import data_in as DI
import home_example as E
import theme as T
import workspace_state as W

ws = W.current()
ex = E.example()
caught, total = E.surges_caught()

st.html(f"""<style>
.st-key-home_top {{ margin-top: 28px; }}
.st-key-home_top [data-testid="stHorizontalBlock"] {{ gap: 48px; flex-wrap: nowrap; }}
.st-key-home_top [data-testid="stColumn"] {{ min-width: 0; }}
.home-h1 {{ font-family: {T.DISPLAY_FONT}; font-weight: 800; font-size: clamp(31px, 3.9vw, 50px); line-height: 1.14;
  letter-spacing: -0.04em; color: {T.INK}; margin: 20px 0 18px; }}
.home-h1 span {{ background: {T.YELLOW}; border-radius: 12px; padding: 0 0.18em 0.04em; margin-left: -0.06em;
  white-space: nowrap; display: inline-block; }}
.home-line {{ font-size: 19px; line-height: 1.5; color: {T.INK_SOFT}; max-width: 500px; }}
.st-key-home_start button {{ min-height: 56px; padding: 0 32px !important; }}
.st-key-home_start button p {{ font-size: 18px; font-weight: 600; }}
.home-chart {{ position: relative; border-radius: 16px; overflow: hidden; margin-top: 14px; }}
.home-lab {{ position: absolute; font-size: 13px; line-height: 1.2; color: {T.INK}; white-space: nowrap; }}
.home-ready {{ background: {T.INK}; border-radius: 22px; padding: 18px 20px; margin-top: 14px; }}
.home-ready .fw-pill {{ background: #2E2552; color: #FFFFFF; font-size: 14px; padding: 8px 14px; }}
.home-facts {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: {T.GAP}px; margin-top: 26px; }}
.home-facts > div {{ border-radius: 24px; padding: 20px 22px; font-size: 15px; line-height: 1.4; }}
@media (max-width: 1000px) {{
  .st-key-home_top {{ margin-top: 8px; }}
  .st-key-home_top [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; gap: 28px; }}
  .st-key-home_top [data-testid="stColumn"] {{ min-width: 100% !important; }}
  .st-key-home_top .fw-card {{ max-width: 640px; }}
  .home-facts {{ grid-template-columns: 1fr; }}
}}
@media (max-width: 640px) {{ .home-lab {{ font-size: 11px; }} .home-line {{ font-size: 17px; }} }}
</style>""")

K.header("Home", ws)

with st.container(key="home_top"):
    left, right = st.columns([1, 1.08], vertical_alignment="center")
    with left:
        st.html(K.pill("Hospital surge planning", T.LILAC, T.LILAC_TEXT)
                + "<div class='home-h1' role='heading' aria-level='1'>Get ready for the next surge, "
                  "<span>2 weeks ahead.</span></div>"
                  "<div class='home-line'>Upload your weekly patient numbers. EpiTrend forecasts the next 2 weeks and "
                  "tells you how many staff, beds and medicines you'll need.</div>")
        if st.button("Get started →", type="primary", key="home_start"):
            DI.open_step1()
        st.html("<div class='fw-small'>Now forecasting flu-like illness. More diseases next.</div>")
    with right:
        st.html("<div class='fw-card' style='height:auto'>"
                "<div style='display:flex;justify-content:space-between;align-items:baseline;gap:10px'>"
                "<span class='fw-title' style='margin:0'>Your next 2 weeks, at a glance</span>"
                "<span class='fw-small'>example</span></div>"
                + E.chart_html(ex)
                + f"<div class='home-ready'><div style='color:{T.YELLOW};font-weight:600;font-size:15px;"
                  "margin-bottom:12px'>Get ready for next week</div>"
                  "<div style='display:flex;gap:8px;flex-wrap:wrap'>"
                + "".join(f"<span class='fw-pill'>{p}</span>" for p in ex["pills"]) + "</div></div></div>")


def fact(title, body, bg, fg):
    return f"<div style='background:{bg};color:{fg}'><div class='fw-title' style='color:{T.INK}'>{title}</div>{body}</div>"


st.html("<div class='home-facts'>"
        + fact("Just 2 numbers a week", "Patients with symptoms and total patients. No patient records.",
               T.LILAC, T.LILAC_TEXT)
        + fact("Fits your hospital", "Compares this week with your own past seasons, not a national average.",
               T.YELLOW_SOFT, "#5C4700")
        + fact("Tested on real data", f"In tests on public data, it spotted {caught} of {total} surges a week early.",
               T.MINT, T.BANDS["Normal"]["text"])
        + "</div>")
st.html("<div style='display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-top:10px'>"
        "<span class='fw-small'>Built on 16 years of public surveillance data.</span>"
        "<span class='fw-small'>Planning support only · not a diagnosis</span></div>")
