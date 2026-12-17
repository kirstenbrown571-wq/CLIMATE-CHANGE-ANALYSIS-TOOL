"""Plotly figure builders in the Highland atlas style."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go

from acsis.analysis import climate_diagram as cd
from acsis.ui import theme as T

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def climate_diagram(n: pd.DataFrame) -> go.Figure:
    xs, P, Tm = cd.smooth_curves(n)
    t2 = 2.0 * Tm
    ymax = float(max(n["rain_mm"].max(), 2 * n["temp_c"].max()) * 1.18)
    f = go.Figure()
    f.add_bar(x=list(range(1, 13)), y=n["rain_mm"], width=0.72, marker_color=T.RAIN_LT, name="Monthly rainfall",
              customdata=n["temp_c"], hovertemplate="%{y:.0f} mm rain<br>%{customdata:.1f} °C<extra></extra>")
    f.add_scatter(x=xs, y=t2, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
    f.add_scatter(x=xs, y=np.maximum(P, t2), mode="lines", line=dict(width=0), fill="tonexty", fillcolor="rgba(42,111,160,0.38)",
                  name="Humid: rain above twice the temperature", hoverinfo="skip")
    f.add_scatter(x=xs, y=P, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
    f.add_scatter(x=xs, y=np.maximum(t2, P), mode="lines", line=dict(width=0), fill="tonexty", name="Dry: rain below twice the temperature",
                  fillpattern=dict(shape="/", fgcolor=T.HEAT, bgcolor="rgba(0,0,0,0)", size=7, solidity=0.3), hoverinfo="skip")
    f.add_scatter(x=xs, y=P, mode="lines", line=dict(color=T.RAIN, width=3), name="Rainfall curve", hoverinfo="skip")
    f.add_scatter(x=xs, y=t2, mode="lines", line=dict(color=T.HEAT_DK, width=3), name="Temperature, °C (right axis)", hoverinfo="skip")
    f.add_scatter(x=[1], y=[0], yaxis="y2", opacity=0, showlegend=False, hoverinfo="skip")
    f.update_layout(
        xaxis=dict(tickvals=list(range(1, 13)), ticktext=MONTHS, range=[0.5, 12.5], showgrid=False),
        yaxis=dict(title=dict(text="Rainfall, mm per month", standoff=8), range=[0, ymax], automargin=True),
        yaxis2=dict(title=dict(text="Temperature, °C", standoff=8), overlaying="y", side="right", range=[0, ymax / 2], showgrid=False, automargin=True),
        bargap=0.2, legend=dict(orientation="h", y=-0.14))
    return T.titled(f, "Humid and dry months", 440)


def anomaly_bars(s: pd.Series, title: str, unit: str, up: str, down: str, trend=None, roll: int = 5) -> go.Figure:
    a = s - s.mean()
    f = go.Figure(go.Bar(x=a.index, y=a.values, marker_color=[up if v >= 0 else down for v in a.values], name="Departure from mean",
                         hovertemplate="%{x}: %{y:+.1f} " + unit + "<extra></extra>"))
    if len(a) >= roll:
        f.add_scatter(x=a.index, y=a.rolling(roll, center=True).mean(), mode="lines", line=dict(color=T.INK, width=2), name=f"{roll}-year mean",
                      hoverinfo="skip")
    if trend:
        sl, ic = trend
        x = np.array([a.index.min(), a.index.max()], float)
        f.add_scatter(x=x, y=sl * x + ic - s.mean(), mode="lines", line=dict(color=T.INK2, width=1.5, dash="dash"), name="Sen trend", hoverinfo="skip")
    f.update_layout(yaxis_title=f"Departure from mean, {unit}", xaxis=dict(showgrid=False))
    return T.titled(f, title, 330)


def drought_chart(w: pd.DataFrame) -> go.Figure:
    f = go.Figure()
    for lo, hi, c, nm in ((-1.5, -1.0, T.LEVEL_COLOUR[1], "Watch"), (-2.0, -1.5, T.LEVEL_COLOUR[2], "Warning"), (-3.5, -2.0, T.LEVEL_COLOUR[3], "Emergency")):
        f.add_hrect(y0=lo, y1=hi, fillcolor=c, opacity=0.14, line_width=0)
        f.add_annotation(xref="paper", x=1.01, xanchor="left", yref="y", y=(max(lo, -3.0) + hi) / 2, text=nm, showarrow=False, font=dict(size=12, color=c))
    f.add_scatter(x=w.index, y=w["SPI-3"], name="SPI-3 (sets the level)", line=dict(color=T.RAIN, width=2.5))
    f.add_scatter(x=w.index, y=w["SPEI-3"], name="SPEI-3 (adds evaporative demand)", line=dict(color=T.LEAF, width=2, dash="dash"))
    f.update_layout(yaxis=dict(title=dict(text="Standardised index", standoff=8), range=[-3.5, 3], automargin=True), xaxis=dict(showgrid=False), margin=dict(r=92))
    return T.titled(f, "Drought indices, last 48 months", 340)


def texture_chart(df: pd.DataFrame) -> go.Figure:
    d = df[df.property.isin(["clay", "silt", "sand"])]
    depths = list(dict.fromkeys(d["depth"]))
    f = go.Figure()
    for p in ("clay", "silt", "sand"):
        s = d[d.property == p].set_index("depth").reindex(depths)
        f.add_bar(y=depths, x=s["mean"], orientation="h", name=p.capitalize(), marker_color=T.SOIL[p],
                  hovertemplate="%{y}: %{x:.0f}%<extra>" + p.capitalize() + "</extra>")
    f.update_layout(barmode="stack", yaxis=dict(autorange="reversed", title="Depth"), xaxis=dict(title=dict(text="Share of fine earth, %", standoff=6), range=[0, 100]), legend=dict(orientation="h", y=-0.3, yanchor="top"))
    return T.titled(f, "Soil texture by depth", 340)


def profile_chart(df: pd.DataFrame, prop: str, title: str, unit: str, colour: str) -> go.Figure:
    s = df[df.property == prop].reset_index(drop=True)
    f = go.Figure(go.Scatter(x=s["mean"], y=s["depth"], mode="markers+lines", line=dict(color=colour, width=2), marker=dict(size=8, color=colour),
                             error_x=dict(type="data", symmetric=False, array=(s["q95"] - s["mean"]).values, arrayminus=(s["mean"] - s["q05"]).values,
                                          color=colour, thickness=1.5),
                             hovertemplate="%{y}: %{x:.2f} " + unit + "<extra></extra>"))
    f.update_layout(yaxis=dict(autorange="reversed"), xaxis=dict(title=unit), showlegend=False)
    return T.titled(f, title, 300)


ARID_COLOURS = {"Hyper-arid": "#8A5E14", "Arid": "#B9822C", "Semi-arid": "#D9B76A", "Dry sub-humid": "#8FB0C8", "Humid": "#2A6FA0"}


def national_rain_rank(ok: pd.DataFrame) -> go.Figure:
    d = ok.sort_values("rain_mm")
    f = go.Figure()
    for cls, colr in ARID_COLOURS.items():
        s = d[d["aridity_class"] == cls]
        if len(s):
            f.add_bar(y=s["county"], x=s["rain_mm"], orientation="h", name=cls, marker_color=colr, customdata=s["aridity"],
                      hovertemplate="%{y}: %{x:,.0f} mm a year<br>aridity index %{customdata:.2f}<extra>" + cls + "</extra>")
    f.update_layout(yaxis=dict(categoryorder="array", categoryarray=list(d["county"]), tickfont=dict(size=11)), xaxis=dict(title="Mean annual rainfall, mm"),
                    barmode="overlay", legend=dict(orientation="h", y=-0.06, yanchor="top"))
    return T.titled(f, "Annual rainfall by county", 60 + 19 * len(d))


def national_drought(ok: pd.DataFrame) -> go.Figure:
    d = ok.sort_values("spi3", ascending=False)
    f = go.Figure(go.Bar(y=d["county"], x=d["spi3"], orientation="h", marker_color=[T.LEVEL_COLOUR[int(max(v, 0))] for v in d["drought_lvl"]],
                         customdata=[T.LEVEL_NAME[int(v)] for v in d["drought_lvl"]], hovertemplate="%{y}: SPI-3 %{x:.2f}<extra>%{customdata}</extra>"))
    for x, nm in ((-1.0, "Watch"), (-1.5, "Warning"), (-2.0, "Emergency")):
        f.add_vline(x=x, line_dash="dot", line_color=T.INK2, line_width=1)
    f.update_layout(yaxis=dict(categoryorder="array", categoryarray=list(d["county"]), tickfont=dict(size=11)), xaxis=dict(title="SPI-3 (dotted: −1.0, −1.5, −2.0)"), showlegend=False)
    return T.titled(f, "Drought status (SPI-3)", 60 + 19 * len(d))


def national_scatter(ok: pd.DataFrame) -> go.Figure:
    f = go.Figure()
    for cls, colr in ARID_COLOURS.items():
        s = ok[ok["aridity_class"] == cls]
        if len(s):
            f.add_scatter(x=s["temp_c"], y=s["rain_mm"], mode="markers", name=cls, text=s["county"], marker=dict(size=11, color=colr, line=dict(width=1, color=T.PANEL)),
                          hovertemplate="%{text}<br>%{x:.1f} °C, %{y:,.0f} mm<extra>" + cls + "</extra>")
    f.update_layout(xaxis=dict(title="Mean temperature, °C"), yaxis=dict(title="Mean annual rainfall, mm"))
    return T.titled(f, "Rainfall against temperature", 400)


def national_trends(ok: pd.DataFrame) -> go.Figure:
    d = ok.dropna(subset=["trend_mm_yr"]).copy()
    d["dec"] = d["trend_mm_yr"] * 10
    d = d.sort_values("dec")
    cat = np.where(d["trend_fdr"], "Significant after correction", np.where(d["trend_p"] < 0.05, "Significant before correction only", "Not significant"))
    cols = {"Significant after correction": T.RAIN, "Significant before correction only": T.RAIN_LT, "Not significant": "#B7C2BB"}
    f = go.Figure()
    for k, colr in cols.items():
        s = d[cat == k]
        if len(s):
            f.add_bar(y=s["county"], x=s["dec"], orientation="h", name=k, marker_color=colr, customdata=s["trend_p"],
                      hovertemplate="%{y}: %{x:+.0f} mm per decade<br>p = %{customdata:.3f}<extra></extra>")
    f.update_layout(yaxis=dict(categoryorder="array", categoryarray=list(d["county"]), tickfont=dict(size=11)), xaxis=dict(title="Rainfall trend, mm per decade"), barmode="overlay",
                    legend=dict(orientation="h", y=-0.06, yanchor="top"))
    return T.titled(f, "Rainfall trend by county (Sen's slope)", 60 + 19 * len(d))
