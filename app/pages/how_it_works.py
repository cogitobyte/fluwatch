"""How it works: short cards, each with a title, 2-3 lines and one small visual (UI_SPEC_V4.md section 6).

The test numbers are read from models/flu/model_card.json (written by `python run.py phase1`), not typed in.
The legacy US-state pages are reachable only from the small "Legacy views" link at the bottom.
"""
import json

import streamlit as st

import components as K
import theme as T
import workspace_state as W
from src import config as C

ws = W.current()
series = ws.series() if ws is not None else None
K.header("How it works", ws, series["week_start_date"].iloc[-1] if series is not None else None)

card = json.loads((C.MODEL_DIR / "flu" / "model_card.json").read_text())
B = {(r["horizon"], r["model"].startswith("Location-free")): r for r in card["metrics"]["B_leave_states_out"]}


def f1(h, ours):
    return float(B[(h, ours)]["macro-F1"].split()[0])


def box(title, body, visual, bg="#FFFFFF"):
    border = f"1px solid {T.CARD_BORDER}" if bg == "#FFFFFF" else "none"
    return (f"<div class='fw-card' style='background:{bg};border:{border};min-height:300px;display:flex;"
            f"flex-direction:column;gap:12px'><div>{visual}</div><div class='fw-title'>{title}</div>"
            f"<div style='font-size:15px;color:{T.INK_SOFT};line-height:1.45'>{body}</div></div>")


# 1. your own lines: a season curve crossing a normal and a High line
LINES_SVG = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 260 96'>"
             f"<rect x='0' y='0' width='260' height='26' rx='8' fill='{T.CORAL}' fill-opacity='0.22'/>"
             f"<rect x='0' y='26' width='260' height='36' fill='{T.YELLOW}' fill-opacity='0.30'/>"
             f"<rect x='0' y='62' width='260' height='34' rx='8' fill='{T.MINT}' fill-opacity='0.7'/>"
             f"<line x1='0' x2='260' y1='26' y2='26' stroke='{T.CORAL}' stroke-width='2' stroke-dasharray='6 5'/>"
             f"<line x1='0' x2='260' y1='62' y2='62' stroke='{T.AMBER_LINE}' stroke-width='2' stroke-dasharray='6 5'/>"
             f"<path d='M5,86 C60,84 85,72 110,44 S150,6 170,14 S215,76 255,86' fill='none' stroke='{T.INK}' "
             f"stroke-width='4' stroke-linecap='round'/>"
             f"<text x='6' y='20' text-anchor='start' font-size='11' fill='{T.INK}' font-family='Outfit, Segoe UI, sans-serif'>High line</text>"
             f"<text x='6' y='56' text-anchor='start' font-size='11' fill='{T.INK}' font-family='Outfit, Segoe UI, sans-serif'>normal line</text></svg>")
BANDS_VISUAL = "<div style='display:flex;gap:8px;flex-wrap:wrap'>" + "".join(
    K.pill(b, T.BANDS[b]["fill"], T.BANDS[b]["text"], extra="font-size:15px;padding:8px 16px")
    for b in ("Normal", "Elevated", "High")) + "</div>"
TEST_VISUAL = (f"<div style='display:flex;gap:18px;align-items:flex-end;flex-wrap:wrap'>"
               f"<div><div class='fw-big' style='font-size:40px'>{B[(1, True)]['jumps into High caught']}</div>"
               f"<div class='fw-small'>jumps into High caught a week early</div></div>"
               f"<div><div class='fw-big' style='font-size:40px'>+{f1(1, True) - f1(1, False):.2f}</div>"
               f"<div class='fw-small'>score over copy-last-week</div></div></div>")
ORIGIN_VISUAL = ("<div style='display:flex;gap:8px;flex-wrap:wrap'>"
                 + K.pill("Trained on: CDC ILINet", T.INK, "#FFFFFF")
                 + K.pill("India: WHO FluNet · IDSP", "#FFFFFF", T.INK, T.CARD_BORDER) + "</div>")
LIMITS_VISUAL = ("<div style='display:flex;gap:8px;flex-wrap:wrap'>"
                 + "".join(K.pill(t, T.HIGH_TRACK, "#8A2414") for t in ("1–2 weeks ahead", "planning only")) + "</div>")

r1 = st.columns(3)
r1[0].html(box("Your own lines",
               "We set a <b>normal line</b> and a <b>High line</b> from your hospital's past seasons. "
               "Your weeks are judged against your own history, nobody else's.",
               K.svg_img(LINES_SVG, "A season curve rising above the normal line and the High line",
                         "width:100%;max-width:300px")))
r1[1].html(box("What we predict",
               "<b>Normal, Elevated or High</b> for next week and the week after, with how sure we are, "
               "plus a range of expected flu-like visits.", BANDS_VISUAL, bg=T.LILAC))
r1[2].html(box("How we tested it",
               "<b>Works on places it never saw</b> and <b>beats copy-last-week</b>: "
               f"{f1(1, True):.2f} vs {f1(1, False):.2f} next week, "
               f"{f1(2, True):.2f} vs {f1(2, False):.2f} two weeks ahead.", TEST_VISUAL, bg=T.MINT))

r2 = st.columns(2)
r2[0].html(box("Data origin",
               "Trained and tested on <b>CDC ILINet</b>, the largest open weekly dataset of exactly these two numbers: "
               "flu-like visits and total visits. The country-level flu signal comes from it too. "
               "For India: <b>WHO FluNet</b> (India, weekly) and <b>IDSP</b> syndromic reporting.",
               ORIGIN_VISUAL))
r2[1].html(box("Limits",
               "1–2 weeks of warning, not a season outlook. Demo hospitals are simulated from real public data. "
               "The country-level signal is from US data. <b>Planning support only, not a diagnosis.</b>",
               LIMITS_VISUAL))

with st.expander("The test numbers in detail"):
    st.html("<div style='font-size:15px'>Leave-locations-out test (the \"new hospital\" test): the model never saw "
            "the test locations. Score = macro-F1 (1 = perfect), mean ± spread across 5 folds.</div>")
    rows = "".join(
        f"<tr><td>{'Next week' if h == 1 else 'In 2 weeks'}</td><td>{B[(h, True)]['macro-F1']}</td>"
        f"<td>{B[(h, False)]['macro-F1']}</td><td>{B[(h, True)]['jumps into High caught']}</td>"
        f"<td>{B[(h, True)]['false High alarms']}</td></tr>" for h in (1, 2))
    st.html("<table style='width:100%;font-size:14px;border-collapse:collapse'><tr style='text-align:left'>"
            "<th>Forecast</th><th>FluWatch</th><th>Copy-last-week</th><th>Jumps into High caught</th>"
            f"<th>False High alarms</th></tr>{rows}</table>"
            "<div class='fw-small' style='margin-top:8px'>Full tables: reports/phase1_results.md in the project.</div>")

with st.container(key="legacylink", horizontal=True, horizontal_alignment="right"):
    st.page_link("pages/overview.py", label="Legacy views")
K.footer(ws)
