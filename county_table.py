"""County-level layers for the map. NASA POWER gives all indicators; ERA5 (Open-Meteo) adds a source-agreement layer.
One representative point per county (inside the polygon). Results are cached on disk; failures are recorded, not filled."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import numpy as np
import pandas as pd

from acsis import config
from acsis.analysis import scenarios as scn, trends, warnings as ew
from acsis.data import geo
from acsis.data.http import DataUnavailable
from acsis.data.sources import fetch_source


def annual_means(df: pd.DataFrame, b0: int, b1: int) -> tuple[pd.Series, pd.Series]:
    """Annual rainfall and mean temperature over baseline years with >= 365 valid rainfall days."""
    d = df.loc[f"{b0}-01-01":f"{b1}-12-31"]
    ok = [y for y, g in d.groupby(d.index.year) if g["PRECTOTCORR"].notna().sum() >= 365]
    d = d[d.index.year.isin(ok)]
    return d["PRECTOTCORR"].groupby(d.index.year).sum(), d["T2M"].groupby(d.index.year).mean()


def power_summary(lat: float, lon: float, b0: int, b1: int) -> dict:
    sd = fetch_source("nasa_power", lat, lon, b0)
    raw, elev = sd.df, sd.meta["elevation_m"]
    base = scn.prepare(raw).loc[f"{b0}-01-01":f"{b1}-12-31"]
    if base.index.year.nunique() < 20:
        raise DataUnavailable("fewer than 20 complete baseline years")
    rain, temp = annual_means(raw, b0, b1)
    eto = scn.eto(base, lat, elev)
    et_y = eto.groupby(base.index.year).sum()
    mk = trends.mann_kendall(rain)
    valid = raw[scn.REQUIRED].interpolate(limit=3, limit_area="inside").dropna()
    rm = trends.monthly_totals(valid["PRECTOTCORR"])
    bal = rm - trends.monthly_totals(scn.eto(valid, lat, elev))
    s3_full, e3_full = trends.spi(rm, 3, ref=(b0, b1)), trends.spei(bal, 3, ref=(b0, b1))
    s3, e3 = s3_full.dropna(), e3_full.dropna()
    res = ew.assess(valid, ew.build_thresholds(base), valid.index[-1], s3_full, e3_full)
    return {"rain_mm": rain.mean(), "temp_c": temp.mean(), "eto_mm": et_y.mean(),
            "aridity": rain.mean() / et_y.mean(), "wb_mm": rain.mean() - et_y.mean(),
            "trend_mm_yr": mk.get("sen_slope_per_year", np.nan), "trend_p": mk.get("p", np.nan),
            "spi3": s3.iloc[-1] if len(s3) else np.nan, "spei3": e3.iloc[-1] if len(e3) else np.nan,
            "asof": s3.index[-1].strftime("%Y-%m") if len(s3) else "", "data_end": valid.index[-1].strftime("%Y-%m-%d"),
            "drought_lvl": res["Drought"]["level"], "heat_lvl": res["Heat"]["level"], "heavy_lvl": res["Heavy rain"]["level"],
            "dry_lvl": res["Dry spell"]["level"], "heat_run": res["Heat"]["raw"], "rain3_mm": res["Heavy rain"]["raw"], "dry_run": res["Dry spell"]["raw"]}


def era5_means(lat: float, lon: float, b0: int, b1: int) -> dict:
    sd = fetch_source("open_meteo_era5", lat, lon, b0)
    rain, temp = annual_means(sd.df, b0, b1)
    return {"era5_rain_mm": rain.mean(), "era5_temp_c": temp.mean()}


def build_points(points, b0: int, b1: int, workers: int = 3, progress=None) -> pd.DataFrame:
    """NASA POWER summary for any list of (name, lat, lon), anywhere in the world. One row per point; 'error' is non-empty where retrieval failed."""
    pts = list(points)
    rows = [None] * len(pts)

    def work(i):
        name, la, lo = pts[i]
        try:
            return {"county": name, "lat": la, "lon": lo, **power_summary(float(la), float(lo), b0, b1), "error": ""}
        except Exception as e:           # noqa: BLE001  record and continue; never fill
            return {"county": name, "lat": la, "lon": lo, "error": f"{type(e).__name__}: {e}"[:160]}

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for n, res in enumerate(ex.map(work, range(len(pts))), 1):
            rows[n - 1] = res
            if progress:
                progress(n / len(pts))
    return pd.DataFrame(rows)


def build(kind: str, b0: int, b1: int, workers: int = 3, progress=None) -> pd.DataFrame:
    """kind: 'power' or 'era5'. Returns one row per Kenyan county; column 'error' is non-empty where retrieval failed."""
    c = geo.counties()
    if kind == "power":
        return build_points([(r.county, float(r.lat), float(r.lon)) for r in c.itertuples()], b0, b1, workers, progress).drop(columns=["lat", "lon"])
    rows = [None] * len(c)

    def work(i):
        r = c.iloc[i]
        try:
            return {"county": r["county"], **era5_means(float(r["lat"]), float(r["lon"]), b0, b1), "error": ""}
        except Exception as e:           # noqa: BLE001
            return {"county": r["county"], "error": f"{type(e).__name__}: {e}"[:160]}

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for n, res in enumerate(ex.map(work, range(len(c))), 1):
            rows[n - 1] = res
            if progress:
                progress(n / len(c))
    return pd.DataFrame(rows)


def disk_path(kind: str, b0: int, b1: int):
    return config.cache_dir() / f"county2_{kind}_{b0}_{b1}_{date.today():%Y%m%d}.csv"
