"""UI v4 building blocks for the hospital flow (UI_SPEC_V4.md section 2).

Most functions RETURN an HTML string (rendered with st.html). A few draw Streamlit widgets directly
(header with the pill navigation, footer, charts). Every number comes from the engine's objects
(HospitalForecast, Backtest, DataCheckReport, the uploaded series); only labels are written here.
Anything a user typed or uploaded (hospital name, file contents) goes through html.escape (`esc`) before
it is put into HTML.
"""
import base64
import re
from html import escape as esc

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import guidance as G
import theme as T

DISPLAY_TO_INTERNAL = {"Normal": "Low", "Elevated": "Medium", "High": "High"}
RANK = {"Normal": 0, "Elevated": 1, "High": 2}
# the step bar: (label, page, Step 1/2 of the data-in page or None)
STEPS = [("Upload", "pages/data_in.py", 1), ("Check & learn", "pages/data_in.py", 2),
         ("Forecast", "pages/forecast.py", None), ("Prepare", "pages/prepare.py", None)]


# ---------------------------------------------------------------- small helpers

def day(d):
    """'2026-10-25' -> '25 Oct'."""
    return pd.Timestamp(d).strftime("%d %b").lstrip("0")


def week_range(start):
    """Sunday-Saturday week: '2026-11-01' -> '1–7 Nov'; across months -> '29 Nov–5 Dec'."""
    a = pd.Timestamp(start)
    b = a + pd.Timedelta(days=6)
    return f"{a.day}–{b.day} {b:%b}" if a.month == b.month else f"{a.day} {a:%b}–{b.day} {b:%b}"


def svg_img(svg, alt="", style=""):
    """st.html sanitises away inline <svg>, so SVG drawings are shown as an <img> with a data URI.
    (Inside an <img> the SVG can't use the page fonts: put text next to it in HTML instead.)"""
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"<img src='data:image/svg+xml;base64,{b64}' alt='{esc(alt)}' style='display:block;{style}'>"


def pill(text, bg, fg=T.INK, border=None, extra="", title=""):
    b = f"border:1px solid {border};" if border else ""
    t = f" title='{esc(title)}'" if title else ""
    return f"<span class='fw-pill'{t} style='background:{bg};color:{fg};{b}{extra}'>{text}</span>"


def expected_rank(probs):
    """Probability-weighted band (Normal 0, Elevated 1, High 2)."""
    return sum(RANK[b] * p for b, p in probs.items())


def outlook(f):
    """Where the forecast is heading from next week to the week after: 'up', 'down' or 'flat'.
    Compares the probability-weighted band of the two forecast weeks (h2 vs h1), so it is about the
    NEXT weeks, never about this week. The hero line and the in-2-weeks arrow both use it, so they agree."""
    from src.prepare import outlook as engine_outlook          # one definition, shared with the engine
    return engine_outlook(f.horizons[0].probabilities, f.horizons[1].probabilities)


ARROW = {"up": "↗", "down": "↘", "flat": "→"}


def hero_line(band, direction):
    """One line under the giant band word. Forward-looking (next weeks) so it never contradicts the
    'this week' chip on the Why card (e.g. 'Dipped a little this week' + 'Flu is set to climb')."""
    if band == "Normal":
        return "Flu is quiet at your hospital. Business as usual."
    if band == "High":
        return "Flu is high at your hospital. Time for your surge plan."
    return {"up": "Flu is set to climb at your hospital. Time to get ready.",
            "down": "Flu is set to ease, but stays above your normal.",
            "flat": "Flu is above your normal and set to stay there."}[direction]


# ---------------------------------------------------------------- header, nav, footer

LOGO_SVG = (f"<svg xmlns='http://www.w3.org/2000/svg' width='40' height='40' viewBox='0 0 40 40'>"
        f"<rect width='40' height='40' rx='11' fill='{T.INK}'/>"
        f"<polyline points='10,27 16,20 21,24 30,13' fill='none' stroke='{T.YELLOW}' stroke-width='3.2' "
        f"stroke-linecap='round' stroke-linejoin='round'/></svg>")


def header(current, ws=None, data_to=None):
    """Top bar: logo + wordmark (a link to Home) | hospital-name label, 'Data to ...' pill, How it works link.
    The logo link is a real st.page_link laid over the logo (theme.py .st-key-brand), so the session is kept."""
    left, right = st.columns([1, 2], vertical_alignment="center")
    with left, st.container(key="brand"):
        st.html(f"<div style='display:flex;align-items:center;gap:12px'>{svg_img(LOGO_SVG, 'FluWatch', 'width:40px;height:40px')}"
                f"<span class='fw-display' style='font-weight:800;font-size:24px;letter-spacing:-0.04em;"
                f"color:{T.INK}'>fluwatch</span></div>")
        st.page_link("pages/home.py", label="FluWatch home")
    with right, st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", gap="small"):
        pills = []
        if ws is not None:
            pills.append(pill(esc(ws.name), T.LILAC, T.LILAC_TEXT))
            pills.append(data_pill(ws))
        if data_to:
            pills.append(pill(f"Data to {day(data_to)}", "#FFFFFF", T.INK, T.CARD_BORDER))
        if pills:
            st.html("<div style='display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap'>"
                    + "".join(pills) + "</div>", width="content")
        with st.container(key=f"toplink_{'on' if current == 'How it works' else 'off'}", width="content"):
            st.page_link("pages/how_it_works.py", label="How it works")


def data_pill(ws):
    """Top bar: '✓ Data OK' / 'N warnings' / 'Needs a fix', with the weeks and last week as its tooltip."""
    series = ws.series()
    if series is None:
        return ""
    chip, bg, fg = check_status(ws.checks())
    text = "✓ Data OK" if chip == "All good" else chip
    tip = f"{len(series)} weeks · last week {day(series['week_start_date'].iloc[-1])}"
    return pill(text, bg, fg, title=tip) + f"<span class='fw-sr'>{tip}</span>"


def reached_step(ws, f):
    """The furthest step this hospital can open: 1 (nothing yet), 2 (data saved) or 4 (a forecast exists)."""
    if ws is None or ws.series() is None:
        return 1
    return 4 if f is not None and f.status == "forecast" else 2


def step_bar(current, ws=None, f=None):
    """'1 Upload · 2 Check & learn · 3 Forecast · 4 Prepare': the app's only navigation (under the top bar).
    The current step is filled; steps already reached are clickable; later ones are greyed out."""
    top = reached_step(ws, f)
    with st.container(key="stepbar", horizontal=True, horizontal_alignment="center", gap="small"):
        for i, (label, page, din) in enumerate(STEPS, start=1):
            if st.button(f"{i} {label}", key=f"stepbar_{i}", type="primary" if i == current else "secondary",
                         disabled=i > top and i != current) and i != current:
                if din:
                    st.session_state["din_step"] = din
                st.switch_page(page)


def add_week_form(ws, key="add_week"):
    """The 'Add one week' form (moved from the old Your data page). On submit, the week is checked together
    with the stored weeks FIRST (src/hospital_checks.check_upload, nothing saved), and only saved with
    Workspace.add_week if nothing blocks. Returns None (not submitted), or the DataCheckReport."""
    from datetime import date
    from src.hospital_checks import check_upload
    with st.form(key, border=False):
        wk = st.date_input("Week starting", value=date.today(), format="YYYY-MM-DD")
        a, b = st.columns(2)
        fl = a.number_input("Flu-like visits", min_value=0, step=1)
        tot = b.number_input("Total visits", min_value=0, step=1)
        if not st.form_submit_button("Add this week", type="primary"):
            return None
    row = pd.DataFrame([{"week_start": wk.isoformat(), "flu_like_visits": int(fl), "total_visits": int(tot)}])
    _, _, rep = check_upload(row.to_csv(index=False).encode(), "one_week.csv", existing=ws.series(),
                             latest_national_yw=None)
    if not rep.ok:
        return rep
    return ws.add_week(wk.isoformat(), int(fl), int(tot))


def footer(ws=None):
    from src import demo as DM
    left = DM.DEMO_UI_NOTE if ws is not None and ws.is_demo else "Weekly totals only, never patient data."
    st.html(f"<div style='display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-top:10px'>"
            f"<span class='fw-small'>{left}</span>"
            f"<span class='fw-small'>Planning support only · not a diagnosis</span></div>")


# ---------------------------------------------------------------- 4.1 hero

def hero(f):
    """The coloured forecast card. Background = next week's predicted band."""
    h1, h2 = f.horizons
    b = T.BANDS[h1.band]
    direction = outlook(f)
    tags = pill(f"Next week · {week_range(h1.week_start)}", T.INK, "#FFFFFF")
    tags += " " + pill(f"{esc(f.confidence)} confidence", "#FFFFFF", T.INK, title=f.confidence_reason)
    if f.lines_kind == "provisional":
        tags += " " + pill("Estimated lines", "#FFFFFF", T.INK)
    if any(n.startswith("Country-level data ends") for n in f.notes):
        tags += " " + pill("Older country data", "#FFFFFF", T.INK)

    def tile(label, value, dark=False):
        bg, fg, lab = (T.INK, b["fill"] if h1.band != "Normal" else T.MINT, "#CFC8E8") if dark else ("#FFFFFF", T.INK, T.INK_SOFT)
        return (f"<div class='fw-tile' style='background:{bg};border-radius:{T.R_TILE}px;padding:14px 16px;min-width:0'>"
                f"<div style='font-size:13px;color:{lab}'>{label}</div>"
                f"<div class='fw-display' style='font-weight:800;font-size:19px;letter-spacing:-0.03em;color:{fg};"
                f"white-space:nowrap;overflow:hidden;text-overflow:ellipsis'>{value}</div></div>")

    tiles = (tile("Now", f.band_now) + tile("Next week", f"{100 * h1.chance:.0f}% sure", dark=True)
             + tile("In 2 weeks", f"{h2.band} <span class='fw-aside' style='font-size:inherit;color:inherit'>{ARROW[direction]}</span>"))
    return f"""
<div class='fw-hero' style='position:relative;overflow:hidden;background:{b["fill"]};border-radius:{T.R_HERO}px;
            box-sizing:border-box;padding:28px;display:flex;flex-direction:column;color:{b["text"]}'>
  <div class='fw-deco fw-deco-top' style='position:absolute;top:-90px;right:-90px;width:300px;height:300px;border-radius:50%;background:{b["deco"][0]}'></div>
  <div class='fw-deco fw-deco-bottom' style='position:absolute;bottom:-120px;right:40px;width:260px;height:260px;border-radius:50%;background:{b["deco"][1]}'></div>
  <div style='position:relative;display:flex;gap:8px;flex-wrap:wrap'>{tags}</div>
  <div class='fw-display' style='position:relative;font-weight:800;font-size:clamp(46px,6vw,76px);line-height:0.95;
              letter-spacing:-0.04em;margin:22px 0 14px 0;color:{T.INK if h1.band != "Normal" else b["text"]}'>{h1.band}</div>
  <div style='position:relative;font-size:19px;font-weight:500;line-height:1.3;max-width:420px'>{hero_line(h1.band, direction)}</div>
  <div style='flex:1;min-height:24px'></div>
  <div class='fw-tiles' style='position:relative'>{tiles}</div>
</div>"""


def hero_message(title, line, tone="lilac"):
    """Text part of the non-forecast heroes (the card itself is a keyed container holding real buttons)."""
    colour = T.LILAC_TEXT if tone == "lilac" else T.INK
    return (f"<div class='fw-display' style='font-weight:800;font-size:clamp(34px,4.6vw,56px);line-height:0.98;"
            f"letter-spacing:-0.04em;color:{T.INK};margin-bottom:14px'>{title}</div>"
            f"<div style='font-size:18px;font-weight:500;color:{colour};max-width:460px'>{line}</div>")


# ---------------------------------------------------------------- 4.3 small cards

def ring(p):
    """Chance of High in 2 weeks as a donut + 'about 2 in 5'."""
    pct = 100 * p
    r, sw = 38, 12
    circ = 2 * 3.14159 * r
    arc = circ * max(min(p, 1), 0)
    words = G.chance_in_words(p)                                  # "about 2 in 5"
    frac = words.replace("about ", "")
    tone = ("Unlikely for now." if p < 0.10 else "Low, but possible." if p < 0.30 else
            "Worth watching." if p < 0.50 else "As likely as not." if p < 0.55 else "More likely than not.")
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='104' height='104' viewBox='0 0 104 104'>"
           f"<circle cx='52' cy='52' r='{r}' fill='none' stroke='{T.HIGH_TRACK}' stroke-width='{sw}'/>"
           f"<circle cx='52' cy='52' r='{r}' fill='none' stroke='{T.CORAL}' stroke-width='{sw}' stroke-linecap='round' "
           f"stroke-dasharray='{arc:.1f} {circ:.1f}' transform='rotate(-90 52 52)'/></svg>")
    donut = (f"<div style='position:relative;width:104px;height:104px;flex:none'>"
             f"{svg_img(svg, f'{pct:.0f}% chance', 'width:104px;height:104px')}"
             f"<div class='fw-display' style='position:absolute;inset:0;display:flex;align-items:center;"
             f"justify-content:center;font-weight:800;font-size:19px;letter-spacing:-0.03em;color:{T.INK}'>"
             f"{pct:.0f}%</div></div>")
    return (f"<div class='fw-card' style='min-height:202px'>"
            f"<div class='fw-label'>Chance of High in 2 weeks</div>"
            f"<div style='display:flex;align-items:center;gap:16px;margin-top:18px'>{donut}"
            f"<div style='font-size:15px;color:{T.INK_SOFT}'>About <b style='color:{T.INK}'>{frac}</b>. {tone}</div>"
            f"</div></div>")


def stat_card(title, big, sub, tone="lilac"):
    bg = T.LILAC if tone == "lilac" else "#FFFFFF"
    fg = T.LILAC_TEXT if tone == "lilac" else T.INK_SOFT
    border = "none" if tone == "lilac" else f"1px solid {T.CARD_BORDER}"
    return (f"<div class='fw-card' style='background:{bg};border:{border};min-height:202px;display:flex;"
            f"flex-direction:column'>"
            f"<div class='fw-label' style='color:{fg}'>{title}</div>"
            f"<div class='fw-big' style='margin:auto 0;color:{T.INK}'>{big}</div>"
            f"<div class='fw-small' style='color:{fg}'>{sub}</div></div>")


def _number(text):
    return re.search(r"\d+", text).group()


def why_chips(f, series):
    """2-3 short chips from the engine's 'why' sentence (this week's move, distance to the High line,
    country-level direction). Returns [(text, highlighted)]. The highlighted chip is the cue that points
    the same way as the forecast's outlook (falls back to the distance chip)."""
    m = re.match(r"^Flu-like share (.+?) and (is .+?); the country-level flu signal is (\w+)\.$", f.why or "")
    if not m:
        return [(esc(f.why), True)] if f.why else []
    trend, where, nat = m.groups()
    s = series["signal"].dropna()
    change = abs(s.iloc[-1] / s.iloc[-2] - 1) if len(s) >= 2 and s.iloc[-2] > 0 else 1
    little = " a little" if change < 0.15 else ""
    if trend == "rose this week":
        t, t_dir = f"Rose{little} this week", "up"
    elif trend == "fell this week":
        t, t_dir = f"Dipped{little} this week", "down"
    elif trend.startswith("has risen"):
        t, t_dir = f"Up {_number(trend)} weeks in a row", "up"
    elif trend.startswith("has fallen"):
        t, t_dir = f"Down {_number(trend)} weeks in a row", "down"
    else:
        t, t_dir = "Flat this week", "flat"
    if where.startswith("is above"):
        w = "Above your High line"
    elif "of the way" in where:
        w = where[3:].replace("is ", "")                     # "69% of the way to your High line"
    else:
        w = "Below your normal line"
    n = f"Country-wide flu is {nat}"
    n_dir = {"rising": "up", "falling": "down"}.get(nat, "flat")
    go_ = outlook(f)
    hi = 2 if n_dir == go_ else 0 if t_dir == go_ else 1
    return [(c, i == hi) for i, c in enumerate([t, w, n])]


def why_card(chips):
    pills = "".join(
        f"<span class='fw-pill' style='font-size:14px;padding:9px 14px;"
        f"background:{T.YELLOW if hi else '#2E2650'};color:{T.INK if hi else '#FFFFFF'}'>{text}</span>"
        for text, hi in chips)
    return (f"<div class='fw-card' style='background:{T.INK};border:none;color:#FFFFFF;min-height:220px'>"
            f"<div class='fw-title' style='color:#FFFFFF'>Why we think so</div>"
            f"<div style='display:flex;flex-wrap:wrap;gap:10px;margin-top:16px'>{pills}</div></div>")


MIN_BACKTEST_WEEKS = 26          # = the engine's own small-sample caution (half a season)


def report_card(bt):
    right, total = bt.weeks_right[1]
    caught, rises = bt.rises_caught[1]
    head = f"<div class='fw-title'>Report card</div>"
    if total < MIN_BACKTEST_WEEKS:
        return (f"<div class='fw-card fw-rowb' style='background:{T.MINT};border:none'>{head}"
                f"<div class='fw-display' style='font-weight:800;font-size:22px;letter-spacing:-0.03em;margin:18px 0 8px'>"
                f"Too few weeks to judge yet</div>"
                f"<div class='fw-small' style='color:{T.BANDS['Normal']['text']}'>{total} past weeks so far. "
                f"It means more as your history grows.</div></div>")

    def row(label, value):
        return (f"<div style='display:flex;justify-content:space-between;align-items:baseline;margin-top:8px'>"
                f"<span style='font-size:14px'>{label}</span>"
                f"<span class='fw-display' style='font-weight:800;font-size:24px;letter-spacing:-0.03em'>{value}</span></div>")
    return (f"<div class='fw-card fw-rowb' style='background:{T.MINT};border:none;color:{T.INK}'>{head}"
            f"<div class='fw-small' style='color:{T.BANDS['Normal']['text']}'>If you'd used FluWatch over your past "
            f"{total} weeks</div>"
            + row("Weeks called right", f"{100 * right / total:.0f}%")
            + row("Rises called early", f"{caught}/{rises}" if rises else "none yet")
            + row("False alarms", f"{bt.false_alarms[1]}") + "</div>")


def track_record(bt):
    """(big line, small line, details) for the Forecast page's Track record card. Same numbers as before."""
    if bt is None:
        return "No track record yet", "", ""
    right, total = bt.weeks_right[1]
    caught, rises = bt.rises_caught[1]
    if total < MIN_BACKTEST_WEEKS:
        return ("Too few weeks to judge yet", f"{total} past weeks so far. It means more as your history grows.",
                f"Right in {right} of {total} past weeks so far.")
    rises_text = f"{caught}/{rises}" if rises else "none yet"
    return (f"Right in {100 * right / total:.0f}% of past weeks", "",
            f"Rises called early {rises_text} · false alarms {bt.false_alarms[1]} · over {total} weeks "
            f"(if you'd used FluWatch on your past weeks)")


CONF_PILL = {"High": (T.MINT, T.BANDS["Normal"]["text"]), "Reduced": (T.YELLOW, T.INK), "Low": (T.HIGH_TRACK, "#8A2414")}


def confidence_card(f):
    bg, fg = CONF_PILL.get(f.confidence, (T.LILAC, T.LILAC_TEXT))
    return (f"<div class='fw-card fw-rowb'>"
            f"<div class='fw-label'>Confidence</div>"
            f"<div style='margin:12px 0'><span class='fw-pill fw-display' style='background:{bg};color:{fg};"
            f"font-size:17px;padding:8px 18px;font-weight:700'>{esc(f.confidence)}</span></div>"
            f"<div style='font-size:14px;color:{T.INK_SOFT}'>{esc(f.confidence_reason)}</div></div>")


def banner(text):
    """A slim yellow notice (e.g. the stale country-level data message)."""
    return (f"<div style='background:#FFF3C4;border:1px solid {T.YELLOW};border-radius:999px;padding:10px 18px;"
            f"font-size:14px;color:{T.INK}'>{esc(text)}</div>")


# ---------------------------------------------------------------- 4.2 sparkline

def sparkline(series, f, weeks=12):
    """Inline SVG: last 12 weeks (navy), normal + High lines (dashed), and the 2 forecast weeks as a
    band-coloured zone with hollow dots at the probability-weighted expected share."""
    W, H, L, R, TOP, BOT = 560, 170, 10, 10, 12, 12
    d = series.tail(weeks).reset_index(drop=True)
    sig = d["signal"].tolist()
    has_lines = f.status in ("forecast", "not_enough_history") and pd.notna(f.epi) and pd.notna(f.high)
    future = []
    if f.status == "forecast" and f.expected_total_visits:
        future = [(hz.band, 100 * hz.visits_mid / f.expected_total_visits) for hz in f.horizons]
    vals = [v for v in sig if pd.notna(v)] + [v for _, v in future] + ([f.high] if has_lines else [])
    ymax = max(vals) * 1.15 if vals else 1
    slots = weeks + 2
    step = (W - L - R) / (slots - 1)
    off = weeks - len(d)                                     # fewer than 12 weeks: start further right

    def x(i):
        return L + (i + off) * step

    def y(v):
        return TOP + (1 - v / ymax) * (H - TOP - BOT)

    parts = []
    if future and has_lines:                                 # forecast zone(s), one per band
        bounds = {"Normal": (0, f.epi), "Elevated": (f.epi, f.high), "High": (f.high, ymax)}
        groups = [[0, future[0][0]]]
        if future[1][0] != future[0][0]:
            groups.append([1, future[1][0]])
        for k, (i, band) in enumerate(groups):
            lo, hi = bounds[band]
            x0 = x(len(d) + i) - step * 0.45
            x1 = x(len(d) + (1 if len(groups) == 1 else i)) + step * 0.45
            parts.append(f"<rect x='{x0:.1f}' y='{y(hi):.1f}' width='{min(x1, W) - x0:.1f}' "
                         f"height='{max(y(lo) - y(hi), 6):.1f}' rx='12' fill='{T.BANDS[band]['fill']}' fill-opacity='0.55'/>")
    if has_lines:
        parts.append(f"<line x1='0' x2='{W}' y1='{y(f.epi):.1f}' y2='{y(f.epi):.1f}' stroke='{T.AMBER_LINE}' "
                     f"stroke-width='2' stroke-dasharray='6 6'/>")
        parts.append(f"<line x1='0' x2='{W}' y1='{y(f.high):.1f}' y2='{y(f.high):.1f}' stroke='{T.CORAL}' "
                     f"stroke-width='2' stroke-dasharray='6 6'/>")
    pts = [(x(i), y(v)) for i, v in enumerate(sig) if pd.notna(v)]
    if pts:
        parts.append(f"<polyline points='{' '.join(f'{a:.1f},{b:.1f}' for a, b in pts)}' fill='none' stroke='{T.INK}' "
                     f"stroke-width='4' stroke-linejoin='round' stroke-linecap='round'/>")
        imputed = d["imputed"].astype(bool).tolist() if "imputed" in d else [False] * len(d)
        for i, v in enumerate(sig):                          # estimated (filled-gap) weeks: small hollow points
            if pd.notna(v) and imputed[i]:
                parts.append(f"<circle cx='{x(i):.1f}' cy='{y(v):.1f}' r='4' fill='#FFFFFF' stroke='{T.INK}' stroke-width='2'/>")
        lx, ly = pts[-1]
        if future:
            fx = [(x(len(d) + i), y(v)) for i, (_, v) in enumerate(future)]
            chain = [(lx, ly)] + fx
            parts.append(f"<polyline points='{' '.join(f'{a:.1f},{b:.1f}' for a, b in chain)}' fill='none' "
                         f"stroke='{T.INK}' stroke-width='3' stroke-linecap='round' stroke-dasharray='0.1 8'/>")
            for a, b in fx:
                parts.append(f"<circle cx='{a:.1f}' cy='{b:.1f}' r='7' fill='#FFFFFF' stroke='{T.INK}' stroke-width='3'/>")
        parts.append(f"<circle cx='{lx:.1f}' cy='{ly:.1f}' r='6.5' fill='{T.INK}'/>")
    svg = svg_img(f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='-8 -8 {W + 16} {H + 16}'>{''.join(parts)}</svg>",
                  f"Flu-like share, last {len(d)} weeks{' and the 2-week forecast' if future else ''}",
                  "width:100%;height:auto")
    leg = [f"<span><b style='color:{T.INK}'>—</b> your flu-like share</span>"]
    if has_lines:
        leg += [f"<span style='color:{T.AMBER_LINE}'>- - <span style='color:{T.INK_SOFT}'>your normal line</span></span>",
                f"<span style='color:{T.CORAL}'>- - <span style='color:{T.INK_SOFT}'>your High line</span></span>"]
    if future:
        leg.append(f"<span><span style='display:inline-block;width:10px;height:10px;border-radius:3px;"
                   f"background:{T.BANDS[future[0][0]]['fill']};vertical-align:-1px'></span> forecast zone · "
                   f"○ expected</span>")
    return svg + ("<div class='fw-small' style='display:flex;gap:16px;flex-wrap:wrap;margin-top:12px'>"
                  + "".join(leg) + "</div>")


def progress_card(have, to_go):
    """'19 of 52 weeks · 33 to go' as a chunky bar (lilac track, ink fill), for hospitals without a forecast yet.
    `to_go` comes from the engine (weeks until the next season starts, when lines become possible)."""
    total = have + to_go
    pct = 100 * have / total if total else 100
    return (f"<div class='fw-card'>"
            f"<div style='display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:6px'>"
            f"<span class='fw-title'>Your progress</span>"
            f"<span class='fw-display' style='font-weight:700;font-size:16px;letter-spacing:-0.02em'>"
            f"{have} of {total} weeks · {to_go} to go</span></div>"
            f"<div style='background:{T.LILAC};border-radius:999px;height:22px;margin:16px 0 12px;overflow:hidden'>"
            f"<div style='background:{T.INK};height:100%;width:{pct:.1f}%;border-radius:999px'></div></div>"
            f"<div style='font-size:15px;color:{T.INK_SOFT}'>Forecasts unlock when you reach one full season.</div></div>")


# ---------------------------------------------------------------- data health / checks

def check_status(report):
    """(chip text, background, text colour) for a DataCheckReport."""
    if report is None:
        return "No data yet", T.LILAC, T.LILAC_TEXT
    if not report.ok:
        return "Needs a fix", T.HIGH_TRACK, "#8A2414"
    if report.warnings:
        n = len(report.warnings)
        return f"{n} warning{'s' if n != 1 else ''}", T.YELLOW, T.INK
    return "All good", T.MINT, T.BANDS["Normal"]["text"]


def check_rows(report):
    """Each check item as a row: icon, plain message, affected weeks. Blocking first."""
    rows = []
    for kind, items in (("block", report.blocking), ("warn", report.warnings)):
        for it in items:
            icon, colour = ("✕", T.CORAL) if kind == "block" else ("!", T.AMBER_LINE)
            weeks = ""
            if it.weeks:
                shown = ", ".join(esc(str(w)) for w in it.weeks[:6])
                weeks = (f"<div class='fw-small' style='margin-top:2px'>Weeks: {shown}"
                         f"{f' and {len(it.weeks) - 6} more' if len(it.weeks) > 6 else ''}</div>")
            rows.append(f"<div style='display:flex;gap:12px;align-items:flex-start;background:{T.LILAC_SOFT};"
                        f"border-radius:16px;padding:12px 14px'>"
                        f"<span style='flex:none;width:26px;height:26px;border-radius:50%;background:{colour};color:#FFFFFF;"
                        f"display:flex;align-items:center;justify-content:center;font-weight:700'>{icon}</span>"
                        f"<div><div style='font-size:15px'>{esc(it.message)}</div>{weeks}</div></div>")
    return "<div style='display:flex;flex-direction:column;gap:8px'>" + "".join(rows) + "</div>"


# ---------------------------------------------------------------- full charts (plotly)

def _style(fig, height):
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=10, b=8), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Outfit, sans-serif", size=13, color=T.INK),
                      legend=dict(orientation="h", y=-0.18, x=0), hoverlabel=dict(font_family="Outfit, sans-serif"))
    fig.update_xaxes(showgrid=False, linecolor=T.CARD_BORDER)
    fig.update_yaxes(gridcolor="#F1EADF", zeroline=False)
    return fig


def full_chart(feat, f, series):
    """The full history (last 2 years): flu-like share, own or estimated lines per season, forecast weeks."""
    d = feat.tail(104).copy()
    d["date"] = pd.to_datetime(d["week_start_date"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d["date"], y=d["signal"], mode="lines", name="Your flu-like share (%)",
                             line=dict(color=T.INK, width=3)))
    imp = d[d["imputed"].astype(bool)]
    if len(imp):
        fig.add_trace(go.Scatter(x=imp["date"], y=imp["signal"], mode="markers", name="Estimated week (filled gap)",
                                 marker=dict(size=9, color="white", line=dict(color=T.INK, width=2))))
    label = {"own": "your own", "provisional": "estimated"}
    for col, colour, title in (("epi_thr", T.AMBER_LINE, "Normal line"), ("high_thr", T.CORAL, "High line")):
        for kind in d["lines_kind"].dropna().unique():
            g = d[d["lines_kind"] == kind]
            fig.add_trace(go.Scatter(x=g["date"], y=g[col], mode="lines", line_shape="hv",
                                     name=f"{title} ({label.get(kind, kind)})",
                                     line=dict(color=colour, width=2, dash="dash" if kind == "provisional" else "solid")))
    if f.lines_kind == "provisional":                        # own past peaks, for reference only
        s = series[series["season"] < series["season"].iloc[-1]]
        if len(s):
            peaks = s.loc[s.groupby("season")["signal"].idxmax().values]
            fig.add_trace(go.Scatter(x=pd.to_datetime(peaks["week_start_date"]), y=peaks["signal"], mode="markers",
                                     name="Your past peak (reference only)",
                                     marker=dict(symbol="triangle-up", size=11, color=T.CORAL)))
    for i, hz in enumerate(f.horizons):                      # forecast weeks shaded in their band colour;
        start = pd.Timestamp(hz.week_start)                  # one label for both, so they never overlap
        fig.add_vrect(x0=start, x1=start + pd.Timedelta(days=7), line_width=0, opacity=0.55,
                      fillcolor=T.BANDS[hz.band]["fill"],
                      **({"annotation_text": "forecast", "annotation_position": "top right"} if i == 0 else {}))
    _style(fig, 400)
    fig.update_yaxes(title="% of visits that are flu-like", rangemode="tozero")
    return fig


def backtest_strip(bt, weeks=78):
    """What happened vs what FluWatch said 1 week before, for the last ~1.5 years of past weeks."""
    tl = bt.timeline.tail(weeks)
    if not len(tl):
        return None
    z = [[RANK[b] for b in tl["band"]], [RANK[b] for b in tl["forecast_1wk_before"]]]
    c = [T.BANDS[b]["fill"] for b in ("Normal", "Elevated", "High")]
    fig = go.Figure(go.Heatmap(
        z=z, x=pd.to_datetime(tl["week_start_date"]), y=["What happened", "FluWatch, 1 week before"],
        zmin=0, zmax=2, showscale=False, xgap=2, ygap=6,
        colorscale=[[0, c[0]], [0.33, c[0]], [0.34, c[1]], [0.66, c[1]], [0.67, c[2]], [1, c[2]]],
        customdata=[tl["band"], tl["forecast_1wk_before"]], hovertemplate="%{x|%d %b %Y}: %{customdata}<extra></extra>"))
    return _style(fig, 150)


# ================================================================ Phase 3: Prepare page

def _icon(paths):
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24' fill='none' "
           f"stroke='{T.INK}' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>{paths}</svg>")
    return svg_img(svg, "", "width:24px;height:24px")


ICONS = {   # simple line icons (inline SVG via <img>, no emoji)
    "beds": _icon("<path d='M3 18V7'/><path d='M3 14h18v4'/><path d='M21 14v-2a3 3 0 0 0-3-3h-7v5'/>"
                  "<circle cx='7' cy='11' r='2'/>"),
    "staff": _icon("<circle cx='9' cy='8' r='3'/><path d='M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6'/>"
                   "<circle cx='17' cy='9' r='2.5'/><path d='M16 14.2c2.8.3 5 2.7 5 5.8'/>"),
    "medicines": _icon("<rect x='3' y='9' width='18' height='6' rx='3' transform='rotate(-45 12 12)'/>"
                       "<path d='M9.5 9.5l5 5'/>"),
    "vaccines": _icon("<path d='M18 2l4 4'/><path d='M16 4l4 4'/><path d='M19 7L8.5 17.5 5 19l1.5-3.5L17 5'/>"
                      "<path d='M10 9l5 5'/><path d='M2 22l3-3'/>"),
}

RESOURCE_SETTINGS_GROUPS = {"beds": ["Beds"], "staff": ["Beds", "Staff"], "medicines": ["Medicines and tests"],
                            "vaccines": ["Vaccines"]}


def num(x):
    """5.0 -> '5', 5.5 -> '5.5', 1200 -> '1,200'."""
    return f"{x:,.1f}".rstrip("0").rstrip(".")


def extra_text(q, unit):
    """'+5 nurse hours a day' or 'About normal'."""
    return "About normal" if q.about_normal() else f"+{num(q.extra())} {unit}"


TONE = {"ok": (T.MINT, T.BANDS["Normal"]["text"]), "warn": (T.YELLOW, T.INK), "bad": (T.HIGH_TRACK, "#8A2414")}


def status_chip(text, tone):
    bg, fg = TONE.get(tone, (T.LILAC, T.LILAC_TEXT))
    return pill(esc(text), bg, fg, extra="font-size:14px;padding:7px 14px")


SHORT_STATUS = {"Push vaccination now": "Push now"}     # card-face wording (the brief keeps the full one)


def stock_text(w):
    return "Plenty of stock" if w == float("inf") else f"Stock for about {num(round(w))} week{'s' if round(w) != 1 else ''}"


def card_head(res):
    """Icon, title and at most ONE chip (the card's status)."""
    chips = (status_chip(SHORT_STATUS.get(res.status, res.status), res.status_tone)
             if res.ready and res.status else "")                                   # no chip if not set
    return (f"<div style='display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap'>"
            f"<div style='display:flex;align-items:center;gap:10px'>{ICONS[res.key]}"
            f"<span class='fw-title' style='margin:0'>{res.title}</span></div>"
            f"<div style='display:flex;gap:6px;flex-wrap:wrap'>{chips}</div></div>")


def big_line(text, small=""):
    tail = f" <span class='fw-aside'>{small}</span>" if small else ""
    return (f"<div class='fw-display' style='font-weight:800;font-size:34px;line-height:1.05;letter-spacing:-0.03em;"
            f"margin-top:16px'>{text}{tail}</div>")


def second_line(text):
    return (f"<div class='fw-display' style='font-weight:700;font-size:21px;line-height:1.1;letter-spacing:-0.02em;"
            f"margin-top:8px;color:{T.INK_SOFT}'>{text}</div>")


def face_text(q, unit, name):
    """'+5 nurse hrs/day', or 'Nurse hours about normal'."""
    return f"{name} about normal" if q.about_normal() else f"+{num(q.extra())} {unit}"


def card_face(res):
    """The face of a ready resource card: one big number and at most one smaller second line."""
    if res.key == "beds":
        q = res.quantities[0]
        return big_line(face_text(q, "bed" if q.extra() == 1 else "beds", "Beds"))
    if res.key == "staff":
        nurse, clin = res.quantities
        return big_line(face_text(nurse, "nurse hrs/day", "Nurse hours")) + second_line(
            face_text(clin, "doctor hrs/week", "Doctor hours"))
    if res.key == "medicines":
        kits, av = res.quantities
        return big_line(face_text(kits, "test kits", "Test kits")) + second_line(
            face_text(av, "antiviral courses", "Antiviral courses"))
    return big_line(f"{num(res.extra_info['staff_doses'])} staff doses to go")


def range_text(q, unit):
    """'Range +7 to +19 test kits, likely +14' (extra vs a normal week; below normal reads 'normal')."""
    lo, mid, hi = (max(q.extra(w), 0) for w in ("low", "likely", "high"))

    def f(x):
        return f"+{num(x)}" if x > 0 else "normal"
    if lo == hi:
        return f"{f(hi)} {unit} whether the week is quieter or busier than expected"
    return f"Range {f(lo)} to {f(hi)} {unit}, likely {f(mid)}"


def card_details(res):
    """Everything moved off the card face: ranges, totals, the vaccine extras and missing-number hints, then
    'how we got this'. Returns HTML."""
    lines = []
    if res.key == "beds":
        q = res.quantities[0]
        lines += [range_text(q, "beds"),
                  f"About {num(q.total())} flu bed{'s' if q.total() != 1 else ''} in use "
                  f"(normal week: about {num(round_normal(q))})."]
        if not res.status:
            lines.append("Add the flu beds you can normally use (below) to see if they fit.")
    elif res.key == "staff":
        nurse, clin = res.quantities
        shifts = res.extra_info["shifts"]
        lines += [f"Nurse hours: {range_text(nurse, 'h a day')}"
                  + ("" if nurse.about_normal() else f" (≈ +{num(shifts)} shift{'s' if shifts != 1 else ''})"),
                  f"Doctor hours: {range_text(clin, 'h a week')}",
                  f"In total about {num(nurse.total())} nurse hours a day and {num(clin.total())} doctor hours "
                  f"a week for flu."]
    elif res.key == "medicines":
        kits, av = res.quantities
        lines += [f"Test kits: {range_text(kits, 'kits')}", f"Antivirals: {range_text(av, 'courses')}",
                  f"In total about {num(kits.total())} test kits and {num(av.total())} antiviral courses a week."]
    else:
        v = res.extra_info
        if v.get("patient_doses_week") is not None:
            lines.append(f"{num(v['patient_doses_week'])} patient doses a week")
        else:
            lines.append("Add how many visitors are offered a shot and accept (below, under More) to see patient doses.")
        if v.get("weeks_of_stock") is not None:
            lines.append(stock_text(v["weeks_of_stock"]))
        elif v.get("patient_doses_week") is not None:
            lines.append("Add your doses in stock (below, under More) to see how long they last.")
        lines.append("Vaccine needs don't change with the forecast; only how urgent they are.")
    body = "".join(f"<div>{esc(t)}</div>" for t in lines)
    how = "".join(f"<div>{esc(h)}</div>" for h in res.how)
    return (f"<div style='display:flex;flex-direction:column;gap:6px;font-size:15px'>{body}</div>"
            f"<div class='fw-label' style='margin-top:12px'>How we got this</div>"
            f"<div style='display:flex;flex-direction:column;gap:6px;font-size:14px;color:{T.INK_SOFT}'>{how}</div>")


def round_normal(q):
    from src.prepare import round_step
    return round_step(q.normal, q.step)


def checklist_number(resource_key, plan):
    """The number attached to a checklist item, or '' (e.g. 'about +14 test kits vs a normal week')."""
    res = plan.resources.get(resource_key) if resource_key else None
    if res is None or not res.ready:
        return ""
    if resource_key == "beds":
        q = res.quantities[0]
        fit = f" · {res.status}" if res.status else ""
        return "about normal" if q.about_normal() else f"about +{num(q.extra())} bed{'s' if q.extra() != 1 else ''}{fit}"
    if resource_key == "staff":
        n, c = res.quantities
        return f"{extra_text(n, 'nurse h a day').lower()}, {extra_text(c, 'clinician h a week').lower()} vs normal"
    if resource_key == "medicines":
        k, a = res.quantities
        return f"{extra_text(k, 'test kits').lower()}, {extra_text(a, 'antiviral courses').lower()} vs normal"
    v = res.extra_info
    return f"{num(v['staff_doses'])} staff doses to go"


def settings_note(x):
    """Pill text when the numbers are not the hospital's own: demo settings, or example values (unedited)."""
    if getattr(x, "demo", False) or getattr(x, "demo_settings", False):
        return "Demo settings: replace with yours"
    if getattr(x, "example", False) or getattr(x, "example_settings", False):
        from src.prepare import PRESET_LABELS
        preset = PRESET_LABELS.get(getattr(x, "preset", None))
        return f"Example values for a {preset} · adjust anytime" if preset else "Example values: replace with yours"
    return ""


def settings_pill(x):
    """The ONE settings pill on the Prepare hero: 'Demo settings', 'Example values · CHC', 'Your numbers'."""
    from src.prepare import PRESET_SHORT
    if getattr(x, "demo", False):
        return "Demo settings"
    if getattr(x, "example", False):
        short = PRESET_SHORT.get(getattr(x, "preset", None))
        return f"Example values · {short}" if short else "Example values"
    if not (set(getattr(x, "values", {}) or {}) - {"shifts_per_day"}):
        return "No numbers yet"
    return "Your numbers"


def preview_line(res):
    """One line under a form step: that card's result for next week with the numbers as typed."""
    if not res.ready:
        return "Answer the questions above to see this card."
    q = res.quantities
    if res.key == "beds":
        b = q[0]
        vs = "same as a normal week" if b.about_normal() else f"+{num(b.extra())} vs a normal week"
        fit = f" · {res.status}" if res.status else ""
        return f"About {num(b.total())} flu bed{'s' if b.total() != 1 else ''} in use, {vs}{fit}"
    if res.key == "staff":
        n, c = q
        shifts = f" (≈ +{res.extra_info['shifts']:g} shifts)" if not n.about_normal() else ""
        return f"{extra_text(n, 'nurse hours a day')}{shifts}, {extra_text(c, 'clinician hours a week').lower()}"
    if res.key == "medicines":
        k, a = q
        return f"{extra_text(k, 'test kits')}, {extra_text(a, 'antiviral courses').lower()}"
    v = res.extra_info
    wk = v.get("weeks_of_stock")
    stock = ("" if wk is None else ", plenty of stock" if wk == float("inf")
             else f", stock for about {num(round(wk))} week{'s' if round(wk) != 1 else ''}")
    patients = ("" if v.get("patient_doses_week") is None
                else f", {num(v['patient_doses_week'])} patient doses a week")
    return f"{num(v['staff_doses'])} staff doses to go{patients}{stock}"


def prepare_hero_text(plan):
    """(headline, multiple line or '', line, small) for the Prepare hero."""
    extra = plan.extra_visits
    head = "About normal" if extra is None or extra <= 0 else f"+{num(extra)} flu visits"
    mult = plan.multiple
    show_mult = mult is not None and not (plan.band == "Normal" and mult < 1.2)
    line = ("About a normal week. Keep routine stock." if plan.band == "Normal"
            else "Expect a busier week than normal. Here's what to ready.")
    v = plan.visits
    small = f"{num(v['low'])}–{num(v['high'])} flu-like visits expected"
    if plan.baseline is not None:
        small += f" · normal is about {num(round(plan.baseline))}"
    return head, (f"about {mult:.1f}× a normal week" if show_mult else ""), line, small


# ---------------------------------------------------------------- weekly brief (one page, prints to PDF)

def _font_face():
    from pathlib import Path
    d = Path(__file__).resolve().parent / "static" / "fonts"
    out = ""
    for fam, f in (("Unbounded", "unbounded-latin.woff2"), ("Outfit", "outfit-latin.woff2")):
        b64 = base64.b64encode((d / f).read_bytes()).decode("ascii")
        out += (f"@font-face{{font-family:'{fam}';font-weight:100 900;"
                f"src:url(data:font/woff2;base64,{b64}) format('woff2');}}")
    return out


def weekly_brief(ws, f, plans, tier_title, items, data_to):
    """A self-contained one-page HTML brief (fonts embedded, print stylesheet)."""
    p1, p2 = plans[1], plans[2]

    def res_row(key, title):
        cells = []
        for p in (p1, p2):
            r = p.resources[key]
            if not r.ready:
                cells.append("<td class='muted'>Add your numbers</td>")
                continue
            if key == "vaccines":
                v = r.extra_info
                patients = ("" if v.get("patient_doses_week") is None
                            else f" · <b>{num(v['patient_doses_week'])}</b> patient doses a week")
                cells.append(f"<td><b>{num(v['staff_doses'])}</b> staff doses to go{patients}"
                             f"<br><span class='muted'>{esc(r.status)}</span></td>")
                continue
            parts = []
            for qq in r.quantities:
                lo, hi = max(qq.extra('low'), 0), max(qq.extra('high'), 0)
                unit = "bed" if qq.label == "beds" and qq.extra() == 1 else qq.label
                rng = f"+{num(hi)} in every case" if lo == hi else f"range +{num(lo)} to +{num(hi)}"
                parts.append(f"<b>{esc(extra_text(qq, unit))}</b> <span class='muted'>({rng}; "
                             f"total about {num(qq.total())})</span>")
            status = f"<br><span class='muted'>{esc(r.status)}</span>" if r.status else ""
            cells.append("<td>" + "<br>".join(parts) + f"{status}</td>")
        return f"<tr><th>{title}</th>{''.join(cells)}</tr>"

    def outlook_cell(p):
        head, mult, _, small = prepare_hero_text(p)
        return (f"<td><div class='band' style='background:{T.BANDS[p.band]['fill']};color:{T.BANDS[p.band]['text']}'>"
                f"{p.band}</div><b>{head}</b>{' · ' + mult if mult else ''}<br><span class='muted'>{small}</span></td>")

    note = settings_note(p1)
    demo_note = f"<p class='pill'>{note}</p>" if note else ""
    check = "".join(f"<li>☐ {esc(t)}{' — ' + esc(n) if n else ''}</li>" for t, n in items)
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>FluWatch weekly brief: {esc(ws.name)}</title>
<style>{_font_face()}
@page {{ size: A4; margin: 14mm; }}
body {{ font-family: 'Outfit', system-ui, sans-serif; color: {T.INK}; background: #fff; margin: 0; padding: 28px;
       font-size: 14px; line-height: 1.4; }}
.wrap {{ max-width: 860px; margin: 0 auto; }}
h1, h2, .display {{ font-family: 'Unbounded', 'Outfit', sans-serif; letter-spacing: -0.03em; }}
h1 {{ font-size: 26px; margin: 0; }} h2 {{ font-size: 16px; margin: 22px 0 8px; }}
.top {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid {T.INK};
        padding-bottom: 12px; }}
.logo {{ display: flex; align-items: center; gap: 10px; }}
.muted {{ color: {T.INK_SOFT}; font-size: 12.5px; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ text-align: left; vertical-align: top; padding: 9px 8px; border-bottom: 1px solid {T.CARD_BORDER}; }}
thead th {{ font-size: 12.5px; color: {T.INK_SOFT}; font-weight: 600; }}
tbody th {{ width: 150px; font-family: 'Unbounded', sans-serif; font-size: 13px; }}
.band {{ display: inline-block; border-radius: 999px; padding: 3px 12px; font-weight: 700; font-size: 12.5px;
         margin: 0 8px 4px 0; }}
.pill {{ display: inline-block; background: {T.LILAC}; color: {T.LILAC_TEXT}; border-radius: 999px;
         padding: 4px 12px; font-size: 12.5px; margin: 10px 0 0; }}
ul {{ list-style: none; padding: 0; margin: 0; }} li {{ padding: 5px 0; }}
.foot {{ margin-top: 26px; padding-top: 10px; border-top: 1px solid {T.CARD_BORDER}; font-size: 12px;
         color: {T.INK_SOFT}; display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }}
@media print {{ body {{ padding: 0; }} }}
@media (max-width: 600px) {{ body {{ padding: 16px; font-size: 13px; }} tbody th {{ width: 78px; font-size: 11.5px; }}
  th, td {{ padding: 8px 5px; }} }}
</style></head><body><div class="wrap">
<div class="top"><div class="logo">{svg_img(LOGO_SVG, 'FluWatch', 'width:34px;height:34px')}
<span class="display" style="font-weight:800;font-size:22px">fluwatch</span></div>
<div style="text-align:right"><b>{esc(ws.name)}</b><br><span class="muted">Weekly brief · data to {day(data_to)}</span></div></div>
{demo_note}
<h2>Outlook</h2>
<table><thead><tr><th></th><th>Next week · {week_range(p1.week_start)}</th><th>Week after · {week_range(p2.week_start)}</th></tr></thead>
<tbody><tr><th>Flu-like visits</th>{outlook_cell(p1)}{outlook_cell(p2)}</tr></tbody></table>
<h2>What to get ready (extra vs a normal week)</h2>
<table><thead><tr><th></th><th>Next week</th><th>Week after</th></tr></thead><tbody>
{res_row('beds', 'Beds')}{res_row('staff', 'Staff')}{res_row('medicines', 'Medicines and tests')}{res_row('vaccines', 'Vaccines')}
</tbody></table>
<h2>Checklist: {esc(tier_title)}</h2><ul>{check}</ul>
<div class="foot"><span>Planning estimates from your own settings. Not orders, not a diagnosis.</span>
<span>Confidence: {esc(f.confidence)} · {"Demo data, built from real public surveillance data." if ws.is_demo else "Weekly totals only, never patient data."}</span></div>
</div></body></html>"""
