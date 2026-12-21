"""Weekly briefing: one page a manager can forward, as HTML (preview + download) and PDF (reportlab).

Both versions are drawn from the same `brief` dict built on the Weekly briefing page, so they
always say the same thing.
"""
import base64
import io
from html import escape

import style as UI

FOOTER = ("EpiTrend demo · built on CDC ILINet aggregate data · population-level planning support only · "
          "not a diagnostic tool and not a pandemic prediction")


# ---------------------------------------------------------------------------
# Shared geometry for the small trend chart (used by the SVG and the PDF)
# ---------------------------------------------------------------------------
def tint(hex_colour, alpha):
    """Band colour mixed with white, as a solid colour: overlapping week strips then show no seams."""
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02X%02X%02X" % tuple(round(alpha * c + (1 - alpha) * 255) for c in (r, g, b))


def trend_geometry(h, w, ht, pad=4):
    """Scale the last weeks of history into a w x ht box. Returns x(i), y(v) and the top value."""
    n = len(h) + 3                                   # room for the 2 forecast weeks
    top = max(h["ili"].max(), h["high_thr"].max()) * 1.2
    x = lambda i: pad + (w - 2 * pad) * i / (n - 1)  # noqa: E731
    y = lambda v: ht - pad - (ht - 2 * pad) * (v / top)  # noqa: E731 (SVG: y grows downwards)
    return x, y, top, n


def trend_svg(h, b1, b2, w=640, ht=170):
    if h is None or h.empty or h["high_thr"].isna().all():
        return "<div class='fwb-muted'>No trend data available.</div>"
    h = h.reset_index(drop=True)
    x, y, top, n = trend_geometry(h, w, ht)
    parts = [f"<svg viewBox='0 0 {w} {ht}' width='100%' xmlns='http://www.w3.org/2000/svg' "
             "style='display:block'>"]
    for i, r in h.iterrows():                        # light zones, one week at a time (lines change per season)
        x0, x1 = x(i), x(i + 1)
        for lo, hi, band in ((0, r["epi_thr"], "Low"), (r["epi_thr"], r["high_thr"], "Medium"), (r["high_thr"], top, "High")):
            parts.append(f"<rect x='{x0:.1f}' y='{y(hi):.1f}' width='{x1 - x0 + 1:.1f}' height='{y(lo) - y(hi):.1f}' "
                         f"fill='{tint(UI.BAND[band]['fill'], 0.22)}' shape-rendering='crispEdges'/>")
    last = h.iloc[-1]
    for k, band in ((0, b1), (1, b2)):               # forecast weeks: predicted band's zone, dashed border
        if band is None:
            continue
        lo, hi = {"Low": (0, last["epi_thr"]), "Medium": (last["epi_thr"], last["high_thr"]),
                  "High": (last["high_thr"], top)}[band]
        x0 = x(len(h) - 0.5 + k)
        parts.append(f"<rect x='{x0:.1f}' y='{y(hi):.1f}' width='{x(1) - x(0):.1f}' height='{y(lo) - y(hi):.1f}' "
                     f"fill='{UI.BAND[band]['fill']}' fill-opacity='0.75' stroke='#0F1B2D' stroke-opacity='0.5' "
                     "stroke-dasharray='3 2'/>")
    for col, colour in (("epi_thr", UI.EPI_LINE), ("high_thr", UI.HIGH_LINE)):
        pts = " ".join(f"{x(i):.1f},{y(v):.1f} {x(i + 1):.1f},{y(v):.1f}" for i, v in h[col].items())
        parts.append(f"<polyline points='{pts}' fill='none' stroke='{colour}' stroke-width='1.2' stroke-dasharray='4 3'/>")
    pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in h["ili"].items())
    parts.append(f"<polyline points='{pts}' fill='none' stroke='{UI.ILI_LINE}' stroke-width='2.2' stroke-linejoin='round'/>")
    parts.append("</svg>")
    return "".join(parts)


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------
CSS = """
.fwb {font-family: Inter, 'Segoe UI', Arial, sans-serif; color: #0F1B2D; background: #fff; max-width: 760px;
      margin: 0 auto; padding: 28px 32px; border: 1px solid #E3E7ED; border-radius: 12px;}
.fwb-head {display: flex; align-items: center; gap: 12px; border-bottom: 1px solid #E3E7ED; padding-bottom: 14px;}
.fwb-title {font-family: 'Space Grotesk', Inter, sans-serif; font-size: 22px; font-weight: 700;}
.fwb-muted {color: #5B6676; font-size: 13px;}
.fwb-h {font-family: 'Space Grotesk', Inter, sans-serif; font-size: 16px; font-weight: 600; margin: 20px 0 8px;}
.fwb-tiles {display: flex; gap: 10px;}
.fwb-tile {flex: 1; border-radius: 10px; padding: 10px 14px;}
.fwb-tile .w {font-size: 13px; opacity: .85;} .fwb-tile .b {font-size: 20px; font-weight: 700;}
.fwb-sub {font-size: 13px; color: #5B6676; margin-top: 4px;}
.fwb ul {margin: 0; padding-left: 18px; font-size: 14px; line-height: 1.7;}
.fwb table {border-collapse: collapse; width: 100%; font-size: 14px;}
.fwb td {padding: 6px 0; border-bottom: 1px solid #EEF1F5;}
.fwb .chip {display: inline-block; padding: 1px 9px; border-radius: 999px; font-size: 13px; font-weight: 600;}
.fwb-foot {margin-top: 22px; padding-top: 12px; border-top: 1px solid #E3E7ED; color: #7A8594; font-size: 13px;}
"""


def svg_img(svg, width):
    """Inline SVG as an <img> data URI: Streamlit's st.html strips raw <svg> tags, images survive."""
    if not svg.lstrip().startswith("<svg"):
        return svg                                   # e.g. the "no trend data" message
    data = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"<img alt='' src='data:image/svg+xml;base64,{data}' style='width:{width};display:block'>"


def _chip(band):
    s = UI.band_style(band)
    return f"<span class='chip' style='background:{s['fill']};color:{s['text']}'>{escape(band or 'n/a')}</span>"


def build_html(b, standalone=False):
    tiles = "".join(
        f"<div style='flex:1'><div class='fwb-tile' style='background:{UI.band_style(band)['fill']};"
        f"color:{UI.band_style(band)['text']}'><div class='w'>{when}</div><div class='b'>{band or 'n/a'}</div></div>"
        f"<div class='fwb-sub'>{escape(sub)}</div></div>"
        for when, band, sub in b["tiles"])
    actions = "".join(f"<li>{escape(a)}</li>" for a in b["actions"])
    watch = "".join(f"<tr><td>{escape(s)}</td><td>{_chip(band)}</td><td style='text-align:right'>{p} chance of High "
                    "in 2 weeks</td></tr>" for s, band, p in b["watch"])
    body = f"""
<div class='fwb'>
  <div class='fwb-head'>{svg_img(UI.mark(36), '36px')}<div><div class='fwb-title'>Weekly flu briefing</div>
    <div class='fwb-muted'>{escape(b['workspace'])} · service area {escape(b['state'])} · data through {b['date']}</div></div></div>
  <div class='fwb-h'>{escape(b['headline'])}</div>
  <div class='fwb-tiles'>{tiles}</div>
  <div class='fwb-h'>Last 26 weeks and the 2-week forecast</div>
  {svg_img(b['svg'], '100%')}
  <div class='fwb-muted'>Navy: weekly %ILI. Dashed lines: epidemic line (amber) and High line (orange). Boxes on the
    right: forecast band, not a %ILI value.</div>
  <div class='fwb-h'>Recommended actions: {escape(b['tier'])}</div>
  <ul>{actions}</ul>
  <div class='fwb-h'>States to watch</div>
  <table>{watch}</table>
  <div class='fwb-h'>How reliable is this?</div>
  <div style='font-size:14px'>{escape(b['reliability'])}</div>
  <div class='fwb-foot'>{FOOTER}</div>
</div>"""
    if not standalone:
        return f"<style>{CSS}</style>{body}"
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>EpiTrend weekly briefing</title>"
            f"<meta name='viewport' content='width=device-width, initial-scale=1'><style>body{{background:#F6F8FA;"
            f"margin:0;padding:24px}}{CSS}</style></head><body>{body}</body></html>")


# ---------------------------------------------------------------------------
# PDF (reportlab, A4, one page)
# ---------------------------------------------------------------------------
def build_pdf(b):
    from reportlab.lib.colors import HexColor, white
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    W, H = A4
    M = 48                                    # margin
    y = H - M
    navy, muted, text = HexColor(UI.NAVY), HexColor(UI.MUTED), HexColor(UI.TEXT)

    # header: logo mark + title
    c.setFillColor(navy); c.roundRect(M, y - 30, 30, 30, 6, stroke=0, fill=1)
    c.setStrokeColor(white); c.setLineWidth(2.4); c.setLineCap(1); c.setLineJoin(1)
    p = c.beginPath(); pts = [(6, 22), (12, 17), (17, 19.5), (26, 9)]
    p.moveTo(M + pts[0][0] * 30 / 32, y - pts[0][1] * 30 / 32)
    for px, py in pts[1:]:
        p.lineTo(M + px * 30 / 32, y - py * 30 / 32)
    c.drawPath(p, stroke=1, fill=0)
    c.setFillColor(text); c.setFont("Helvetica-Bold", 17); c.drawString(M + 42, y - 14, "Weekly flu briefing")
    c.setFillColor(muted); c.setFont("Helvetica", 9.5)
    c.drawString(M + 42, y - 28, f"{b['workspace']} · service area {b['state']} · data through {b['date']}")
    y -= 52
    c.setStrokeColor(HexColor(UI.BORDER)); c.setLineWidth(0.8); c.line(M, y, W - M, y)

    def heading(t, yy):
        c.setFillColor(text); c.setFont("Helvetica-Bold", 12); c.drawString(M, yy, t)
        return yy - 16

    # headline + tiles
    y = heading(b["headline"], y - 22)
    tw = (W - 2 * M - 20) / 3
    for k, (when, band, sub) in enumerate(b["tiles"]):
        s = UI.band_style(band); x0 = M + k * (tw + 10)
        c.setFillColor(HexColor(s["fill"])); c.roundRect(x0, y - 46, tw, 46, 7, stroke=0, fill=1)
        c.setFillColor(HexColor(s["text"])); c.setFont("Helvetica", 9); c.drawString(x0 + 10, y - 15, when)
        c.setFont("Helvetica-Bold", 15); c.drawString(x0 + 10, y - 34, band or "n/a")
        c.setFillColor(muted); c.setFont("Helvetica", 9); c.drawString(x0 + 2, y - 60, sub)
    y -= 84

    # trend chart
    y = heading("Last 26 weeks and the 2-week forecast", y)
    h = b["hist"]
    ch_h, ch_w = 130, W - 2 * M
    if h is not None and not h.empty and h["high_thr"].notna().any():
        h = h.reset_index(drop=True)
        gx, gy, top, n = trend_geometry(h, ch_w, ch_h, pad=2)
        X = lambda i: M + gx(i)               # noqa: E731
        Y = lambda v: y - gy(v)               # noqa: E731 (PDF: y grows upwards, so flip)
        for i, r in h.iterrows():
            for lo, hi, band in ((0, r["epi_thr"], "Low"), (r["epi_thr"], r["high_thr"], "Medium"), (r["high_thr"], top, "High")):
                c.setFillColor(HexColor(tint(UI.BAND[band]["fill"], 0.25))); c.rect(X(i), Y(lo), X(i + 1) - X(i) + 0.3, Y(hi) - Y(lo), stroke=0, fill=1)
        last = h.iloc[-1]
        for k, band in ((0, b["b1"]), (1, b["b2"])):
            if band is None:
                continue
            lo, hi = {"Low": (0, last["epi_thr"]), "Medium": (last["epi_thr"], last["high_thr"]),
                      "High": (last["high_thr"], top)}[band]
            col = HexColor(UI.BAND[band]["fill"]); col.alpha = 0.8
            c.setFillColor(col); c.setStrokeColor(text); c.setDash(2, 2); c.setLineWidth(0.6)
            x0 = X(len(h) - 0.5 + k)
            c.rect(x0, Y(lo), X(1) - X(0), Y(hi) - Y(lo), stroke=1, fill=1)
        for col_name, colour in (("epi_thr", UI.EPI_LINE), ("high_thr", UI.HIGH_LINE)):
            c.setStrokeColor(HexColor(colour)); c.setDash(4, 3); c.setLineWidth(1)
            for i, v in h[col_name].items():
                c.line(X(i), Y(v), X(i + 1), Y(v))
        c.setDash(); c.setStrokeColor(HexColor(UI.ILI_LINE)); c.setLineWidth(1.8)
        p = c.beginPath(); p.moveTo(X(0), Y(h["ili"].iloc[0]))
        for i, v in h["ili"].items():
            p.lineTo(X(i), Y(v))
        c.drawPath(p, stroke=1, fill=0)
    else:
        c.setFillColor(muted); c.setFont("Helvetica", 9.5); c.drawString(M, y - 12, "No trend data available.")
    y -= ch_h + 12
    c.setFillColor(muted); c.setFont("Helvetica", 8.5)
    c.drawString(M, y, "Navy: weekly %ILI. Dashed: epidemic line (amber) and High line (orange). "
                       "Boxes on the right: forecast band, not a %ILI value.")
    y -= 24

    # actions
    y = heading(f"Recommended actions: {b['tier']}", y)
    c.setFont("Helvetica", 10); c.setFillColor(text)
    for a in b["actions"]:
        for j, line in enumerate(simpleSplit(a, "Helvetica", 10, W - 2 * M - 14)):
            c.drawString(M + 4, y, "•" if j == 0 else ""); c.drawString(M + 14, y, line); y -= 14
    y -= 8

    # states to watch
    y = heading("States to watch", y)
    for s, band, p in b["watch"]:
        st_ = UI.band_style(band)
        c.setFillColor(text); c.setFont("Helvetica", 10); c.drawString(M, y, s)
        c.setFillColor(HexColor(st_["fill"])); c.roundRect(M + 170, y - 3, 56, 13, 6, stroke=0, fill=1)
        c.setFillColor(HexColor(st_["text"])); c.setFont("Helvetica-Bold", 8.5); c.drawCentredString(M + 198, y, band or "n/a")
        c.setFillColor(text); c.setFont("Helvetica", 10); c.drawRightString(W - M, y, f"{p} chance of High in 2 weeks")
        y -= 17
    y -= 8

    # reliability + footer
    y = heading("How reliable is this?", y)
    c.setFont("Helvetica", 10); c.setFillColor(text)
    for line in simpleSplit(b["reliability"], "Helvetica", 10, W - 2 * M):
        c.drawString(M, y, line); y -= 14
    c.setStrokeColor(HexColor(UI.BORDER)); c.line(M, 58, W - M, 58)
    c.setFillColor(HexColor("#7A8594")); c.setFont("Helvetica", 8)
    for k, line in enumerate(simpleSplit(FOOTER, "Helvetica", 8, W - 2 * M)):
        c.drawString(M, 46 - 11 * k, line)
    c.showPage(); c.save()
    return buf.getvalue()


def recent_history(state_hist, weeks=26):
    if state_hist is None or state_hist.empty:
        return None
    return state_hist.dropna(subset=["ili", "epi_thr", "high_thr"]).sort_values("date").tail(weeks)

