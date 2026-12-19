"""Plotly figures used by the pages. Every figure goes through style.style_fig (one look everywhere)."""
import pandas as pd
import plotly.graph_objects as go

import data as D
import style as UI

WEEK = pd.Timedelta(days=7)


# ---------------------------------------------------------------------------
# Trend chart: last 52 weeks + 2 forecast weeks on ONE plot
# ---------------------------------------------------------------------------
def reporting_flags(state_hist, h):
    """Note for weeks whose reporting looks off, compared with the state's median patients that season:
    < 50% of the median = incomplete reporting; > 2x the median = unusual reporting (a jump in the
    patient count pulls %ILI down, e.g. West Virginia on 17 Sep 2026). Empty string = normal week."""
    if "patients" not in h or h["patients"].isna().all():
        return pd.Series("", index=h.index)
    ratio = h["patients"] / h["season"].map(state_hist.groupby("season")["patients"].median())
    note = pd.Series("", index=h.index)
    note[ratio < 0.5] = "Incomplete reporting: " + (100 * ratio).round().astype("Int64").astype(str) + "% of the usual patient count"
    note[ratio > 2.0] = "Unusual reporting: " + ratio.round(1).astype(str) + "x the usual patient count"
    return note


def with_gaps(h, cols, max_gap_days=21):
    """Insert an empty row where weeks are missing, so plotly breaks the line instead of joining
    two points a year apart with a straight line."""
    h = h.sort_values("date").reset_index(drop=True)
    gap = h["date"].diff() > pd.Timedelta(days=max_gap_days)
    if not gap.any():
        return h
    blanks = h.loc[gap, ["date"]].copy()
    blanks["date"] = blanks["date"] - pd.Timedelta(days=1)
    for c in cols:
        blanks[c] = None
    return pd.concat([h, blanks]).sort_values("date").reset_index(drop=True)


def trend_figure(state_hist, row, weeks=52, height=420):
    # End the history at the week the forecast was made from. For a stale state that is older
    # than other states' data, so "Today" and the forecast boxes stay next to the data they used.
    hist_upto = state_hist[state_hist["date"] <= row["date"]] if not D.is_missing(row["date"]) else state_hist
    h = hist_upto.dropna(subset=["ili"]).sort_values("date").tail(weeks)
    if h.empty:
        return None
    last = h["date"].max()
    epi = row["epi_thr"] if not D.is_missing(row["epi_thr"]) else h["epi_thr"].dropna().iloc[-1] if h["epi_thr"].notna().any() else None
    high = row["high_thr"] if not D.is_missing(row["high_thr"]) else h["high_thr"].dropna().iloc[-1] if h["high_thr"].notna().any() else None
    top = max([h["ili"].max()] + [v for v in (high, h["high_thr"].max()) if not D.is_missing(v)]) * 1.2
    end = last + 2.5 * WEEK
    fig = go.Figure()

    # light band zones (stepped: the lines change each season), carried into the 2 forecast weeks
    has_lines = epi is not None and high is not None
    if has_lines:
        xz = list(h["date"]) + [end]
        epi_z = list(h["epi_thr"]) + [epi]
        high_z = list(h["high_thr"]) + [high]
        for y, fill, band in ((epi_z, "tozeroy", "Low"), (high_z, "tonexty", "Medium"), ([top] * len(xz), "tonexty", "High")):
            fig.add_trace(go.Scatter(x=xz, y=y, mode="lines", line=dict(width=0, shape="hv"), fill=fill,
                                     fillcolor=UI.rgba(UI.BAND[band]["fill"], 0.18), hoverinfo="skip"))
        for y, colour in ((epi_z, UI.EPI_LINE), (high_z, UI.HIGH_LINE)):
            fig.add_trace(go.Scatter(x=xz, y=y, mode="lines", hoverinfo="skip",
                                     line=dict(color=colour, dash="dash", width=1.5, shape="hv")))
        # label the lines at the right edge instead of a legend
        for y, text, colour in ((high, f"High line {high:.2f}", UI.HIGH_LINE), (epi, f"Epidemic line {epi:.2f}", UI.EPI_LINE)):
            fig.add_annotation(x=1.0, xref="paper", xanchor="left", y=y, yanchor="middle", text=text,
                               showarrow=False, font=dict(size=13, color=colour), xshift=6)

    # the real weekly %ILI (line broken where weeks are missing)
    hg = with_gaps(h, ["ili", "label"])
    fig.add_trace(go.Scatter(x=hg["date"], y=hg["ili"], mode="lines", line=dict(color=UI.ILI_LINE, width=2.5),
                             customdata=hg["label"].fillna("n/a"), connectgaps=False,
                             hovertemplate="%{x|%d %b %Y}<br>%ILI %{y:.2f}% (%{customdata})<extra></extra>"))
    # weeks where reporting looks incomplete or unusual: hollow markers with a hover note
    notes = reporting_flags(state_hist, h)
    bad = h[notes != ""]
    if not bad.empty:
        fig.add_trace(go.Scatter(x=bad["date"], y=bad["ili"], mode="markers", customdata=notes[notes != ""],
                                 marker=dict(symbol="circle-open", size=11, color=UI.ILI_LINE, line=dict(width=2)),
                                 hovertemplate="%{x|%d %b %Y}: %{y:.2f}%<br>%{customdata}<extra></extra>"))

    # forecast: shade the PREDICTED BAND'S ZONE for +1 and +2 weeks (a band, not a %ILI value)
    if has_lines:
        h1, h2 = D.band_or_none(row["pred_h1"]), D.band_or_none(row["pred_h2"])
        cols = [(last + 0.5 * WEEK, last + 1.5 * WEEK, h1, f"Next week: {h1} ({D.pct(D.band_prob_h1(row, h1))} likely)"),
                (last + 1.5 * WEEK, end, h2, f"In 2 weeks: {h2} ({D.pct(row['p_high_h2'])} chance of High)")]
        for x0, x1, band, text in cols:
            if band is None:
                continue
            y0, y1 = {"Low": (0, epi), "Medium": (epi, high), "High": (high, top)}[band]
            fill = UI.BAND[band]["fill"]
            fig.add_trace(go.Scatter(
                x=[x0, x1, x1, x0, x0], y=[y0, y0, y1, y1, y0], mode="lines", fill="toself",
                fillcolor=UI.rgba(fill, 0.45),
                fillpattern=dict(shape="/", fgcolor=fill, bgcolor=UI.rgba(fill, 0.35), size=7, solidity=0.45),
                line=dict(color=UI.rgba(UI.TEXT, 0.45), width=1, dash="dot"),
                hoveron="fills", hoverinfo="text", text=text))
        fig.add_vline(x=last + 0.5 * WEEK, line=dict(color="#7A8594", width=1, dash="dot"))
        fig.add_annotation(x=last + 0.5 * WEEK, y=top * 1.02, text="Today", showarrow=False, yanchor="bottom",
                           xanchor="right", font=dict(size=13, color=UI.MUTED), xshift=-4)
        fig.add_annotation(x=end, y=top * 1.02, text="Forecast: band, not a %ILI value", showarrow=False,
                           yanchor="bottom", xanchor="right", font=dict(size=13, color=UI.MUTED), xshift=60,
                           yshift=20)   # one line above "Today" so the two labels never overlap

    fig.update_xaxes(range=[h["date"].min() - 3 * pd.Timedelta(days=1), end + pd.Timedelta(days=1)],
                     tickformat="%b %Y", showgrid=False)
    fig.update_yaxes(range=[0, top * 1.1], title_text="%ILI (% of doctor visits)", ticksuffix="%", showgrid=False)
    return UI.style_fig(fig, height=height, margin=dict(l=8, r=128, t=48, b=8))


# ---------------------------------------------------------------------------
# US maps
# ---------------------------------------------------------------------------
def _geo(fig, height=420):
    fig.update_geos(scope="usa", bgcolor="rgba(0,0,0,0)", showlakes=False, landcolor="#FFFFFF",
                    subunitcolor="#FFFFFF")
    return UI.style_fig(fig, height=height, legend=True)


def us_map_figure(df, band_col, height=420):
    """One trace per band (+ stale) so the colours and legend are exact.
    df needs: state, code, date, stale, p_high_h1 and the band column."""
    fig = go.Figure()
    d = df.dropna(subset=["code"]).copy()
    d["band"] = d[band_col].where(d[band_col].isin(D.BANDS), None)
    d["date_txt"] = d["date"].apply(D.fdate)
    d["p_txt"] = d["p_high_h1"].apply(D.pct)
    groups = [(b, d[(d["band"] == b) & ~d["stale"]], UI.BAND[b]["fill"], "#FFFFFF", 1) for b in D.BANDS]
    groups.append(("Stale / no data", d[d["stale"] | d["band"].isna()], UI.STALE["fill"], "#9CA3AF", 2))
    for name, g, fill, edge, width in groups:
        if g.empty:
            continue
        fig.add_trace(go.Choropleth(
            locations=g["code"], locationmode="USA-states", z=[1] * len(g),
            colorscale=[[0, fill], [1, fill]], showscale=False, name=name, showlegend=True,
            marker_line_color=edge, marker_line_width=width,
            customdata=g[["state", "band", "p_txt", "date_txt"]].fillna("n/a").values,
            hovertemplate="<b>%{customdata[0]}</b><br>Band: %{customdata[1]}<br>Chance of High next week: "
                          "%{customdata[2]}<br>Data through %{customdata[3]}<extra></extra>"))
    fig.update_layout(legend=dict(orientation="h", x=0.0, y=1.02, yanchor="bottom"), clickmode="event+select")
    return _geo(fig, height)


def replay_map_figure(week_df, height=420):
    """Normal (non-animated) choropleth of PREDICTED bands for one week of the replay."""
    fig = go.Figure()
    d = week_df.copy()
    d["code"] = d["state"].map(D.STATE_CODES)
    d = d.dropna(subset=["code"])
    for b in D.BANDS:
        g = d[d["predicted"] == b]
        if g.empty:
            continue
        fill = UI.BAND[b]["fill"]
        fig.add_trace(go.Choropleth(
            locations=g["code"], locationmode="USA-states", z=[1] * len(g), colorscale=[[0, fill], [1, fill]],
            showscale=False, name=f"Predicted {b}", marker_line_color="#FFFFFF", marker_line_width=1,
            customdata=g[["state", "predicted", "actual"]].values,
            hovertemplate="<b>%{customdata[0]}</b><br>Predicted %{customdata[1]} · actual %{customdata[2]}<extra></extra>"))
    fig.update_layout(legend=dict(orientation="h", x=0.0, y=1.02, yanchor="bottom"))
    return _geo(fig, height)


# ---------------------------------------------------------------------------
# Replay strips: Actual / Predicted, with a dot between them for each miss
# ---------------------------------------------------------------------------
def record_strips(s):
    num = {b: i for i, b in enumerate(D.BANDS)}
    scale = [[0, UI.BAND["Low"]["fill"]], [1 / 3, UI.BAND["Low"]["fill"]],
             [1 / 3, UI.BAND["Medium"]["fill"]], [2 / 3, UI.BAND["Medium"]["fill"]],
             [2 / 3, UI.BAND["High"]["fill"]], [1, UI.BAND["High"]["fill"]]]
    nan_row = [None] * len(s)
    fig = go.Figure(go.Heatmap(
        x=s["target_week"], y=[0, 1, 2],
        z=[s["predicted"].map(num).tolist(), nan_row, s["actual"].map(num).tolist()],
        customdata=[s["predicted"].tolist(), nan_row, s["actual"].tolist()],
        colorscale=scale, zmin=-0.5, zmax=2.5, showscale=False, xgap=1, ygap=0,
        hovertemplate="Week of %{x|%d %b %Y}: %{customdata}<extra></extra>"))
    miss = s[s["actual"] != s["predicted"]]
    fig.add_trace(go.Scatter(x=miss["target_week"], y=[1] * len(miss), mode="markers",
                             marker=dict(size=6, color=UI.TEXT),
                             customdata=miss[["actual", "predicted"]].values,
                             hovertemplate="Missed: actual %{customdata[0]}, predicted %{customdata[1]}<extra></extra>"))
    fig.update_yaxes(tickvals=[0, 2], ticktext=["Predicted", "Actual"], range=[-0.5, 2.5], showline=False,
                     ticks="", fixedrange=True)
    fig.update_xaxes(tickformat="%b", dtick="M2", tickangle=0, showline=False, ticks="outside", fixedrange=True)
    return UI.style_fig(fig, height=118, margin=dict(l=8, r=8, t=4, b=8))


# ---------------------------------------------------------------------------
# Model performance
# ---------------------------------------------------------------------------
def f1_bars(df):
    """Horizontal bars of macro-F1; the deployed model in navy, baselines in grey."""
    colours = [UI.NAVY if m == "Gradient boosting" else "#C3CAD4" for m in df["model"]]
    fig = go.Figure(go.Bar(x=df["macro_F1"], y=df["label"], orientation="h", marker_color=colours,
                           text=[f"{v:.3f}" for v in df["macro_F1"]], textposition="outside",
                           hovertemplate="%{y}: %{x:.3f}<extra></extra>"))
    fig.update_xaxes(range=[0, 1.08], title_text="Macro-F1 (1.0 = perfect)", showgrid=False)
    fig.update_yaxes(autorange="reversed", showline=False, ticks="")
    return UI.style_fig(fig, height=230, margin=dict(l=8, r=8, t=8, b=8))


def horizon_line(f1_h1, f1_h2):
    fig = go.Figure(go.Scatter(x=["1 week", "2 weeks"], y=[f1_h1, f1_h2], mode="lines+markers+text",
                               line=dict(color=UI.NAVY, width=2.5), marker=dict(size=9, color=UI.NAVY),
                               text=[f"{f1_h1:.3f}", f"{f1_h2:.3f}"], textposition="top center",
                               hovertemplate="%{x} ahead: %{y:.3f}<extra></extra>"))
    lo = min(f1_h1, f1_h2)
    fig.update_yaxes(range=[lo - 0.12, 1.0], title_text="Macro-F1", showgrid=False)
    fig.update_xaxes(title_text="Warning time")
    return UI.style_fig(fig, height=230, margin=dict(l=8, r=8, t=8, b=8))


# ---------------------------------------------------------------------------
# About: one season with its two lines (how the bands work)
# ---------------------------------------------------------------------------
def bands_diagram(season_hist):
    h = season_hist.dropna(subset=["ili"]).sort_values("date")
    epi, high = h["epi_thr"].iloc[-1], h["high_thr"].iloc[-1]
    top = max(h["ili"].max(), high) * 1.2
    fig = go.Figure()
    for y0, y1, band in ((0, epi, "Low"), (epi, high, "Medium"), (high, top, "High")):
        fig.add_hrect(y0=y0, y1=y1, fillcolor=UI.rgba(UI.BAND[band]["fill"], 0.2), line_width=0)
        fig.add_annotation(x=1.0, xref="paper", xanchor="left", y=(y0 + y1) / 2, text=band, showarrow=False,
                           font=dict(size=13, color=UI.BAND[band]["text"] if band != "High" else UI.HIGH_LINE), xshift=6)
    fig.add_hline(y=epi, line=dict(color=UI.EPI_LINE, dash="dash", width=1.5))
    fig.add_hline(y=high, line=dict(color=UI.HIGH_LINE, dash="dash", width=1.5))
    fig.add_trace(go.Scatter(x=h["date"], y=h["ili"], mode="lines", line=dict(color=UI.ILI_LINE, width=2.5),
                             hovertemplate="%{x|%d %b %Y}: %{y:.2f}%<extra></extra>"))
    fig.update_yaxes(range=[0, top], ticksuffix="%", showgrid=False)
    fig.update_xaxes(tickformat="%b", showgrid=False)
    return UI.style_fig(fig, height=240, margin=dict(l=8, r=70, t=8, b=8))
