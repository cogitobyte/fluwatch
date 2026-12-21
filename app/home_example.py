"""The Home page's example: Demo General's real weeks, forecast and Prepare output, plus the test result.

Nothing here is typed in: the numbers come from the same engine calls the Forecast and Prepare pages use.
The demo is run in a private in-memory store, so it never becomes the visitor's open hospital and nothing
is written to disk.
"""
import json

import streamlit as st

import components as K
import theme as T
from src import config as C
from src import demo as DM
from src import prepare as PR
from src import storage as S

WEEKS = 5                            # real weeks drawn before the forecast


@st.cache_data(show_spinner=False)
def example():
    """{'weeks': last real weekly counts, 'forecast': next 2 weeks, 'usual': a normal week, 'pills': [...]}"""
    ws = DM.load_demo("general", store=S.MemoryStore())
    f, plans = PR.prepare_hospital(ws, allow_fetch=False)
    plan = plans[1]                                                # next week
    nurse = plan.resources["staff"].quantities[0]
    beds = plan.resources["beds"].quantities[0]
    kits, antivirals = plan.resources["medicines"].quantities
    return {"weeks": [int(v) for v in ws.series()["flu_like_visits"].tail(WEEKS)],
            "forecast": [int(hz.visits_mid) for hz in f.horizons],
            "usual": float(plan.baseline),
            "pills": [K.face_text(nurse, "nurse hours a day", "Nurse hours"),
                      K.face_text(beds, "bed" if beds.extra() == 1 else "beds", "Beds"),
                      K.face_text(kits, "test kits", "Test kits"),
                      K.face_text(antivirals, "antiviral courses", "Antiviral courses")]}


def surges_caught():
    """(caught, total): jumps into High the hospital model saw 1 week early on the locked test seasons."""
    card = json.loads((C.MODEL_DIR / "flu" / "model_card.json").read_text(encoding="utf-8"))
    row = next(r for r in card["metrics"]["A_locked_test"]
               if r["horizon"] == 1 and r["model"] == f"Location-free {card['model']}")
    return row["turns_caught"], row["turns_total"]


def chart_html(ex):
    """Weekly line up to Today, dotted forecast in the yellow 'Next 2 weeks' zone, dashed usual level.
    The words are HTML laid over the picture, so they use the app's font and stay readable on phones."""
    W, H, L, R, BOT = 560, 250, 22, 38, 14
    weeks, future = ex["weeks"], ex["forecast"]
    vals = weeks + future
    ymax = max(vals + [ex["usual"]]) * 1.6                         # headroom for the labels
    step = (W - L - R) / (len(vals) - 1)
    pts = [(L + i * step, H - BOT - v / ymax * (H - BOT)) for i, v in enumerate(vals)]
    now = len(weeks) - 1
    (tx, ty), uy = pts[now], H - BOT - ex["usual"] / ymax * (H - BOT)

    def line(ps):
        return " ".join(f"{a:.1f},{b:.1f}" for a, b in ps)

    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {W} {H}'>"
           f"<rect width='{W}' height='{H}' fill='{T.BG}'/>"
           f"<rect x='{tx:.1f}' width='{W - tx:.1f}' height='{H}' fill='{T.YELLOW_SOFT}'/>"
           f"<line x1='0' x2='{W}' y1='{uy:.1f}' y2='{uy:.1f}' stroke='{T.AMBER_LINE}' stroke-width='2.5' "
           f"stroke-dasharray='8 7'/>"
           f"<line x1='{tx:.1f}' x2='{tx:.1f}' y1='12' y2='{H - 12}' stroke='{T.INK}' stroke-width='3' stroke-linecap='round'/>"
           f"<polyline points='{line(pts[:now + 1])}' fill='none' stroke='{T.INK}' stroke-width='4.5' "
           f"stroke-linejoin='round' stroke-linecap='round'/>"
           f"<polyline points='{line(pts[now:])}' fill='none' stroke='{T.INK}' stroke-width='4.5' "
           f"stroke-linecap='round' stroke-dasharray='0.1 10'/>"
           + "".join(f"<circle cx='{a:.1f}' cy='{b:.1f}' r='7.5' fill='#FFFFFF' stroke='{T.INK}' stroke-width='3.5'/>"
                     for a, b in pts[now + 1:])
           + f"<circle cx='{tx:.1f}' cy='{ty:.1f}' r='8' fill='{T.INK}'/></svg>")
    alt = (f"Patients with symptoms per week: {', '.join(map(str, weeks))} (today), then a forecast of "
           f"{' and '.join(map(str, future))}. Your usual level is about {K.num(round(ex['usual']))}.")

    def label(text, style):
        return f"<span class='home-lab' style='{style}'>{text}</span>"

    def number(i):                                                   # the value, just above its dot
        a, b = pts[i]
        right = i == now                                             # Today's number sits left of the Today line
        return label(vals[i], f"left:{100 * a / W:.1f}%;top:{100 * b / H:.1f}%;font-weight:700;"
                              f"transform:translate({'-150%' if right else '-50%'},-165%)")

    return (f"<div class='home-chart'>{K.svg_img(svg, alt, 'width:100%;height:auto;display:block')}"
            + label("patients with symptoms per week", f"left:3%;top:4%;color:{T.INK_SOFT};font-weight:400")
            + label("Today", f"right:{100 * (1 - tx / W) + 2:.1f}%;top:14%;font-weight:600")
            + label("Next 2 weeks", "right:3%;top:4%;color:#6B5200;font-weight:600")
            + label("your usual level", f"left:3%;top:{100 * uy / H + 2:.1f}%;color:#7A5C00;font-weight:600")
            + "".join(number(i) for i in range(now, len(vals))) + "</div>")
