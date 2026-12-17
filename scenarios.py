"""What-if (sensitivity) scenarios by the delta-change method: user-specified perturbations are applied to the
historical daily series. This is NOT a climate projection or forecast. Region-specific change factors should come
from CMIP6 (planned) rather than slider values."""
from dataclasses import dataclass, replace
import numpy as np
import pandas as pd

from acsis.analysis import hydromet as hm

REQUIRED = ["PRECTOTCORR", "T2M", "T2M_MAX", "T2M_MIN", "WS2M", "RH2M", "ALLSKY_SFC_SW_DWN"]
HUMIDITY_MODES = {
    "constant_rh": "Relative humidity unchanged",
    "constant_q": "Vapour pressure unchanged (RH falls as air warms)",
}


@dataclass(frozen=True)
class Scenario:
    d_temp: float = 0.0       # degC added to Tmean, Tmax, Tmin
    rain_pct: float = 0.0     # % change applied uniformly to daily rainfall (intensity distribution unchanged)
    wind_pct: float = 0.0
    rs_pct: float = 0.0       # shortwave radiation
    d_rh_pp: float = 0.0      # extra RH change, percentage points
    humidity_mode: str = "constant_q"


def prepare(d: pd.DataFrame, required: list | None = None) -> pd.DataFrame:
    """Interpolate gaps <= 3 days; keep only complete calendar years with no missing required values."""
    req = required or REQUIRED
    d = d[req].interpolate(limit=3, limit_area="inside")
    keep = [y for y, g in d.groupby(d.index.year) if len(g) >= 365 and g.notna().all().all()]
    return d[d.index.year.isin(keep)]


def apply(d: pd.DataFrame, sc: Scenario) -> pd.DataFrame:
    o = d.copy()
    ea0 = o["RH2M"] / 100.0 * hm.es_kpa(o["T2M"])
    for c in ("T2M", "T2M_MAX", "T2M_MIN"):
        o[c] = o[c] + sc.d_temp
    o["PRECTOTCORR"] = o["PRECTOTCORR"] * (1 + sc.rain_pct / 100.0)
    o["WS2M"] = o["WS2M"] * (1 + sc.wind_pct / 100.0)
    o["ALLSKY_SFC_SW_DWN"] = o["ALLSKY_SFC_SW_DWN"] * (1 + sc.rs_pct / 100.0)
    if sc.humidity_mode == "constant_q":
        o["RH2M"] = ea0 / hm.es_kpa(o["T2M"]) * 100.0
    o["RH2M"] = np.clip(o["RH2M"] + sc.d_rh_pp, 1.0, 100.0)
    return o


def eto(d: pd.DataFrame, lat: float, elev: float) -> pd.Series:
    return hm.eto_pm(d["T2M_MAX"], d["T2M_MIN"], d["T2M"], d["RH2M"], d["WS2M"], d["ALLSKY_SFC_SW_DWN"], lat, elev)


def longest_run(b: pd.Series) -> int:
    best = cur = 0
    for v in b.values:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def baseline_thresholds(d: pd.DataFrame) -> dict:
    p = d["PRECTOTCORR"]
    return {"heat_c": round(float(np.percentile(d["T2M_MAX"], 95)), 1),
            "heavy_mm": round(float(np.percentile(p[p >= 1], 95)), 1)}


def indicators(d: pd.DataFrame, lat: float, elev: float, heat_c: float, heavy_mm: float,
               taw: float = 100.0) -> tuple[pd.DataFrame, pd.Series]:
    """Per-year indicators and the daily ET0 series."""
    e = eto(d, lat, elev)
    sw = hm.soil_water(d["PRECTOTCORR"].values, e.values, taw)
    ks = pd.Series(sw["ks"], index=d.index)
    y = d.index.year
    P = d["PRECTOTCORR"]
    out = pd.DataFrame({
        "Mean temperature (°C)": d["T2M"].groupby(y).mean(),
        f"Hot days, Tmax > {heat_c:g} °C (days/yr)": (d["T2M_MAX"] > heat_c).groupby(y).sum(),
        "Annual rainfall (mm)": P.groupby(y).sum(),
        f"Heavy-rain days, > {heavy_mm:g} mm (days/yr)": (P > heavy_mm).groupby(y).sum(),
        "Longest dry spell, < 1 mm/day (days)": (P < 1).groupby(y).apply(longest_run),
        "Mean wind speed at 2 m (m/s)": d["WS2M"].groupby(y).mean(),
        "Mean relative humidity (%)": d["RH2M"].groupby(y).mean(),
        "Reference evapotranspiration ET0 (mm/yr)": e.groupby(y).sum(),
    })
    out["Climatic water balance P − ET0 (mm/yr)"] = out["Annual rainfall (mm)"] - out["Reference evapotranspiration ET0 (mm/yr)"]
    out["Aridity index P/ET0"] = out["Annual rainfall (mm)"] / out["Reference evapotranspiration ET0 (mm/yr)"]
    out[f"Soil-water stress days, Ks < 1 (days/yr, TAW {taw:g} mm)"] = (ks < 1).groupby(y).sum()
    return out, e


def monthly_climatology(d: pd.DataFrame, e: pd.Series) -> pd.DataFrame:
    m = pd.DataFrame({"Rainfall": d["PRECTOTCORR"], "ET0": e}).resample("MS").sum()
    return m.groupby(m.index.month).mean()


def eto_sensitivity(d: pd.DataFrame, lat: float, elev: float) -> pd.DataFrame:
    """One-at-a-time % change in mean annual ET0 for standard perturbations."""
    base = eto(d, lat, elev).mean()
    cases = {
        "Temperature +1 °C (vapour pressure held)": Scenario(d_temp=1.0),
        "Temperature +1 °C (RH held)": Scenario(d_temp=1.0, humidity_mode="constant_rh"),
        "Wind speed +10 %": Scenario(wind_pct=10),
        "Solar radiation +10 %": Scenario(rs_pct=10),
        "Relative humidity −5 points": Scenario(d_rh_pp=-5, humidity_mode="constant_rh"),
    }
    rows = [(k, (eto(apply(d, s), lat, elev).mean() / base - 1) * 100) for k, s in cases.items()]
    return pd.DataFrame(rows, columns=["Perturbation", "ET0 change (%)"])
