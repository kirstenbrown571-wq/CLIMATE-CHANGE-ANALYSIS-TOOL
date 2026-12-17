"""Interactive map builders (Plotly MapLibre traces; basemap tiles load in the browser, no API token)."""
import json

import numpy as np
import plotly.graph_objects as go

from acsis.data import geo

NAVY = "#CBE0F0"
PLAIN_STYLE = {"version": 8, "sources": {}, "layers": []}      # no basemap layers: the glass panel behind the map shows through
LAYERS = {   # key: (column, label, units, colourscale, symmetric)
    "Mean annual rainfall": ("rain_mm", "Mean annual rainfall", "mm", "Blues", False),
    "Mean temperature": ("temp_c", "Mean temperature", "°C", "YlOrRd", False),
    "Aridity index (P/ET0)": ("aridity", "Aridity index P/ET0", "", "BrBG", False),
    "Climatic water balance (P − ET0)": ("wb_mm", "Water balance P − ET0", "mm/yr", "RdBu", True),
    "Rainfall trend": ("trend_mm_yr", "Rainfall trend (Sen slope)", "mm/yr", "RdBu", True),
    "Latest SPI-3": ("spi3", "SPI-3", "", "RdBu", True),
    "Latest SPEI-3": ("spei3", "SPEI-3", "", "RdBu", True),
    "ERA5 − POWER rainfall": ("rain_diff_mm", "ERA5 minus POWER mean annual rainfall", "mm", "RdBu", True),
    "ERA5 − POWER temperature": ("temp_diff_c", "ERA5 minus POWER mean temperature", "°C", "RdBu", True),
}


def _geojson():
    g = geo.counties()[["county", "geometry"]]
    return json.loads(g.to_json())


def county_choropleth(table, layer: str, selected: str | None = None, mask_trend: bool = False, basemap: str = "plain") -> go.Figure:
    col, label, unit, scale, sym = LAYERS[layer]
    t = table.copy()
    if mask_trend and layer == "Rainfall trend":
        t.loc[t["trend_p"] >= 0.05, col] = np.nan
    z = t[col].astype(float)
    kw = {}
    if sym and z.notna().any():
        m = float(np.nanmax(np.abs(z))) or 1.0
        kw = dict(zmin=-m, zmax=m, zmid=0)
    if layer in ("Latest SPI-3", "Latest SPEI-3"):
        kw = dict(zmin=-2.5, zmax=2.5, zmid=0)
    hover = t["county"] + f"<br>{label}: " + z.map(lambda v: "n/a" if not np.isfinite(v) else f"{v:.2f}") + f" {unit}"
    if "asof" in t and layer.startswith("Latest"):
        hover = hover + "<br>as of " + t["asof"].astype(str)
    tiles = basemap == "tiles"
    Ch = go.Choroplethmap
    fig = go.Figure(Ch(
        geojson=_geojson(), locations=t["county"], z=z, featureidkey="properties.county", colorscale=scale,
        marker=dict(line=dict(width=0.8, color="#FFFFFF"), opacity=0.92),
        hovertext=hover, hoverinfo="text",
        colorbar=dict(title=dict(text=f"{unit}" if unit else label), thickness=12, len=0.7), **kw))
    if selected:
        fig.add_trace(Ch(
            geojson=_geojson(), locations=[selected], z=[1], featureidkey="properties.county", showscale=False,
            colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]], marker=dict(line=dict(width=3, color="#0B2540")),
            hoverinfo="skip"))
    g = geo.counties().set_index("county").loc[t["county"]]
    fig.add_trace(go.Scattermap(lon=g["lon"], lat=g["lat"], mode="markers", hoverinfo="skip", showlegend=False, name="Query points",
                                marker=dict(size=4, color="#0B2540", opacity=0.55)))
    _layout(fig, tiles, 620, dict(lat=0.2, lon=37.9), 5.3)
    return fig


def _layout(fig, tiles: bool, height: int, center=None, zoom=None):
    base = dict(margin=dict(l=0, r=0, t=0, b=0), height=height, paper_bgcolor="rgba(0,0,0,0)", font_color="#0B2540")
    style = "carto-darkmatter" if tiles else PLAIN_STYLE      # inline style: no network requests at all
    fig.update_layout(map=dict(style=style, center=center, zoom=zoom), **base)


def _box(lat, lon, dlat, dlon):
    return ([lon - dlon / 2, lon + dlon / 2, lon + dlon / 2, lon - dlon / 2, lon - dlon / 2],
            [lat - dlat / 2, lat - dlat / 2, lat + dlat / 2, lat + dlat / 2, lat - dlat / 2])


def detail_map(county: str, lat: float, lon: float, stations: list, footprints: dict, basemap: str = "plain") -> go.Figure:
    """County outline, query point, user stations, and nominal-resolution boxes centred on the query point
    (indicative scale of each product, not the exact cell)."""
    tiles = basemap == "tiles"
    Ch, Sc = go.Choroplethmap, go.Scattermap
    g = geo.counties()
    row = g[g["county"] == county].iloc[0]
    fig = go.Figure(Ch(
        geojson=_geojson(), locations=[county], z=[1], featureidkey="properties.county", showscale=False,
        colorscale=[[0, "rgba(11,90,143,0.16)"], [1, "rgba(11,90,143,0.16)"]],
        marker=dict(line=dict(width=2.5, color="#0B5A8F")), hoverinfo="skip"))
    palette = ["#B9822C", "#1F78C1", "#A2452B"]
    for i, (name, (dlat, dlon)) in enumerate(footprints.items()):
        xs, ys = _box(lat, lon, dlat, dlon)
        fig.add_trace(Sc(lon=xs, lat=ys, mode="lines", name=f"{name} (nominal scale)", line=dict(width=2, color=palette[i % 3])))
    fig.add_trace(Sc(lon=[lon], lat=[lat], mode="markers", name="Query point", marker=dict(size=11, color="#0B2540"),
                     hovertext=[f"Query point ({lat:.2f}, {lon:.2f})"], hoverinfo="text"))
    if stations:
        fig.add_trace(Sc(lon=[s["lon"] for s in stations], lat=[s["lat"] for s in stations], mode="markers+text",
                         name="User station", text=[s["name"] for s in stations], textposition="top right",
                         marker=dict(size=12, color="#A8322B"), hoverinfo="text",
                         hovertext=[f"{s['name']} ({s['dist']:.0f} km from query point)" for s in stations]))
    minx, miny, maxx, maxy = row.geometry.bounds
    span = max(maxx - minx, maxy - miny)
    _layout(fig, tiles, 420, dict(lat=(miny + maxy) / 2, lon=(minx + maxx) / 2), float(np.clip(np.log2(360 / max(span, 0.2)) - 0.6, 4, 11)))
    fig.update_layout(legend=dict(orientation="h", y=0.02, bgcolor="rgba(255,255,255,0.85)"))
    return fig


def stations_map(stations: list) -> go.Figure:
    """County outlines with station markers (stations: dicts with name, lat, lon, status)."""
    fig = go.Figure(go.Choroplethmap(geojson=_geojson(), locations=list(geo.counties()["county"]), z=[1] * 47, featureidkey="properties.county", showscale=False,
                                     colorscale=[[0, "rgba(11,90,143,0.08)"], [1, "rgba(11,90,143,0.08)"]], marker=dict(line=dict(width=0.8, color="#FFFFFF")),
                                     hovertext=list(geo.counties()["county"]), hoverinfo="text"))
    for status, colour in (("active", "#1F78C1"), ("hidden", "#8A98A8")):
        sel = [s for s in stations if s["status"] == status]
        if sel:
            fig.add_trace(go.Scattermap(lon=[s["lon"] for s in sel], lat=[s["lat"] for s in sel], mode="markers+text", name=status.capitalize(), text=[s["name"] for s in sel],
                                        textposition="top right", marker=dict(size=13, color=colour), hoverinfo="text",
                                        hovertext=[f"{s['name']}: {s['first']} to {s['last']}" for s in sel]))
    _layout(fig, False, 420, dict(lat=0.2, lon=37.9), 5.2)
    fig.update_layout(legend=dict(orientation="h", y=0.02, bgcolor="rgba(255,255,255,0.85)"))
    return fig


def sites_map(df) -> go.Figure:
    """Screened sites anywhere in the world, coloured by current drought level (word in the hover as well as colour)."""
    from acsis.ui import theme as T
    ok = df[df["error"] == ""] if "error" in df else df
    fig = go.Figure(go.Scattermap(lon=ok["lon"], lat=ok["lat"], mode="markers+text", text=ok["county"], textposition="top right",
                                  marker=dict(size=14, color=[T.LEVEL_COLOUR[int(max(v, 0))] if v == v else T.LEVEL_COLOUR[-1] for v in ok["drought_lvl"]]),
                                  hovertext=[f"{r.county}: drought {T.LEVEL_NAME[int(r.drought_lvl)] if r.drought_lvl == r.drought_lvl else 'n/a'}, {r.rain_mm:,.0f} mm a year" for r in ok.itertuples()],
                                  hoverinfo="text"))
    la, lo = ok["lat"], ok["lon"]
    span = max(float(la.max() - la.min()), float(lo.max() - lo.min()), 0.5)
    _layout(fig, False, 460, dict(lat=float(la.mean()), lon=float(lo.mean())), float(np.clip(np.log2(360 / span) - 0.7, 1.0, 10.0)))
    return fig
