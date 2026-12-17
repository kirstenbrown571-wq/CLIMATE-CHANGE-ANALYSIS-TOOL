"""Manual (user-supplied) station data: parsing, unit conversion and validation.
Nothing is repaired silently: implausible values become NaN and every action is reported."""
import math
import re

import numpy as np
import pandas as pd

from acsis.data.standard import SourceData, STANDARD
from acsis.provenance import Provenance, now_utc


class ManualDataError(ValueError):
    pass


_ident = lambda s: s
UNITS = {
    "PRECTOTCORR": {"mm/day": _ident, "inch/day": lambda s: s * 25.4},
    "T2M": {"°C": _ident, "°F": lambda s: (s - 32) * 5 / 9, "K": lambda s: s - 273.15},
    "WS2M": {"m/s": _ident, "km/h": lambda s: s / 3.6, "knots": lambda s: s * 0.514444, "mph": lambda s: s * 0.44704},
    "RH2M": {"%": _ident},
    "ALLSKY_SFC_SW_DWN": {"MJ/m²/day": _ident, "kWh/m²/day": lambda s: s * 3.6, "W/m² (daily mean)": lambda s: s * 0.0864},
}
UNITS["T2M_MAX"] = UNITS["T2M_MIN"] = UNITS["T2M"]
LIMITS = {"PRECTOTCORR": (0, 1000), "T2M": (-90, 60), "T2M_MAX": (-90, 60), "T2M_MIN": (-90, 60),
          "WS2M": (0, 100), "RH2M": (0, 100), "ALLSKY_SFC_SW_DWN": (0, 45)}
HINTS = {"PRECTOTCORR": ("rain", "precip", "prcp", "ppt"), "T2M_MAX": ("tmax", "temp_max", "maxtemp", "max_temp"),
         "T2M_MIN": ("tmin", "temp_min", "mintemp", "min_temp"), "T2M": ("tmean", "tavg", "temp_mean", "temperature", "temp"),
         "WS2M": ("wind",), "RH2M": ("rh", "humid"), "ALLSKY_SFC_SW_DWN": ("rad", "solar", "srad")}
TEMPLATE = "date,rain_mm,tmax_c,tmin_c\n2020-01-01,0.0,27.5,14.2\n2020-01-02,3.4,25.1,15.0\n"


def unit_choices(var: str) -> list:
    return list(UNITS[var])


def guess_columns(cols) -> dict:
    out = {}
    for var in ("T2M_MAX", "T2M_MIN", "PRECTOTCORR", "T2M", "WS2M", "RH2M", "ALLSKY_SFC_SW_DWN"):
        for c in cols:
            if c not in out.values() and any(h in str(c).lower() for h in HINTS[var]):
                out[var] = c
                break
    return out


def distance_km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def parse_station(raw: pd.DataFrame, date_col: str, colmap: dict, units: dict, *, name: str, lat: float, lon: float,
                  elevation_m: float | None = None, wind_height_m: float = 2.0, dayfirst: bool = False,
                  derive_tmean: bool = False, notes: str = "") -> tuple[SourceData, list]:
    """colmap: standard variable -> user's column; units: standard variable -> unit label from UNITS."""
    report, name = [], name.strip()
    if not name:
        raise ManualDataError("Station name is required.")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ManualDataError("Station latitude/longitude out of range.")
    if date_col not in raw.columns:
        raise ManualDataError(f"Date column '{date_col}' not found.")
    if not colmap:
        raise ManualDataError("Map at least one data column.")
    dates = pd.to_datetime(raw[date_col], errors="coerce", dayfirst=dayfirst)
    bad = int(dates.isna().sum())
    if bad == len(raw):
        raise ManualDataError("No dates could be parsed. Use YYYY-MM-DD or tick 'day first'.")
    if bad:
        report.append({"Check": "Unparseable dates", "Action": "rows dropped", "Count": bad})
    dup = dates[dates.notna() & dates.duplicated(keep=False)]
    if len(dup):
        raise ManualDataError(f"Duplicate dates (e.g. {dup.iloc[0]:%Y-%m-%d}); resolve them before upload. "
                              "Duplicates are never averaged automatically.")
    out = {}
    for var, col in colmap.items():
        s0 = raw[col]
        s = pd.to_numeric(s0, errors="coerce")
        nonnum = int((s0.notna() & s.isna() & (s0.astype(str).str.strip() != "")).sum())
        if nonnum:
            report.append({"Check": f"{STANDARD[var][0]}: non-numeric entries", "Action": "set to missing", "Count": nonnum})
        sent = int(s.isin([-999, -99, -9999]).sum())
        if sent:
            report.append({"Check": f"{STANDARD[var][0]}: missing-value codes (-99/-999/-9999)", "Action": "set to missing", "Count": sent})
            s = s.where(~s.isin([-999, -99, -9999]))
        s = UNITS[var][units[var]](s)
        if var == "WS2M" and abs(wind_height_m - 2.0) > 1e-9:
            if wind_height_m <= 0.1:
                raise ManualDataError("Wind measurement height must be > 0.1 m.")
            s = s * 4.87 / math.log(67.8 * wind_height_m - 5.42)
            report.append({"Check": f"Wind adjusted from {wind_height_m:g} m to 2 m (FAO-56 log profile)", "Action": "converted", "Count": int(s.notna().sum())})
        lo, hi = LIMITS[var]
        oob = (s < lo) | (s > hi)
        if oob.any():
            report.append({"Check": f"{STANDARD[var][0]}: outside plausible range [{lo}, {hi}]", "Action": "set to missing", "Count": int(oob.sum())})
            s = s.where(~oob)
        out[var] = s.values
    df = pd.DataFrame(out, index=dates.values)[dates.notna().values] if bad else pd.DataFrame(out, index=dates.values)
    df.index = pd.DatetimeIndex(df.index, name="date")
    df = df.sort_index()
    if {"T2M_MAX", "T2M_MIN"} <= set(df):
        inv = df["T2M_MAX"] < df["T2M_MIN"]
        if inv.any():
            df.loc[inv, ["T2M_MAX", "T2M_MIN"]] = np.nan
            report.append({"Check": "Tmax < Tmin", "Action": "both set to missing", "Count": int(inv.sum())})
        if "T2M" in df:
            inc = (df["T2M"] > df["T2M_MAX"]) | (df["T2M"] < df["T2M_MIN"])
            if inc.any():
                df.loc[inc, "T2M"] = np.nan
                report.append({"Check": "Tmean outside [Tmin, Tmax]", "Action": "Tmean set to missing", "Count": int(inc.sum())})
        elif derive_tmean:
            df["T2M"] = (df["T2M_MAX"] + df["T2M_MIN"]) / 2
            report.append({"Check": "Tmean derived as (Tmax+Tmin)/2", "Action": "approximation; differs from 24-h mean", "Count": int(df["T2M"].notna().sum())})
    if int(df.notna().any(axis=1).sum()) < 30:
        raise ManualDataError("Fewer than 30 valid days after validation.")
    df = df.reindex(pd.date_range(df.index.min(), df.index.max(), freq="D", name="date"))
    sid = "manual:" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    prov = Provenance(
        source=f"User-supplied: {name}", product="Manual station data (daily)", data_type="observation (user-supplied)",
        spatial_resolution="point (station)", temporal_resolution="daily",
        units={v: STANDARD[v][1] for v in df.columns}, url="", license="Provided by user; rights remain with the data owner",
        retrieved_utc=now_utc(),
        caveats="Quality control by the data provider is not verified here; only range and consistency checks were applied. " + notes,
        citation=f"{name} (user-supplied station record)")
    meta = {"elevation_m": elevation_m, "lat": lat, "lon": lon, "station": name}
    return SourceData(sid, f"Station: {name}", "observation (user-supplied)", df, prov, meta), report
