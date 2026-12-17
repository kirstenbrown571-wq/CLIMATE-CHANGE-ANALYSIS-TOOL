"""Site screening for companies: validate a list of sites, summarise climate hazards per site, and write a plain-language report.
No proprietary 'risk score' is invented: sites are ranked by the number of active alerts, then by current drought index, and the report says so."""
import re

import numpy as np
import pandas as pd

from acsis.analysis import national as nat

MAX_SITES = 100
ALIASES = {"name": ("name", "site", "site_name", "location", "facility", "farm"), "lat": ("lat", "latitude", "y"), "lon": ("lon", "lng", "long", "longitude", "x"),
           "group": ("group", "region", "portfolio", "type", "category")}
TEMPLATE = "name,lat,lon,group\nNairobi office,-1.2864,36.8172,Offices\nKisumu depot,-0.0917,34.7680,Depots\nEldoret farm,0.5143,35.2698,Farms\n"
EXAMPLE = pd.DataFrame({"name": ["Nairobi", "Mombasa", "Kisumu", "Nakuru", "Eldoret", "Kampala", "Dar es Salaam"],
                        "lat": [-1.2864, -4.0435, -0.0917, -0.3031, 0.5143, 0.3476, -6.7924], "lon": [36.8172, 39.6682, 34.7680, 36.0800, 35.2698, 32.5825, 39.2083],
                        "group": ["Example"] * 7})


def parse_sites(raw: pd.DataFrame) -> tuple[pd.DataFrame, list]:
    """Returns (valid sites, report of everything that was dropped or changed). Raises ValueError if nothing usable remains."""
    cols = {c: re.sub(r"\s+", "_", str(c).strip().lower()) for c in raw.columns}
    pick = {k: next((c for c, n in cols.items() if n in al), None) for k, al in ALIASES.items()}
    if not (pick["lat"] and pick["lon"]):
        raise ValueError("The file needs latitude and longitude columns (for example: name, lat, lon).")
    d = pd.DataFrame({"name": raw[pick["name"]].astype(str).str.strip() if pick["name"] else [f"Site {i + 1}" for i in range(len(raw))],
                      "lat": pd.to_numeric(raw[pick["lat"]], errors="coerce"), "lon": pd.to_numeric(raw[pick["lon"]], errors="coerce"),
                      "group": raw[pick["group"]].astype(str).str.strip() if pick["group"] else ""})
    report = []
    bad = d["lat"].isna() | d["lon"].isna() | ~d["lat"].between(-90, 90) | ~d["lon"].between(-180, 180)
    if bad.any():
        report.append({"Check": "Missing or impossible coordinates", "Action": "rows dropped", "Count": int(bad.sum())})
        d = d[~bad]
    blank = d["name"].isin(["", "nan"])
    if blank.any():
        d.loc[blank, "name"] = [f"Site {i + 1}" for i in d.index[blank]]
        report.append({"Check": "Blank names", "Action": "numbered", "Count": int(blank.sum())})
    dup = d["name"].duplicated(keep=False)
    if dup.any():
        d["name"] = d["name"] + d.groupby("name").cumcount().map(lambda n: "" if n == 0 else f" ({n + 1})")
        report.append({"Check": "Repeated names", "Action": "numbered so each site is distinct", "Count": int(dup.sum())})
    if len(d) > MAX_SITES:
        report.append({"Check": f"More than {MAX_SITES} sites", "Action": f"only the first {MAX_SITES} are screened", "Count": len(d) - MAX_SITES})
        d = d.iloc[:MAX_SITES]
    if d.empty:
        raise ValueError("No valid sites were found. Check the latitude and longitude columns.")
    return d.reset_index(drop=True), report


def rank(tbl: pd.DataFrame) -> pd.DataFrame:
    """Sites with the most active alerts first (Watch or above for drought, heat, heavy rain, dry spell), then the lowest SPI-3."""
    ok = tbl[tbl["error"] == ""].copy()
    cols = [c for c in ("drought_lvl", "heat_lvl", "heavy_lvl", "dry_lvl") if c in ok]
    ok["active_alerts"] = (ok[cols] >= 1).sum(axis=1)
    return ok.sort_values(["active_alerts", "spi3"], ascending=[False, True]).reset_index(drop=True)


def narrative_sites(tbl: pd.DataFrame, b0: int, b1: int) -> list:
    F = nat.analyse(tbl, b0, b1, n_total=len(tbl))
    if not F.get("n_ok"):
        return []
    r = rank(tbl)
    n = F["n_ok"]
    plural = lambda k, w: f"{k} {w}" + ("" if k == 1 else "s")
    p1 = (f"{n} of {len(tbl)} sites were screened for {b0} to {b1} using NASA POWER reanalysis at each site's coordinates, so values describe the surrounding grid cell, not the exact "
          f"plot. Current conditions are as of {F['data_end']}." + (f" {plural(len(F['failed']), 'site')} could not be retrieved and {'is' if len(F['failed']) == 1 else 'are'} left out: {', '.join(F['failed'])}." if F["failed"] else ""))
    d, w = F["driest"].iloc[0], F["wettest"].iloc[0]
    cl = {k: len(v) for k, v in F["classes"].items()}
    p2 = (f"Mean annual rainfall ranges from {d.rain_mm:,.0f} mm at {d.county} to {w.rain_mm:,.0f} mm at {w.county}. By UNEP aridity class: " +
          ", ".join(f"{cl[k]} {k.lower()}" for k in nat.ARIDITY_ORDER if k in cl) + ".")
    top = r[r["active_alerts"] >= 1]
    p3 = (f"{plural(len(top), 'site')} currently {'has' if len(top) == 1 else 'have'} at least one alert at Watch or worse." if len(top) else "No site currently has an alert at Watch or worse.")
    items = [f"{x.county}: {int(x.active_alerts)} alert(s); drought SPI-3 {x.spi3:.2f}" for x in top.head(10).itertuples()]
    out = [{"title": "Summary", "paras": [p1, p2, p3], "items": []},
           {"title": "Sites needing attention", "paras": ["Ranked by the number of active alerts (drought, heat, heavy rain, dry spell at Watch or worse), then by the lowest SPI-3. "
                                                        "This is a transparent ordering, not a loss estimate: it does not include asset values, exposure or vulnerability."], "items": items or ["None."]}]
    for key, lab in (("drought", "Drought"), ("heat", "Heat"), ("heavy", "Heavy rain"), ("dry", "Dry spell")):
        if key in F and len(F[key]["raised"]):
            vc = {"drought": ("spi3", "SPI-3 {:.2f}"), "heat": ("heat_run", "{:.0f} days"), "heavy": ("rain3_mm", "{:.0f} mm in 3 days"), "dry": ("dry_run", "{:.0f} days")}[key]
            out[1]["items"].append(f"{lab} at Watch or worse: " + ", ".join(f"{x.county} ({vc[1].format(getattr(x, vc[0]))})" for x in F[key]["raised"].head(10).itertuples()) + ".")
    out.append({"title": "Climate regimes", "paras": [], "items": [f"{k}: {', '.join(v.county.head(15))}." for k, v in F["classes"].items()]})
    out.append({"title": "Method and limits", "paras": [
        "Drought: SPI-3 and SPEI-3 calibrated on the baseline period; evaporation: FAO-56 Penman–Monteith; alerts: percentile thresholds from each site's own baseline climate. "
        "These are monitoring indicators, not forecasts.",
        "Limits: reanalysis cells are 50 to 60 km wide and smooth mountains, coasts and lake shores; no station or forecast data are used here; thresholds are statistical conventions, "
        "not calibrated to any crop or asset."], "items": []})
    return out
