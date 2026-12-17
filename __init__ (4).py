"""Source registry. Add a connector by writing a function returning SourceData and registering it here."""
import os
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable

from acsis.data import nasa_power
from acsis.data.sources import open_meteo
from acsis.data.standard import SourceData


@dataclass(frozen=True)
class SourceSpec:
    id: str
    label: str
    kind: str
    latency_days: int
    fetch: Callable


def _power(lat, lon, start, end) -> SourceData:
    df, prov, meta = nasa_power.fetch_daily(lat, lon, start, end)
    return SourceData("nasa_power", "NASA POWER (MERRA-2)", "reanalysis", df, prov, meta)


SOURCES = {
    "nasa_power": SourceSpec("nasa_power", "NASA POWER (MERRA-2)", "reanalysis", 4, _power),
    "open_meteo_era5": SourceSpec("open_meteo_era5", "ERA5 via Open-Meteo", "reanalysis", 7, open_meteo.fetch_daily),
}


def commercial_mode() -> bool:
    return os.getenv("ACSIS_COMMERCIAL_MODE", "").strip().lower() in ("1", "true", "yes")


def available_ids() -> list:
    """Sources that may be used. In commercial mode the free Open-Meteo tier (non-commercial only) is off unless a paid key is set."""
    return [k for k in SOURCES if not (k == "open_meteo_era5" and commercial_mode() and not os.getenv("OPEN_METEO_API_KEY", "").strip())]


def fetch_source(sid: str, lat: float, lon: float, start_year: int) -> SourceData:
    if sid not in available_ids():
        raise ValueError("This source is disabled in commercial mode: the free Open-Meteo tier is for non-commercial use. Set OPEN_METEO_API_KEY to use a paid plan.")
    spec = SOURCES[sid]
    end = (date.today() - timedelta(days=spec.latency_days)).strftime("%Y%m%d")
    sd = spec.fetch(lat, lon, f"{start_year}0101", end)
    last = sd.df.dropna(how="all").index.max()
    return sd if last is None else SourceData(sd.id, sd.label, sd.kind, sd.df.loc[:last], sd.prov, sd.meta, sd.notes)
