"""ACSIS - African Climate & Soil Intelligence System.
Tabs: Overview | Map | Soil | What if | Warnings | Data and sources."""
import html
import json
import threading
import time

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from acsis import config, runtime
from acsis.cms import site as cms_site, stations as cms_stations
from acsis.analysis import climate_diagram as cd, compare, merge as mg, national, portfolio, scenarios as scn, trends, warnings as ew
from acsis.data import county_table, geo, manual, soilgrids
from acsis.data.http import DataUnavailable
from acsis.data.sources import SOURCES, available_ids, commercial_mode, fetch_source
from acsis.data.standard import STANDARD
from acsis.geo import maps
from acsis.ui import charts, climate_art, panels, progress, report_html, theme
from acsis.ui import theme as T

site = cms_site.load()
st.set_page_config(page_title=f"{site['brand_name']}: {site['tagline']}", layout="wide")
design = theme.inject()
ss = st.session_state
ss.setdefault("county", "Kakamega")
ss.setdefault("stations", {})
for k, v in (("d_temp", 2.0), ("rain_pct", 0), ("wind_pct", 0), ("rs_pct", 0), ("d_rh", 0)):
    ss.setdefault(k, v)
names = geo.counties()["county"].tolist()
MN = charts.MONTHS

_mem = lambda: runtime.STORE
mem_get = runtime.get


# ------------------------------------------------------------------ sidebar: place, period, sources, soil
with st.sidebar:
    st.markdown(f'<div class="brand">{html.escape(site["brand_name"])}<small>{html.escape(site["tagline"])}</small></div>', unsafe_allow_html=True)
    st.markdown("#### Place and period")
    st.selectbox("County", names, key="county")
    b0, b1 = st.slider("Baseline period", 1990, 2025, tuple(config.DEFAULT_BASELINE))
    st.caption("1991 to 2020 is the WMO standard climatological normal.")
    st.markdown("#### Climate sources")
    api_ids = st.multiselect("Retrieve from", available_ids(), default=available_ids(), format_func=lambda s: SOURCES[s].label)
    if commercial_mode() and "open_meteo_era5" not in available_ids():
        st.caption("Commercial mode: ERA5 via Open-Meteo is off because its free tier is for non-commercial use. Set OPEN_METEO_API_KEY to enable a paid plan.")
    if st.button("Retry failed sources", help="Failed retrievals are remembered for two minutes so the page stays responsive."):
        runtime.drop_errors()
        st.rerun()
    st.markdown("#### About you")
    st.text_input("Your name (optional)", key="user_name", help="Used only for the greeting. Not stored.")

county = ss["county"]
lat, lon = geo.county_point(county)


kk = lambda *a: a + (round(lat, 4), round(lon, 4), b0)
tasks = []
for sid in api_ids:
    if mem_get(kk("src", sid)) is None:
        tasks.append(progress.Task(kk("src", sid), SOURCES[sid].label, lambda sid=sid: fetch_source(sid, lat, lon, b0), sid))
ph = st.empty()      # always created, so the page layout (and therefore the selected tab) is identical on every run
if tasks:
    first = not ss.get("welcomed")
    progress.run_tasks(tasks, progress.SplashView(ph, county=county, welcome=first, name=ss.get("user_name", "")).update_tasks)
    ph.empty()
    ss["welcomed"] = True
    for t in tasks:
        _mem()[t.key] = (time.time(), t.result if t.status == "done" else {"error": t.error})

sources, fetch_errors = {}, {}
for sid in api_ids:
    v = mem_get(kk("src", sid))
    if isinstance(v, dict):
        fetch_errors[sid] = v["error"]
    elif v is not None:
        sources[sid] = v
def _soil_worker(key, la, lo):
    """Background thread: never calls Streamlit. The page does not wait for it."""
    try:
        res = soilgrids.fetch_profile(la, lo)
    except Exception as e:           # noqa: BLE001
        res = {"error": (str(e) or type(e).__name__)[:200]}
    runtime.put(key, res)


skey = kk("soil")
v = mem_get(skey)
if v is None:
    if soilgrids.is_precomputed(lat, lon):               # stored locally: instant
        _soil_worker(skey, lat, lon)
        v = mem_get(skey)
    else:
        started = runtime.STORE.get(("inflight",) + skey)
        if not started or time.time() - started[0] > 150:
            runtime.put(("inflight",) + skey, True)
            threading.Thread(target=_soil_worker, args=(skey, lat, lon), daemon=True).start()
soil_loading = v is None
soil, soil_err = (None, v["error"]) if isinstance(v, dict) else (v, "")


@st.fragment(run_every=3)
def soil_watch():
    """Polls while soil loads in the background, then refreshes the whole page once."""
    if mem_get(skey) is not None:
        st.rerun()


if soil_loading:
    soil_watch()
NEAR_KM = 50.0
admin_stations = cms_stations.load_active()                    # provided by the administrator; shown automatically near their location
all_stations = {**admin_stations, **ss["stations"]}
dist_st = {sid: manual.distance_km(lat, lon, sd.meta["lat"], sd.meta["lon"]) for sid, sd in all_stations.items()}
far_st = {sid: d for sid, d in dist_st.items() if d > NEAR_KM}
with st.sidebar:
    use_far = st.checkbox(f"Include {len(far_st)} station(s) more than {NEAR_KM:.0f} km away", value=False,
                          help="A distant station describes its own location, not this county. Not recommended.") if far_st else False
for sid, sd in all_stations.items():
    if sid not in far_st or use_far:
        sources[sid] = sd

awc = soilgrids.awc_mm(soil) if soil else None
with st.sidebar:
    st.markdown("#### Soil water capacity")
    if soil_loading:
        pick = "Enter manually"
        st.caption("SoilGrids is loading in the background. An assumed value is used until it arrives; the page updates by itself.")
    elif awc:
        pick = st.radio("Value used in What if and Warnings", [f"SoilGrids estimate, {awc:.0f} mm", "Enter manually"],
                        help="Plant-available water to 1 m depth from SoilGrids field capacity minus wilting point (modelled, mean values).")
    else:
        pick = "Enter manually"
        st.caption("No SoilGrids estimate for this point; enter an assumed value." if soil_err else "SoilGrids water layers are unavailable; enter an assumed value.")
    taw = float(awc) if awc and pick.startswith("SoilGrids") else float(st.number_input("Available water, mm (assumed)", 30, 300, 100, 10))

mast = st.container()
welcome_slot = st.container()    # always present for the same reason
with welcome_slot:
    if not ss.get("welcome_dismissed"):
        nm = ss.get("user_name", "").strip()
        body = html.escape(site["welcome_text"]) if site["welcome_text"] else (
            f'Start with the <b>Overview</b> for the climate of {html.escape(county)}. Open <b>Map</b> to compare all 47 counties, '
            'read the <b>National report</b> for a written summary of all of them, screen your own locations under <b>Sites</b>, test warming in <b>What if</b>, and check <b>Warnings</b> for current conditions. '
            'Everything is traced to its source under <b>Data and sources</b>.')
        st.markdown(f'<div class="welcome"><p><b>New here?</b> {body}</p></div>', unsafe_allow_html=True)
        st.button("Got it", on_click=lambda: ss.__setitem__("welcome_dismissed", True))
tov, tmap, tnat, tsites, tsoil, twhat, twarn, tdata = st.tabs(["Overview", "Map", "National report", "Sites", "Soil", "What if", "Warnings", "Data and sources"], key="page", on_change="rerun", bind="query-params")

def render_data_tab():
    st.markdown("### Sources")
    rows = [{"Source": s.label, "Type": s.kind, "Status": "loaded", "Variables": ", ".join(s.coverage()["Variable"])} for s in sources.values()]
    rows += [{"Source": SOURCES[k].label, "Type": SOURCES[k].kind, "Status": f"failed: {v[:110]}", "Variables": ""} for k, v in fetch_errors.items()]
    rows.append({"Source": "ISRIC SoilGrids 2.0", "Type": "modelled prediction", "Status": "loading in the background" if soil_loading else ("loaded" if soil else f"unavailable: {soil_err[:110]}"),
                 "Variables": "Clay, silt, sand, pH, organic carbon, bulk density, water retention" if soil else ""})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    for k in fetch_errors:
        st.caption(f"{SOURCES[k].label} is unavailable. Nothing was substituted for it.")

    with st.expander("Add station data (manual input)", expanded=not ss["stations"]):
        st.caption("Observations from a weather station, research plot or other record. Values are range-checked, never repaired "
                   "silently, and labelled as user-supplied. Daily data only.")
        mode = st.radio("Input method", ["Upload CSV", "Type or paste values"], horizontal=True)
        raw, cmap, units, date_col, derive = None, {}, {}, None, False
        if mode == "Upload CSV":
            up = st.file_uploader("CSV file (one row per day)", type=["csv", "txt"])
            if up is not None:
                try:
                    raw = pd.read_csv(up, sep=None, engine="python")
                except Exception as e:  # noqa: BLE001
                    st.error(f"Could not read the file: {e}")
            st.download_button("Download CSV template", manual.TEMPLATE, "acsis_station_template.csv", "text/csv")
            if raw is not None:
                st.dataframe(raw.head(5), width="stretch")
                cols = list(raw.columns)
                guess = manual.guess_columns(cols)
                date_col = st.selectbox("Date column", cols, index=next((i for i, c in enumerate(cols) if "date" in str(c).lower()), 0))
                st.markdown("**Map columns and declare units.** Leave a variable as — if it is not in the file.")
                for var, (lab, _) in STANDARD.items():
                    a, b = st.columns([2, 1])
                    pk = a.selectbox(lab, ["—"] + cols, index=(cols.index(guess[var]) + 1) if var in guess else 0, key=f"m_{var}")
                    if pk != "—":
                        cmap[var] = pk
                        units[var] = b.selectbox("Units", manual.unit_choices(var), key=f"u_{var}")
        else:
            seed = pd.DataFrame({"date": ["2020-01-01"], "rain_mm": [0.0], "tmax_c": [None], "tmin_c": [None]})
            raw = st.data_editor(seed, num_rows="dynamic", width="stretch", key="editor")
            st.caption("Paste from a spreadsheet (YYYY-MM-DD dates). Units: mm/day and °C. At least 30 days are needed.")
            date_col = "date"
            for var, c in (("PRECTOTCORR", "rain_mm"), ("T2M_MAX", "tmax_c"), ("T2M_MIN", "tmin_c")):
                cmap[var] = c
                units[var] = "mm/day" if var == "PRECTOTCORR" else "°C"
        if raw is not None:
            m1, m2, m3 = st.columns(3)
            st_name = m1.text_input("Station name")
            st_lat = m2.number_input("Latitude", -90.0, 90.0, round(lat, 4), 0.01, format="%.4f")
            st_lon = m3.number_input("Longitude", -180.0, 180.0, round(lon, 4), 0.01, format="%.4f")
            m4, m5, m6 = st.columns(3)
            st_elev = m4.text_input("Elevation, m (optional)")
            wh = m5.number_input("Wind measurement height (m)", 0.5, 30.0, 2.0, 0.5)
            dfirst = m6.checkbox("Dates are day-first (DD/MM/YYYY)")
            derive = st.checkbox("If mean temperature is missing, approximate it as (Tmax + Tmin) / 2", value=False)
            note = st.text_input("Notes on instrument or quality control (optional)")
            if st.button("Validate and add station", type="primary"):
                try:
                    el = float(st_elev) if st_elev.strip() else None
                    sd, rep = manual.parse_station(raw, date_col, cmap, units, name=st_name, lat=st_lat, lon=st_lon, elevation_m=el,
                                                   wind_height_m=wh, dayfirst=dfirst, derive_tmean=derive, notes=note)
                    ss["stations"][sd.id] = sd
                    ss["station_reports"] = {**ss.get("station_reports", {}), sd.id: rep}
                    st.rerun()
                except (manual.ManualDataError, ValueError) as e:
                    st.error(str(e))

    near_admin = [sd for sid, sd in admin_stations.items() if sid in sources]
    if near_admin:
        st.markdown("#### Stations provided by the administrator")
        for sd in near_admin:
            with st.expander(f"{sd.label}: {sd.df.index.min():%Y-%m-%d} to {sd.df.index.max():%Y-%m-%d}, {dist_st[sd.id]:.0f} km from the county query point"):
                st.dataframe(sd.coverage(), hide_index=True, width="stretch")
                st.caption(f"{sd.prov.license}. {sd.prov.caveats}")
    for sid, sd in list(ss["stations"].items()):
        d = manual.distance_km(lat, lon, sd.meta["lat"], sd.meta["lon"])
        with st.expander(f"{sd.label}: {sd.df.index.min():%Y-%m-%d} to {sd.df.index.max():%Y-%m-%d}, {d:.0f} km from the county query point"):
            if sid in far_st:
                st.markdown(f'<div class="warn">This station is {d:.0f} km from the county query point, so it describes its own location, not this county. '
                            + ("It is included because you ticked the option in the sidebar." if use_far else "It is excluded from comparison and merging.") + '</div>', unsafe_allow_html=True)
            st.dataframe(sd.coverage(), hide_index=True, width="stretch")
            rep = ss.get("station_reports", {}).get(sid, [])
            if rep:
                st.dataframe(pd.DataFrame(rep), hide_index=True, width="stretch")
            else:
                st.caption("Validation found nothing to flag.")
            if st.button("Remove station", key=f"rm_{sid}"):
                ss["stations"].pop(sid)
                st.rerun()

    st.markdown("### Comparison")
    cmp = pd.DataFrame()
    if len(sources) >= 2:
        cmp = compare.compare(sources)
        if cmp.empty:
            st.info("Comparison needs two sources that share at least 365 days of the same variable.")
        else:
            st.dataframe(cmp.style.format({c: "{:.2f}" for c in cmp.columns if c not in ("Variable", "Units", "A", "B", "B is station", "Overlap (days)")}, na_rep="–"),
                         hide_index=True, width="stretch")
            st.caption("Bias = A minus B on shared days. Between two reanalyses, differences show disagreement, not error against truth. A user-supplied "
                       "station can act as a reference, for its own location only. Day boundaries (GMT or local time) lower daily correlations; monthly r is more robust.")
            g1, g2 = st.columns(2)
            for col, var, ttl in ((g1, "PRECTOTCORR", "Mean monthly rainfall by source (mm)"), (g2, "T2M", "Mean monthly temperature by source (°C)")):
                clim = compare.monthly_climatology(sources, var)
                if not clim.empty:
                    f = go.Figure()
                    for i, c in enumerate(clim.columns):
                        colr = T.SRC_COLOURS[i % 5]
                        if var == "PRECTOTCORR":
                            f.add_bar(x=MN, y=clim[c], name=c, marker_color=colr)
                        else:
                            f.add_scatter(x=MN, y=clim[c], name=c, line=dict(color=colr, width=2.5))
                    with col:
                        theme.show(T.titled(f, ttl, 320))
    else:
        st.info("Load a second source, or add a station, to compare datasets.")

    st.markdown("### Merge")
    if not ids:
        st.error("No climate data are available. Check your connection, or add station data above.")
    else:
        mc1, mc2 = st.columns([3, 2])
        mc1.multiselect("Sources to merge, highest priority first", ids, format_func=lambda s: sources[s].label, key="merge_priority")
        mc2.radio("Method", list(mg.METHODS), format_func=mg.METHODS.get, key="merge_method")
        if method == "bias_adjusted":
            st.selectbox("Reference source", priority, format_func=lambda s: sources[s].label, key="merge_ref")
        if merge_error:
            st.error(merge_error)
        if merged is not None:
            sh = merged.shares(sources)
            sh.columns = [sources[c].label if c in sources else c for c in sh.columns]
            st.dataframe(sh.style.format("{:.1f}%"), width="stretch")
            st.caption("Share of each merged variable's values that came from each source. Merged data are derived data, not observations. "
                       "Every value's origin is kept in the export.")
            for line in merged.log:
                st.caption("• " + line)
            if len(merged.adjustments):
                with st.expander("Bias-adjustment factors"):
                    st.dataframe(merged.adjustments, hide_index=True, width="stretch")
                st.caption("Monthly ratio (rainfall, radiation, wind) or offset (temperature, humidity) estimated on days shared with the reference. "
                           "This corrects mean bias only; it does not fix wet-day frequency or extremes.")
            export = merged.df.join(merged.source_map.add_suffix("__source"))
            e1, e2 = st.columns(2)
            e1.download_button("Download merged data (CSV, with per-value source)", export.to_csv(), f"acsis_{county}_merged.csv", "text/csv")
            meta_json = {"county": county, "query_point": [lat, lon], "method": method, "priority": priority, "reference": ref,
                         "sources": [sources[p].prov.as_dict() for p in priority], "soil": soil.prov.as_dict() if soil else None, "log": merged.log}
            e2.download_button("Download sources and methods (JSON)", json.dumps(meta_json, indent=2, default=str), f"acsis_{county}_sources.json")

    st.markdown("### Attribution")
    st.dataframe(panels.attribution_table(act_src, [soil.prov] if soil else ()), hide_index=True, width="stretch")
    st.caption("Sources behind the dataset currently used for analysis, plus SoilGrids for soil. Verify citation wording against each provider's current guidance before publication.")


for _k in ("d_temp", "rain_pct", "wind_pct", "rs_pct", "d_rh", "hm_mode", "map_layer", "map_basemap", "map_mask", "merge_priority", "merge_method", "merge_ref", "dataset"):
    if _k in ss:
        ss[_k] = ss[_k]                 # keeps a widget's value alive while its tab is not open (Streamlit drops state of widgets that are not drawn)
ids, merged, merge_error, priority, method, ref = list(sources), None, "", [], "priority", None
if ids:
    default_priority = [i for i in ids if sources[i].kind.startswith("observation")] + [i for i in ids if i == "nasa_power"] + \
                       [i for i in ids if not sources[i].kind.startswith("observation") and i != "nasa_power"]
    ss["merge_priority"] = [p for p in ss.get("merge_priority", default_priority) if p in ids] or default_priority
    ss.setdefault("merge_method", "priority")
    priority, method = ss["merge_priority"], ss["merge_method"]
    ref = ss.get("merge_ref") if ss.get("merge_ref") in priority else priority[0]
    if method == "bias_adjusted":
        ss["merge_ref"] = ref
    try:
        merged = mg.merge_sources({k: sources[k] for k in priority}, method, priority, ref if method == "bias_adjusted" else None)
    except ValueError as e:
        merge_error = str(e)
with st.sidebar:
    opts = (["Merged"] if merged is not None else []) + list(sources)
    st.markdown("#### Dataset for analysis")
    active = None
    if opts:
        if ss.get("dataset") not in opts:
            ss["dataset"] = opts[0]
        active = st.radio("Dataset", opts, format_func=lambda s: "Merged dataset" if s == "Merged" else sources[s].label, label_visibility="collapsed", key="dataset")

if not sources or active is None:
    with mast:
        st.markdown(f'<div class="mast"><h1>{county}</h1><p>No climate data could be loaded. Open Data and sources to see why, or add station data.</p></div>', unsafe_allow_html=True)
    with tdata:
        render_data_tab()
    st.stop()

if active == "Merged":
    act_df, order = merged.df, merged.priority
    act_src = [sources[i] for i in order if i in merged.contributing()] or [sources[i] for i in order]
    merge_note = f"Merged by method: {mg.METHODS[merged.method].split(':')[0].lower()}."
else:
    act_df, order, act_src, merge_note = sources[active].df, [active], [sources[active]], ""
elev = next((sources[i].meta.get("elevation_m") for i in order if sources[i].meta.get("elevation_m") is not None), None)
foot = panels.footer(act_src, merge_note)

missing = [STANDARD[c][0] for c in scn.REQUIRED if c not in act_df]
full = scn.prepare(act_df) if not missing else None
base = full.loc[f"{b0}-01-01":f"{b1}-12-31"] if full is not None else None
ready = base is not None and base.index.year.nunique() >= 20 and elev is not None
why = (f"The selected dataset lacks: {', '.join(missing)}. NASA POWER provides all of them; choose the merged dataset or NASA POWER."
       if missing else "Fewer than 20 complete baseline years, or no elevation is available (needed for evapotranspiration).")

def agreement_text(cmp):
    if cmp.empty:
        return None
    r = cmp[(cmp.Variable == "Rainfall") & (cmp["B is station"] == "no")]
    if r.empty:
        return None
    x = r.iloc[0]
    if not np.isfinite(x["Rain bias (%)"]):
        return None
    side = "lower" if x["Rain bias (%)"] < 0 else "higher"
    return f"{x['A']} rainfall is {abs(x['Rain bias (%)']):.0f}% {side} than {x['B']}", f"Monthly correlation {x['r (monthly)']:.2f} over {x['Overlap (days)']:,} shared days"


with tdata:
    if tdata.open:
        render_data_tab()

# ================================================================== Overview
@st.cache_data(show_spinner=False, max_entries=64)
def basic_stats(df: pd.DataFrame, y0: int, y1: int) -> dict:
    """County summary used by the masthead and the Overview. Cached, so switching tabs costs nothing."""
    need = ["PRECTOTCORR", "T2M"]
    if not all(c in df for c in need):
        return {"status": "missing"}
    bb = scn.prepare(df, need).loc[f"{y0}-01-01":f"{y1}-12-31"]
    if bb.index.year.nunique() < 20:
        return {"status": "short"}
    norm = cd.monthly_normals(bb)
    rm = trends.monthly_totals(bb["PRECTOTCORR"])
    annual = rm.groupby(rm.index.year).sum(min_count=12).dropna()
    tann = bb["T2M"].groupby(bb.index.year).mean()
    allt = scn.prepare(df, ["T2M"])                                   # every complete year in the dataset, including years after the baseline
    return {"status": "ok", "norm": norm, "annual": annual, "tann": tann, "tann_all": allt["T2M"].groupby(allt.index.year).mean(), "mkr": trends.mann_kendall(annual), "mkt": trends.mann_kendall(tann),
            "n_h": int(cd.humid_mask(norm).sum()) if norm is not None else None}


S = basic_stats(act_df, b0, b1)
lede = None
if S["status"] == "ok":
    lede = f"<b>{S['annual'].mean():,.0f} mm</b> of rain a year and a mean temperature of <b>{S['tann'].mean():.1f} °C</b> over {b0} to {b1}" + (f", with {S['n_h']} humid months." if S["n_h"] is not None else ".")

with tov:
    if tov.open:
        if S["status"] == "missing":
            st.info("The selected dataset has no rainfall and mean temperature. Choose another dataset in the sidebar.")
        elif S["status"] == "short":
            st.warning("Fewer than 20 complete baseline years are available in the selected dataset; statistics would be unreliable.")
        else:
            norm, annual, tann, mkr, mkt, n_h = S["norm"], S["annual"], S["tann"], S["mkr"], S["mkt"], S["n_h"]
            cmp = compare.compare(sources) if len(sources) >= 2 else pd.DataFrame()
            rows = [("Rainfall", f"{annual.mean():,.0f} mm a year", f"{annual.min():,.0f} to {annual.max():,.0f} mm across {len(annual)} years")]
            if "trend" in mkt:
                rows.append(("Temperature", f"{tann.mean():.1f} °C", (f"Warming {mkt['sen_slope_per_year'] * 10:+.2f} °C per decade" if mkt["significant"] else "No significant trend") + f" (p = {mkt['p']:.2f})"))
            if n_h is not None:
                rows.append(("Humid months", f"{n_h} of 12", "Rain above twice the temperature in °C"))
            if "trend" in mkr:
                rows.append(("Rainfall trend", (f"{mkr['sen_slope_per_year'] * 10:+.0f} mm per decade" if mkr["significant"] else "No significant trend"), f"Mann–Kendall p = {mkr['p']:.2f}, Sen slope"))
            if ready:
                et = scn.eto(base, lat, elev).groupby(base.index.year).sum().mean()
                rows.append(("Aridity index", f"{annual.mean() / et:.2f}", f"Rainfall divided by reference evapotranspiration ({et:,.0f} mm)"))
            ag = agreement_text(cmp)
            if ag:
                rows.append(("Source agreement", ag[0], ag[1]))
            left, right = st.columns([7, 3], gap="large")
            with left:
                with st.container(key="hero"):
                    if norm is None:
                        st.info("A climate diagram needs 12 calendar months with enough data.")
                    else:
                        theme.show(charts.climate_diagram(norm), key="hero_chart")
                st.caption("Rainfall (blue) and temperature (ochre) are drawn at 1 °C to 2 mm. Where the rainfall curve is above the temperature curve a month "
                           "is humid; where it is below, it is dry (hatched). Method: Walter and Lieth (1960).")
            with right:
                st.markdown(panels.ledger(rows), unsafe_allow_html=True)
            a, b = st.columns(2)
            with a:
                theme.show(charts.anomaly_bars(annual, "Rainfall by year" + (f": {mkr['sen_slope_per_year'] * 10:+.0f} mm per decade" if mkr.get("significant") else ""),
                                               "mm", T.RAIN, T.HEAT, trend=cd.sen_line(annual) if mkr.get("significant") else None), key="rain_anom")
            with b:
                theme.show(charts.anomaly_bars(tann, "Temperature by year" + (f": {mkt['sen_slope_per_year'] * 10:+.2f} °C per decade" if mkt.get("significant") else ""),
                                               "°C", T.LATERITE, T.RAIN, trend=cd.sen_line(tann) if mkt.get("significant") else None), key="temp_anom")
        st.markdown(foot, unsafe_allow_html=True)

with mast:
    src_pills = panels.pills([f"{s.label}, {s.kind}" for s in act_src] + (["Soil: ISRIC SoilGrids, modelled"] if soil else []))
    stripes = climate_art.stripes_html(S["tann_all"], S["tann"].mean(), f"{b0} to {b1}") if S["status"] == "ok" and site["hero_art"] else ""
    lede_html = lede or "Choose a dataset with rainfall and temperature to see the county summary."
    st.markdown(climate_art.hero_html(county, lede_html, src_pills, stripes) if site["hero_art"]
                else f'<div class="mast"><h1>{html.escape(county)}</h1><p>{lede_html}</p><div>{src_pills}</div></div>', unsafe_allow_html=True)

def compute_counties(kind: str, ph):
    """Retrieve all 47 counties with a progress screen, store the table, and refresh every tab."""
    k = "county_power" if kind == "power" else "county_era5"
    fp = progress.FractionProgress(progress.SplashView(ph), "Analysing all 47 counties" if kind == "power" else "Comparing with ERA5",
                                   "Retrieving each county's record. This is stored afterwards, so it is slow only once.", "Counties retrieved")
    tbl = county_table.build(kind, b0, b1, workers=3 if kind == "power" else 2, progress=fp)
    ph.empty()
    if len(tbl[tbl["error"] == ""]):
        ss[k] = tbl
        tbl.to_csv(county_table.disk_path(kind, b0, b1), index=False)
        st.rerun()
    st.error("No county could be retrieved. " + tbl["error"].iloc[0])


def county_frame():
    P = ss.get("county_power")
    if P is None:
        return None
    Tb = P.copy()
    if "county_era5" in ss:
        Tb = Tb.merge(ss["county_era5"][["county", "era5_rain_mm", "era5_temp_c"]], on="county", how="left")
        Tb["rain_diff_mm"], Tb["temp_diff_c"] = Tb["era5_rain_mm"] - Tb["rain_mm"], Tb["era5_temp_c"] - Tb["temp_c"]
    return Tb


# ================================================================== Map
with tmap:
    if tmap.open:
        map_slot = st.empty()      # progress screen appears here, at the top of the tab
        st.markdown('<div class="note">County layers are computed from <b>NASA POWER only</b> (one source with global coverage and every required variable) at one '
                    'representative point per county, so values are regional estimates. The ERA5 layers show where two reanalyses disagree. The selected county '
                    '(sidebar) is outlined; dark dots are the query points.</div>', unsafe_allow_html=True)
        key = (b0, b1)
        if ss.get("county_key") != key:
            ss["county_key"] = key
            for k in ("county_power", "county_era5"):
                ss.pop(k, None)
            for kind, k in (("power", "county_power"), ("era5", "county_era5")):
                p = county_table.disk_path(kind, b0, b1)
                if p.exists():
                    ss[k] = pd.read_csv(p).assign(error=lambda d: d["error"].astype("object").fillna(""))
        basemap = "tiles" if st.radio("Basemap", ["Plain boundaries (works offline)", "Street tiles (needs internet)"], horizontal=True, key="map_basemap").startswith("Street") else "plain"
        b_a, b_b, _ = st.columns([2, 2, 3])
        if b_a.button("Compute county layers (NASA POWER, 47 requests)"):
            compute_counties("power", map_slot)
        if b_b.button("Add ERA5 comparison (Open-Meteo, 47 requests)", disabled="county_power" not in ss):
            compute_counties("era5", map_slot)
        P = ss.get("county_power")
        if P is None:
            st.info("Nothing to map yet. Compute the county layers to retrieve data for all 47 counties; results are cached afterwards.")
        else:
            Tb = county_frame()
            avail = [k for k, v in maps.LAYERS.items() if v[0] in Tb.columns and Tb[v[0]].notna().any()]
            l1, l2 = st.columns([3, 2])
            layer = l1.selectbox("Layer", avail, key="map_layer")
            mask = l2.checkbox("Show only significant trends (p < 0.05)", value=False, disabled=(layer != "Rainfall trend"), key="map_mask")
            bad = Tb[Tb["error"] != ""]
            if len(bad):
                st.warning(f"{len(bad)} county(ies) could not be retrieved and are left blank. No values were substituted.")
            theme.show(maps.county_choropleth(Tb, layer, county, mask, basemap), key="county_map")
            row = Tb[Tb["county"] == county]
            if len(row) and row["error"].iloc[0] == "":
                r = row.iloc[0]
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Rainfall", f"{r['rain_mm']:.0f} mm a year")
                c2.metric("Temperature", f"{r['temp_c']:.1f} °C")
                c3.metric("Aridity index", f"{r['aridity']:.2f}")
                c4.metric("SPI-3 and SPEI-3", f"{r['spi3']:.2f} and {r['spei3']:.2f}", help=f"As of {r['asof']}")
            st.download_button("Download county table (CSV)", Tb.to_csv(index=False), "acsis_county_layers.csv", "text/csv")
        stations = [{"name": s.meta["station"], "lat": s.meta["lat"], "lon": s.meta["lon"], "dist": manual.distance_km(lat, lon, s.meta["lat"], s.meta["lon"])}
                    for s in ss["stations"].values()]
        st.markdown(f"### {county}: query point, stations and product resolution")
        theme.show(maps.detail_map(county, lat, lon, stations, {"NASA POWER": (0.5, 0.625), "ERA5": (0.25, 0.25)}, basemap), key="detail_map")
        st.caption("Boxes show each product's nominal grid size centred on the query point (indicative scale, not the exact cell). Features smaller than "
                   "that, such as valley rainfall or elevation effects, are not resolved.")
        st.markdown(panels.footer(act_src, "County layers: NASA POWER" + ("; comparison layer: ERA5 via Open-Meteo." if "county_era5" in ss else "."), open_meteo="county_era5" in ss), unsafe_allow_html=True)

# ================================================================== National report
with tnat:
    if tnat.open:
        nat_slot = st.empty()
        st.markdown("### All 47 counties")
        Tn = county_frame()
        if Tn is None:
            st.markdown('<div class="note">This section analyses every county at once and writes a report from the results: current drought, heat and rain conditions, '
                        'climate regimes, rainfall trends and, optionally, where two data sources disagree. It retrieves 47 NASA POWER records, which takes a few minutes the first '
                        'time (a progress screen shows the time left). The results are stored afterwards.</div>', unsafe_allow_html=True)
            if st.button("Generate national report", type="primary"):
                compute_counties("power", nat_slot)
        else:
            F = national.analyse(Tn, b0, b1)
            sections = national.narrative(F)
            if not sections:
                st.error("No county could be analysed. " + (Tn["error"].iloc[0] if len(Tn) else ""))
            else:
                if "county_era5" not in ss and st.button("Add ERA5 comparison (47 more requests)"):
                    compute_counties("era5", nat_slot)
                for sec in sections:
                    items = "".join(f"<li>{html.escape(i)}</li>" for i in sec["items"])
                    st.markdown(f'<div class="report"><h3>{html.escape(sec["title"])}</h3>' + "".join(f"<p>{html.escape(x)}</p>" for x in sec["paras"])
                                + (f"<ul>{items}</ul>" if items else "") + "</div>", unsafe_allow_html=True)
                    if sec["title"] == "Climate regimes":
                        ca, cb = st.columns(2)
                        with ca:
                            theme.show(charts.national_rain_rank(F["ok"]))
                        with cb:
                            theme.show(charts.national_drought(F["ok"]))
                        theme.show(charts.national_scatter(F["ok"]))
                    if sec["title"] == "Rainfall trends":
                        theme.show(charts.national_trends(F["ok"]))
                st.markdown("### County table")
                tbl = national.summary_table(F["ok"])
                st.dataframe(tbl, hide_index=True, width="stretch")
                sig = (b0, b1, len(F["ok"]), F["data_end"], "county_era5" in ss)
                d1, d2, d3 = st.columns(3)
                if d1.button("Prepare report for download"):
                    src_lines = [x.prov.citation or x.prov.source for x in sources.values() if x.kind == "reanalysis"] or ["NASA POWER (MERRA-2) reanalysis"]
                    figs = [("rain", charts.national_rain_rank(F["ok"])), ("drought", charts.national_drought(F["ok"])), ("scatter", charts.national_scatter(F["ok"])), ("trends", charts.national_trends(F["ok"]))]
                    ss["report"] = (sig, report_html.build_report(F, sections, figs, tbl, src_lines, design, site["brand_name"]))
                if ss.get("report") and ss["report"][0] == sig:
                    d2.download_button("Download report (HTML, prints to PDF)", ss["report"][1], f"acsis_national_report_{b0}_{b1}.html", "text/html")
                d3.download_button("Download county table (CSV)", tbl.to_csv(index=False), "acsis_county_summary.csv", "text/csv")
        st.markdown(panels.footer(act_src, "National analysis: NASA POWER" + ("; comparison: ERA5 via Open-Meteo." if "county_era5" in ss else "."), open_meteo="county_era5" in ss), unsafe_allow_html=True)

# ================================================================== Sites (company site screening)
with tsites:
    if tsites.open:
        sites_slot = st.empty()
        st.markdown("### Screen your own sites")
        st.markdown('<div class="note">Upload a list of locations (farms, facilities, collateral, projects) anywhere in the world. Each site is screened for current drought, heat, heavy rain and dry-spell alerts, '
                    'aridity and rainfall trend, then ranked and written up in a report you can download. Up to 100 sites; the first run takes about a minute per ten sites and is stored afterwards.</div>', unsafe_allow_html=True)
        u1, u2 = st.columns([2, 1])
        up = u1.file_uploader("Sites CSV: name, lat, lon and an optional group column", type=["csv", "txt"], key="sites_file")
        u2.download_button("Download CSV template", portfolio.TEMPLATE, "acsis_sites_template.csv", "text/csv")
        if u2.button("Use example sites"):
            ss["sites_raw"] = portfolio.EXAMPLE
        if up is not None:
            try:
                ss["sites_raw"] = pd.read_csv(up, sep=None, engine="python")
            except Exception as e:  # noqa: BLE001
                st.error(f"Could not read the file: {e}")
        raw_sites, sites = ss.get("sites_raw"), None
        if raw_sites is not None:
            try:
                sites, srep = portfolio.parse_sites(raw_sites)
            except ValueError as e:
                st.error(str(e))
        if sites is not None:
            if srep:
                st.dataframe(pd.DataFrame(srep), hide_index=True, width="stretch")
            sig = (tuple(map(tuple, sites[["name", "lat", "lon"]].round(4).values.tolist())), b0, b1)
            st.dataframe(sites, hide_index=True, width="stretch", height=min(240, 40 + 35 * len(sites)))
            if st.button("Screen these sites", type="primary"):
                fp = progress.FractionProgress(progress.SplashView(sites_slot), "Screening your sites", "Retrieving climate records for each location.", "Sites screened")
                tbl_new = county_table.build_points(list(sites[["name", "lat", "lon"]].itertuples(index=False, name=None)), b0, b1, workers=3, progress=fp)
                sites_slot.empty()
                if len(tbl_new[tbl_new["error"] == ""]):
                    ss["sites_result"] = (sig, tbl_new.merge(sites[["name", "group"]].rename(columns={"name": "county"}), on="county", how="left"))
                    st.rerun()
                st.error("No site could be retrieved. " + tbl_new["error"].iloc[0])
            res = ss.get("sites_result")
            if res and res[0] == sig:
                tbl_s = res[1]
                secs = portfolio.narrative_sites(tbl_s, b0, b1)
                Fs = national.analyse(tbl_s, b0, b1, n_total=len(tbl_s))
                theme.show(maps.sites_map(tbl_s), key="sites_map")
                for sec in secs:
                    its = "".join(f"<li>{html.escape(i)}</li>" for i in sec["items"])
                    st.markdown(f'<div class="report"><h3>{html.escape(sec["title"])}</h3>' + "".join(f"<p>{html.escape(x)}</p>" for x in sec["paras"]) + (f"<ul>{its}</ul>" if its else "") + "</div>", unsafe_allow_html=True)
                ranked = portfolio.rank(tbl_s)
                show_cols = {"county": "Site", "group": "Group", "active_alerts": "Active alerts", "rain_mm": "Rainfall (mm/yr)", "temp_c": "Temperature (°C)", "aridity": "Aridity index", "spi3": "SPI-3", "spei3": "SPEI-3"}
                table_s = ranked[[c for c in show_cols if c in ranked]].rename(columns=show_cols).round(2)
                st.markdown("### Ranked sites")
                st.dataframe(table_s, hide_index=True, width="stretch")
                d1, d2, d3 = st.columns(3)
                d3.download_button("Download ranked table (CSV)", table_s.to_csv(index=False), "acsis_site_screening.csv", "text/csv")
                if d1.button("Prepare report for download", key="sites_prep"):
                    figs_s = [charts.national_rain_rank(Fs["ok"]), charts.national_drought(Fs["ok"]), charts.national_scatter(Fs["ok"])]
                    src_lines = [x.prov.citation or x.prov.source for x in sources.values() if x.id == "nasa_power"] or ["NASA POWER (MERRA-2) reanalysis"]
                    ss["sites_report"] = (sig, report_html.build_report(Fs, secs, [], table_s, src_lines, design, site["brand_name"], title="Site screening report", scope="sites",
                                                                        fig_after={"Climate regimes": figs_s}))
                if ss.get("sites_report") and ss["sites_report"][0] == sig:
                    d2.download_button("Download report (HTML, prints to PDF)", ss["sites_report"][1], "acsis_site_screening_report.html", "text/html")
        st.markdown(panels.footer(act_src, "Site screening: NASA POWER."), unsafe_allow_html=True)

# ================================================================== Soil
with tsoil:
    if tsoil.open:
        if soil_loading:
            st.markdown('<div class="splash"><h2>Soil data is on its way</h2><p class="lead">Kindly wait. The soil service (ISRIC SoilGrids) is a free research service and can be slow. '
                        'The rest of the dashboard is ready to use, and this page will fill in by itself.</p></div>', unsafe_allow_html=True)
        elif soil is None:
            st.info(f"No soil profile is available for {county}. {soil_err} Nothing was substituted.")
            st.button("Try the soil service again", on_click=runtime.drop_errors)
        else:
            df = soil.df
            st.markdown('<div class="note">SoilGrids values are <b>machine-learning predictions</b> for a 250 m cell at the query point, not measurements. '
                        'Bars and whiskers show the 5th to 95th percentile range where available.</div>', unsafe_allow_html=True)
            l, r = st.columns([3, 2], gap="large")
            with l:
                theme.show(charts.texture_chart(df))
            with r:
                top = df[(df.depth == "0-5cm")].set_index("property")["mean"]
                rows = []
                if awc:
                    rows.append(("Plant-available water, 0 to 1 m", f"{awc:.0f} mm", "Field capacity minus wilting point, mean values, coarse fragments not subtracted"))
                for p, lab, fmt in (("phh2o", "Topsoil pH", "{:.1f}"), ("soc", "Topsoil organic carbon", "{:.1f} " + soil.units.get("soc", "")), ("bdod", "Topsoil bulk density", "{:.2f} " + soil.units.get("bdod", ""))):
                    if p in top.index and np.isfinite(top[p]):
                        rows.append((lab, fmt.format(top[p]).strip(), "0 to 5 cm layer"))
                st.markdown(panels.ledger(rows), unsafe_allow_html=True)
            c1, c2, c3 = st.columns(3)
            for col, p, ttl, colr in ((c1, "phh2o", "pH (water)", T.FOREST), (c2, "soc", "Organic carbon", T.SOIL["clay"]), (c3, "bdod", "Bulk density", T.HEAT_DK)):
                if p in set(df.property):
                    with col:
                        theme.show(charts.profile_chart(df, p, ttl, soil.units.get(p, ""), colr))
            st.download_button("Download soil profile (CSV)", df.to_csv(index=False), f"acsis_{county}_soilgrids.csv", "text/csv")
        st.markdown('<div class="src"><b>Data used in this view:</b> ISRIC SoilGrids 2.0 (modelled prediction, 250 m). Citation: Poggio et al. (2021), SOIL 7, 217–240. '
                    'Full details are listed under Data and sources.</div>', unsafe_allow_html=True)

# ================================================================== What if
with twhat:
    if twhat.open:
        if not ready:
            st.info(why)
        else:
            th0 = scn.baseline_thresholds(base)
            st.markdown('<div class="warn"><b>A sensitivity test, not a projection.</b> Your settings perturb the historical baseline (delta-change method). Rainfall change is '
                        'applied to every day equally, so intensity patterns stay the same. How wind, rainfall and humidity respond to warming is uncertain for any one place: '
                        'treat these settings as assumptions. Theory only: air holds about 7% more moisture per °C (Clausius–Clapeyron).</div>', unsafe_allow_html=True)
            cL, cR = st.columns([1, 2.3], gap="large")
            with cL:
                st.markdown("#### Warming")
                pb = st.columns(3)
                for c, v in zip(pb, (1.5, 2.0, 3.0)):
                    c.button(f"+{v:g} °C", key=f"pre{v}", on_click=lambda v=v: ss.__setitem__("d_temp", v), width="stretch")
                d_temp = st.slider("Temperature change (°C)", -2.0, 6.0, step=0.5, key="d_temp")
                hm_mode = st.radio("Humidity response to warming", list(scn.HUMIDITY_MODES), format_func=scn.HUMIDITY_MODES.get, key="hm_mode")
                st.markdown("#### Moisture and wind")
                rain_pct = st.slider("Rainfall change (%)", -40, 40, step=5, key="rain_pct")
                wind_pct = st.slider("Wind speed change (%)", -30, 30, step=5, key="wind_pct")
                d_rh = st.slider("Extra relative-humidity change (points)", -15, 15, step=1, key="d_rh")
                st.markdown("#### Radiation and thresholds")
                rs_pct = st.slider("Solar radiation change (%)", -10, 10, step=1, key="rs_pct")
                heat_c = st.number_input("Hot-day threshold, Tmax (°C)", 20.0, 45.0, float(th0["heat_c"]), 0.5, help="Default is the baseline 95th percentile of Tmax.")
            sc = scn.Scenario(d_temp, rain_pct, wind_pct, rs_pct, d_rh, hm_mode)
            sdata = scn.apply(base, sc)
            ind_b, eto_b = scn.indicators(base, lat, elev, heat_c, th0["heavy_mm"], taw)
            ind_s, eto_s = scn.indicators(sdata, lat, elev, heat_c, th0["heavy_mm"], taw)
            mb = trends.monthly_totals(base["PRECTOTCORR"]) - trends.monthly_totals(eto_b)
            ms = trends.monthly_totals(sdata["PRECTOTCORR"]) - trends.monthly_totals(eto_s)
            sp_b, sp_s = trends.spei(mb, 3), trends.spei(ms, 3, calibration=mb)
            sev_b, sev_s = (sp_b <= -1.5).mean() * 100, (sp_s <= -1.5).mean() * 100
            col = lambda ind, pre: next(c for c in ind.columns if c.startswith(pre))
            et_c, wb_c = col(ind_b, "Reference evapotranspiration"), col(ind_b, "Climatic water balance")
            with cR:
                if d_temp == 0 and rain_pct == 0 and wind_pct == 0 and rs_pct == 0 and d_rh == 0:
                    st.markdown('<div class="headline">No change is selected, so the scenario equals the baseline. Move a slider or choose a warming level.</div>', unsafe_allow_html=True)
                else:
                    bits = ([f"{d_temp:+.1f} °C"] if d_temp else []) + ([f"rainfall {rain_pct:+d}%"] if rain_pct else []) + ([f"wind {wind_pct:+d}%"] if wind_pct else []) \
                        + ([f"solar radiation {rs_pct:+d}%"] if rs_pct else []) + ([f"humidity {d_rh:+d} points"] if d_rh else [])
                    setting = bits[0] if len(bits) == 1 else ", ".join(bits[:-1]) + " and " + bits[-1]
                    st.markdown(f'<div class="headline">At {setting}, yearly evaporative demand in {county} '
                                f'changes by {(ind_s[et_c].mean() / ind_b[et_c].mean() - 1) * 100:+.1f}% and the water balance by {ind_s[wb_c].mean() - ind_b[wb_c].mean():+.0f} mm. '
                                f'Months in severe drought (SPEI-3 of −1.5 or below) go from {sev_b:.0f}% to {sev_s:.0f}%.</div>', unsafe_allow_html=True)
                tab = pd.DataFrame({"Baseline": ind_b.mean(), "Scenario": ind_s.mean()})
                tab["Change"] = tab["Scenario"] - tab["Baseline"]
                tab["Change %"] = np.where(tab["Baseline"].abs() > 1e-9, tab["Change"] / tab["Baseline"] * 100, np.nan)
                st.dataframe(tab.style.format({"Baseline": "{:.2f}", "Scenario": "{:.2f}", "Change": "{:+.2f}", "Change %": "{:+.1f}"}), width="stretch")
                st.caption(f"Means over {base.index.year.nunique()} complete baseline years. Heavy-rain threshold ({th0['heavy_mm']:g} mm/day) is the baseline 95th percentile of wet days. "
                           f"ET0: FAO-56 Penman–Monteith (Allen et al., 1998). Soil water: single-layer bucket with {taw:.0f} mm capacity.")
                cb, cs = scn.monthly_climatology(base, eto_b), scn.monthly_climatology(sdata, eto_s)
                f1 = go.Figure()
                f1.add_bar(x=MN, y=cb["Rainfall"], name="Rainfall, baseline", marker_color=T.RAIN_LT)
                f1.add_bar(x=MN, y=cs["Rainfall"], name="Rainfall, scenario", marker_color=T.RAIN)
                f1.add_scatter(x=MN, y=cb["ET0"], name="ET0, baseline", line=dict(color=T.HEAT, width=2.5))
                f1.add_scatter(x=MN, y=cs["ET0"], name="ET0, scenario", line=dict(color=T.LATERITE, width=2.5, dash="dash"))
                theme.show(T.titled(f1, "Monthly water supply and demand (mm)"))
                f2 = go.Figure()
                f2.add_hrect(y0=-3.5, y1=-1.5, fillcolor=T.LEVEL_COLOUR[2], opacity=0.12, line_width=0)
                f2.add_scatter(x=sp_b.index, y=sp_b, name="Baseline", line=dict(color=T.RAIN, width=1.5))
                f2.add_scatter(x=sp_s.index, y=sp_s, name="Scenario", line=dict(color=T.LATERITE, width=1.5))
                f2.update_layout(yaxis=dict(title="SPEI-3", range=[-3.5, 3]), xaxis=dict(showgrid=False))
                theme.show(T.titled(f2, "SPEI-3 against the baseline climate (shaded: severe drought or worse)"))
                sens = scn.eto_sensitivity(base, lat, elev)
                f3 = go.Figure(go.Bar(y=sens["Perturbation"], x=sens["ET0 change (%)"], orientation="h", marker_color=T.FOREST))
                f3.update_layout(yaxis=dict(autorange="reversed"))
                theme.show(T.titled(f3, "What drives evaporative demand? Change in annual ET0 per perturbation (%)", 300))
        st.markdown(foot, unsafe_allow_html=True)

# ================================================================== Warnings
with twarn:
    if twarn.open:
        if not ready:
            st.info(why)
        else:
            st.markdown('<div class="warn"><b>Monitoring, not forecasting.</b> Levels compare recent reanalysis data with this county’s baseline climatology using percentile and '
                        'standard-index thresholds. They are statistical conventions, not impact-calibrated, and carry data latency of several days. No forecast is connected yet.</div>',
                        unsafe_allow_html=True)
            valid = act_df[scn.REQUIRED].interpolate(limit=3, limit_area="inside").dropna()
            th = ew.build_thresholds(base)
            rmv = trends.monthly_totals(valid["PRECTOTCORR"])
            spi3 = trends.spi(rmv, 3, ref=(b0, b1))
            spei3 = trends.spei(rmv - trends.monthly_totals(scn.eto(valid, lat, elev)), 3, ref=(b0, b1))
            asof = pd.Timestamp(st.date_input("Assess as of (pick a past date to replay an event)", valid.index[-1].date(),
                                              min_value=valid.index[400].date(), max_value=valid.index[-1].date()))
            res = ew.assess(valid, th, asof, spi3, spei3)
            st.markdown(panels.ribbon([(nm, r["level"], r["value"], r["detail"]) for nm, r in res.items()]), unsafe_allow_html=True)
            w = pd.DataFrame({"SPI-3": spi3, "SPEI-3": spei3}).loc[:asof].dropna(how="all").tail(48)
            theme.show(charts.drought_chart(w))
            st.caption(f"Latest complete data in the selected dataset: {valid.index[-1]:%d %b %Y}. SPI and SPEI are calibrated on {b0} to {b1}.")
        st.markdown(foot, unsafe_allow_html=True)

if site["footer_note"]:
    st.markdown(f'<div class="src">{html.escape(site["footer_note"])}</div>', unsafe_allow_html=True)
