"""NASA POWER daily point connector.
Docs: https://power.larc.nasa.gov/docs/services/api/temporal/daily/
Meteorology derives from MERRA-2 reanalysis; precipitation (PRECTOTCORR) is bias-corrected with observation-based
products. Fill value is -999. NOT station observations."""
import pandas as pd

from acsis.data import http
from acsis.data.http import DataUnavailable   # re-exported
from acsis.provenance import Provenance, now_utc

URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
PARAMS = {"PRECTOTCORR": "mm/day", "T2M": "degC", "T2M_MAX": "degC", "T2M_MIN": "degC",
          "WS2M": "m/s", "RH2M": "%", "ALLSKY_SFC_SW_DWN": "MJ/m2/day"}
FILL = -999.0
TTL_DAYS = 30


def fetch_daily(lat: float, lon: float, start: str, end: str) -> tuple[pd.DataFrame, Provenance, dict]:
    """start/end as YYYYMMDD. Returns (daily DataFrame, Provenance, meta{elevation_m, lat, lon, stale})."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Latitude/longitude out of range")
    if start > end:
        raise ValueError("start must be <= end")
    q = {"parameters": ",".join(PARAMS), "community": "AG", "longitude": round(lon, 4),
         "latitude": round(lat, 4), "start": start, "end": end, "format": "JSON"}
    payload, stale = http.get_json_cached(URL, q, "power", TTL_DAYS)
    try:
        series = payload["properties"]["parameter"]
    except KeyError as e:
        raise DataUnavailable(f"Unexpected NASA POWER response structure: missing {e}")

    df = pd.DataFrame(series).apply(pd.to_numeric, errors="coerce").astype("float64")
    df = df.mask(df == FILL)                       # -999 fill value -> NaN (never pd.NA: it breaks float conversion)
    df.index = pd.to_datetime(df.index, format="%Y%m%d")
    df.index.name = "date"

    note = ""
    ru = ((payload.get("parameters") or {}).get("ALLSKY_SFC_SW_DWN") or {}).get("units", "")
    if "kw" in ru.lower():
        df["ALLSKY_SFC_SW_DWN"] *= 3.6
    elif "mj" not in ru.lower():
        note += " Solar radiation units not stated in response; MJ/m2/day assumed (AG community default)."
    try:
        elev = float(payload["geometry"]["coordinates"][2])
    except (KeyError, IndexError, TypeError, ValueError):
        raise DataUnavailable("NASA POWER response lacks elevation (needed for evapotranspiration).")
    if stale:
        note += " WARNING: network request failed; this series was served from an expired local cache."
    meta = {"elevation_m": elev, "lat": lat, "lon": lon, "stale": stale}
    prov = Provenance(
        source="NASA POWER (Prediction Of Worldwide Energy Resources)",
        product="Daily point, community AG; MERRA-2 reanalysis-based, precipitation bias-corrected",
        data_type="reanalysis",
        spatial_resolution="MERRA-2 grid, 0.5° lat × 0.625° lon (point values derived from the surrounding grid per NASA POWER documentation)",
        temporal_resolution="daily", units=PARAMS,
        url="https://power.larc.nasa.gov/docs/services/api/temporal/daily/",
        license="NASA open data; acknowledge the NASA POWER Project",
        retrieved_utc=now_utc(),
        caveats="Not station observations. Coarse cells smooth orographic rainfall. Missing values (-999) set to NaN." + note,
        citation="Data obtained from the NASA Langley Research Center (LaRC) POWER Project, funded through the NASA "
                 "Earth Science/Applied Science Program. MERRA-2: Gelaro et al. (2017), J. Climate 30, 5419–5454.")
    return df, prov, meta
