"""EpiTrend look and feel: colours, CSS, logo, small HTML helpers and plotly defaults.

Rule of the design: colour is used ONLY to signal flu level (Low / Medium / High), like a weather
warning. Everything else is navy, greys and white.
"""
from html import escape
from pathlib import Path

import streamlit as st

STATIC = Path(__file__).resolve().parent / "static"
LOGO_SVG = STATIC / "logo.svg"          # mark + "EpiTrend" wordmark (sidebar)
MARK_PNG = STATIC / "mark.png"          # mark only (browser tab, collapsed sidebar)

# ---------------------------------------------------------------------------
# Colours
# ---------------------------------------------------------------------------
NAVY = "#12355B"        # controls, links, logo (never a band colour)
TEXT = "#0F1B2D"
MUTED = "#5B6676"
BORDER = "#E3E7ED"
PAGE = "#F6F8FA"

# Band colours: used everywhere (map, chips, chart, replay, briefing)
BAND = {
    "Low": {"fill": "#D6E6F5", "text": "#1D4E7A", "meaning": "below epidemic line"},
    "Medium": {"fill": "#F2B33D", "text": "#3B2A05", "meaning": "between lines"},
    "High": {"fill": "#C2410C", "text": "#FFFFFF", "meaning": "above High line"},
}
STALE = {"fill": "#E5E7EB", "text": "#4B5563", "meaning": "data older than the rest"}

ILI_LINE = "#0F1B2D"
EPI_LINE = "#B7791F"
HIGH_LINE = "#C2410C"


def band_style(band):
    return BAND.get(band, STALE)


def rgba(hex_colour, alpha):
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


# ---------------------------------------------------------------------------
# Logo (navy rounded square with a white rising line)
# ---------------------------------------------------------------------------
MARK_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="{s}" height="{s}">'
            '<rect width="32" height="32" rx="7" fill="#12355B"/>'
            '<polyline points="6,22 12,17 17,19.5 26,9" fill="none" stroke="#fff" stroke-width="3" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>')


def mark(size=28):
    return MARK_SVG.format(s=size)


# ---------------------------------------------------------------------------
# CSS (injected once per run from dashboard.py)
# ---------------------------------------------------------------------------
CSS = f"""
<style>
/* hide Streamlit chrome so it reads as a product */
#MainMenu, [data-testid="stMainMenu"], [data-testid="stAppDeployButton"], footer {{display: none !important;}}
header[data-testid="stHeader"] {{background: transparent;}}
[data-testid="stMainBlockContainer"], .block-container {{max-width: 1200px; padding-top: 1.25rem; padding-bottom: 2rem;}}
h1, h2, h3, h4, .fw-display {{font-family: "Space Grotesk", "Inter", sans-serif; letter-spacing: -0.01em;}}

/* cards: any st.container(key="card...") */
[class*="st-key-card"] {{background: #fff; border: 1px solid {BORDER}; border-radius: 12px; padding: 20px 24px;}}
.st-key-hdr {{background: #fff; border: 1px solid {BORDER}; border-radius: 12px; padding: 10px 20px;}}
.st-key-hdr h1 {{font-size: 22px; margin: 0; padding: 0;}}

/* text helpers */
.fw-muted {{color: {MUTED}; font-size: 13px; line-height: 1.5;}}
.fw-label {{color: {MUTED}; font-size: 13px; margin-bottom: 6px;}}
.fw-section {{font-family: "Space Grotesk", "Inter", sans-serif; font-size: 18px; font-weight: 600; color: {TEXT}; margin: 0 0 4px 0;}}
.fw-big {{font-family: "Space Grotesk", "Inter", sans-serif; font-size: 26px; font-weight: 600; color: {TEXT}; line-height: 1.25;}}
.fw-hero {{font-family: "Space Grotesk", "Inter", sans-serif; font-size: 30px; font-weight: 600; color: {TEXT}; line-height: 1.2;}}
.fw-hero .sep {{color: #A0AAB8; font-weight: 400; padding: 0 6px;}}
.fw-why {{font-size: 15px; color: {TEXT}; margin: 14px 0 4px 0;}}

/* chips and pills */
.fw-chip {{display: inline-block; padding: 2px 10px; border-radius: 999px; font-weight: 600; font-size: 13px; line-height: 20px; white-space: nowrap;}}
.fw-pill {{display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 13px; line-height: 18px; border: 1px solid {BORDER}; background: {PAGE}; color: #4B5563; white-space: nowrap; margin-left: 6px;}}
.fw-pill .dot {{display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: #2F855A; margin-right: 6px; vertical-align: 1px;}}
.fw-pill.demo {{background: #EEF2F7; color: {NAVY}; border-color: #C9D4E3; font-weight: 600;}}
.fw-pills {{text-align: right; line-height: 2.1;}}

/* KPI cards */
.fw-kpi {{background: #fff; border: 1px solid {BORDER}; border-radius: 12px; padding: 14px 16px; min-height: 96px;}}
.fw-kpi .lbl {{color: {MUTED}; font-size: 13px;}}
.fw-kpi .val {{font-size: 22px; font-weight: 600; margin-top: 8px; color: {TEXT}; font-family: "Space Grotesk", "Inter", sans-serif;}}
.fw-kpi .sub {{color: {MUTED}; font-size: 13px; margin-top: 4px;}}
.st-key-kpi_alerts {{background: #fff; border: 1px solid {BORDER}; border-radius: 12px; padding: 14px 16px; min-height: 96px; gap: 0;}}
.st-key-kpi_alerts .lbl {{color: {MUTED}; font-size: 13px;}}
.st-key-kpi_alerts .val {{font-size: 22px; font-weight: 600; margin-top: 8px; color: {TEXT}; font-family: "Space Grotesk", "Inter", sans-serif;}}
.st-key-kpi_alerts [data-testid="stPageLink"] a {{padding: 0; margin-top: 2px;}}
.st-key-kpi_alerts [data-testid="stPageLink"] p {{font-size: 13px; color: {NAVY};}}

/* forecast strip: Now -> Next week -> In 2 weeks */
.fw-strip {{display: flex; gap: 12px; margin-top: 18px; align-items: stretch;}}
.fw-step {{flex: 1; min-width: 0;}}
.fw-tile {{border-radius: 10px; padding: 12px 16px; min-height: 76px;}}
.fw-tile .when {{font-size: 13px; opacity: 0.85;}}
.fw-tile .band {{font-size: 24px; font-weight: 700; margin-top: 2px; font-family: "Space Grotesk", "Inter", sans-serif;}}
.fw-tile.forecast {{border: 1.5px dashed rgba(15,27,45,0.35);}}
.fw-under {{font-size: 13px; color: {MUTED}; margin-top: 6px;}}
.fw-arrow {{align-self: center; color: #A0AAB8; font-size: 20px; margin-top: -22px;}}

/* chance bar */
.fw-bar {{display: flex; height: 10px; border-radius: 5px; overflow: hidden; background: {STALE['fill']};}}
.fw-bar-labels {{display: flex; justify-content: space-between; font-size: 13px; color: {MUTED}; margin-top: 6px;}}

/* notices */
.fw-note {{background: {PAGE}; border: 1px solid {BORDER}; border-radius: 10px; padding: 10px 14px; font-size: 13px; color: #4B5563; margin-top: 12px;}}
.fw-notice {{border-left: 4px solid {NAVY}; padding: 4px 0 4px 16px;}}
.fw-notice .kicker {{font-size: 13px; color: {NAVY}; font-weight: 600;}}

/* list rows (States to watch, inbox) */
.fw-row {{display: flex; align-items: center; justify-content: space-between; padding: 9px 0; border-bottom: 1px solid #EEF1F5; font-size: 14px; gap: 8px;}}
.fw-row:last-child {{border-bottom: none;}}
.fw-row .name {{flex: 1; color: {TEXT};}}
.fw-row .num {{font-variant-numeric: tabular-nums; color: {TEXT}; font-weight: 600; min-width: 42px; text-align: right;}}

/* footer */
.fw-footer {{color: #7A8594; font-size: 13px; text-align: center; margin-top: 28px; padding-top: 14px; border-top: 1px solid {BORDER};}}

/* sidebar workspace box */
.fw-ws {{font-size: 13px; color: {MUTED}; line-height: 1.6; border-top: 1px solid {BORDER}; padding-top: 12px; margin-top: 8px;}}
.fw-ws b {{color: {TEXT}; font-weight: 600;}}

a {{color: {NAVY};}}
</style>
"""


def apply():
    st.html(CSS)


# ---------------------------------------------------------------------------
# HTML helpers (rendered with st.html)
# ---------------------------------------------------------------------------
def chip(band, label=None):
    """Rounded pill in the band's colour. Unknown band -> grey 'n/a'."""
    s = band_style(band)
    text = escape(label if label is not None else (band or "n/a"))
    return f"<span class='fw-chip' style='background:{s['fill']};color:{s['text']}'>{text}</span>"


def pill(text, kind=""):
    dot = "<span class='dot'></span>" if kind == "live" else ""
    return f"<span class='fw-pill {kind}'>{dot}{escape(text)}</span>"


def kpi(label, value_html, sub=""):
    return (f"<div class='fw-kpi'><div class='lbl'>{escape(label)}</div><div class='val'>{value_html}</div>"
            f"<div class='sub'>{sub}</div></div>")


def tile(when, band, under, forecast=False):
    s = band_style(band)
    cls = "fw-tile forecast" if forecast else "fw-tile"
    return (f"<div class='fw-step'><div class='{cls}' style='background:{s['fill']};color:{s['text']}'>"
            f"<div class='when'>{escape(when)}</div><div class='band'>{escape(band or 'n/a')}</div></div>"
            f"<div class='fw-under'>{escape(under)}</div></div>")


def strip(tiles):
    arrow = "<div class='fw-arrow'>&rarr;</div>"
    return "<div class='fw-strip'>" + arrow.join(tiles) + "</div>"


def chance_bar(p_low, p_med, p_high, names=None):
    """One thin stacked bar Low | Medium | High, labelled under each end.
    names: optional display names, e.g. {"Low": "Normal", "Medium": "Elevated", "High": "High"}."""
    parts, labels = [], []
    names = names or {}
    for band, p in (("Low", p_low), ("Medium", p_med), ("High", p_high)):
        w = 0 if p is None else max(0.0, float(p)) * 100
        parts.append(f"<div style='width:{w:.1f}%;background:{BAND[band]['fill']}'></div>")
        labels.append(f"<span>{names.get(band, band)} {'n/a' if p is None else f'{100 * p:.0f}%'}</span>")
    return f"<div class='fw-bar'>{''.join(parts)}</div><div class='fw-bar-labels'>{''.join(labels)}</div>"


def link(key_title_url):
    title, url = key_title_url
    return f"<a href='{url}' target='_blank' rel='noopener'>{escape(title)}</a>"


def sources_line(sources):
    return "<div class='fw-muted' style='margin-top:10px'>Source: " + " · ".join(link(s) for s in sources) + "</div>"


# ---------------------------------------------------------------------------
# Plotly defaults
# ---------------------------------------------------------------------------
def style_fig(fig, height=420, legend=False, margin=None):
    fig.update_layout(
        template="simple_white", height=height,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(size=13, family="Inter, sans-serif", color=TEXT),
        margin=margin or dict(l=8, r=8, t=8, b=8),
        showlegend=legend,
        legend=dict(x=0.01, y=0.99, xanchor="left", yanchor="top", bgcolor="rgba(255,255,255,0.85)",
                    bordercolor=BORDER, borderwidth=1, font=dict(size=13)),
        hoverlabel=dict(bgcolor="white", bordercolor=BORDER, font=dict(size=13, color=TEXT)),
    )
    return fig


def show(fig, **kwargs):
    """Draw a figure with OUR template (theme=None stops Streamlit restyling it) and no toolbar."""
    return st.plotly_chart(fig, theme=None, width="stretch", config={"displayModeBar": False}, **kwargs)
