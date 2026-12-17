"""Open-Meteo Historical Weather API (ERA5 reanalysis) daily connector.
Docs: https://open-meteo.com/en/docs/historical-weather-api  (variable names checked against published listings).
Wind and humidity are intentionally not requested: the daily archive offers 10 m maximum wind only, which is not
comparable with NASA POWER's 2 m mean wind."""
import os

import pandas as pd

from acsis.data import http
from acsis.data.http import DataUnavailable
from acsis.data.standard import SourceData
from acsis.provenance import Provenance, now_utc

URL = "https://archive-api.open-meteo.com/v1/archive"                       # free tier: non-commercial use only
COMMERCIAL_URL = "https://customer-archive-api.open-meteo.com/v1/archive"    # paid subscription host: confirm in your Open-Meteo plan documentation
TTL_DAYS = 30
DAILY = {  # api name: (standard name, expected unit family)
    "precipitation_sum": ("PRECTOTCORR", "mm"),
    "temperature_2m_mean": ("T2M", "c"),
    "temperature_2m_max": ("T2M_MAX", "c"),
    "temperature_2m_min": ("T2M_MIN", "c"),
    "shortwave_radiation_sum": ("ALLSKY_SFC_SW_DWN", "mj"),
}


def _unit_ok(u: str, fam: str) -> bool:
    n = u.lower().replace("²", "2").replace("°", "").strip()
    return {"mm": n.startswith("mm"), "c": n == "c", "mj": n.startswith("mj")}[fam]


def fetch_daily(lat: float, lon: float, start: str, end: str) -> SourceData:
    """start/end as YYYYMMDD."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Latitude/longitude out of range")
    iso = lambda s: f"{s[:4]}-{s[4:6]}-{s[6:]}"
    q = {"latitude": round(lat, 4), "longitude": round(lon, 4), "start_date": iso(start), "end_date": iso(end),
         "daily": ",".join(DAILY), "models": "era5", "timezone": "GMT"}
    key = os.getenv("OPEN_METEO_API_KEY", "").strip()
    if key:
        q["apikey"] = key
    payload, stale = http.get_json_cached(os.getenv("OPEN_METEO_BASE_URL", COMMERCIAL_URL) if key else URL, q, "openmeteo-paid" if key else "openmeteo", TTL_DAYS)
    try:
        daily, units = payload["daily"], payload["daily_units"]
        t = pd.to_datetime(daily["time"])
    except (KeyError, TypeError, ValueError) as e:
        raise DataUnavailable(f"Unexpected Open-Meteo response structure: {e}")
    cols = {}
    for api, (std, fam) in DAILY.items():
        if api not in daily:
            raise DataUnavailable(f"Open-Meteo response lacks {api}")
        if not _unit_ok(units.get(api, ""), fam):
            raise DataUnavailable(f"Unexpected unit for {api}: {units.get(api)!r}")
        cols[std] = pd.to_numeric(pd.Series(daily[api], dtype="object"), errors="coerce").values
    df = pd.DataFrame(cols, index=t)
    df.index.name = "date"
    elev = payload.get("elevation")
    meta = {"elevation_m": float(elev) if elev is not None else None, "lat": lat, "lon": lon, "stale": stale,
            "grid_lat": payload.get("latitude"), "grid_lon": payload.get("longitude")}
    note = " WARNING: network request failed; this series was served from an expired local cache." if stale else ""
    prov = Provenance(
        source="Open-Meteo Historical Weather API (ERA5 reanalysis, ECMWF/Copernicus)",
        product="Daily archive, model = era5, timezone GMT",
        data_type="reanalysis",
        spatial_resolution="ERA5 ~0.25° (about 25–30 km)",
        temporal_resolution="daily (aggregated from hourly, GMT days)",
        units={"PRECTOTCORR": "mm/day", "T2M/T2M_MAX/T2M_MIN": "degC", "ALLSKY_SFC_SW_DWN": "MJ/m2/day"},
        url="https://open-meteo.com/en/docs/historical-weather-api",
        license="Open-Meteo data CC BY 4.0 (free API for non-commercial use); contains modified Copernicus Climate Change Service information",
        retrieved_utc=now_utc(),
        caveats="Not station observations. ERA5 rainfall is model-derived and tends to produce too many light-rain days; "
                "latency about 5 days. Daily boundaries are GMT days, which may differ from other products." + note,
        citation="Zippenfenig (2023) Open-Meteo.com Weather API, doi:10.5281/zenodo.7970649. ERA5: Hersbach et al. (2020) "
                 "Q. J. R. Meteorol. Soc. 146, 1999–2049, doi:10.1002/qj.3803.")
    return SourceData("open_meteo_era5", "ERA5 via Open-Meteo", "reanalysis", df, prov, meta)
