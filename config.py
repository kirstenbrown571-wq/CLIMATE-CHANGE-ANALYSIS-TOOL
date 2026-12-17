"""Central configuration. Paths are resolved lazily so tests can redirect storage."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REF_DIR = ROOT / "data" / "reference"


def _load_dotenv() -> None:
    p = ROOT / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def data_dir() -> Path:
    d = Path(os.getenv("ACSIS_DATA_DIR", str(ROOT / "var")))
    d.mkdir(parents=True, exist_ok=True)
    return d


def db_path() -> Path:
    return data_dir() / "acsis.sqlite"


def cache_dir() -> Path:
    d = data_dir() / "http_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def contact() -> str:
    return os.getenv("ACSIS_CONTACT", "unset")


# ---- dataset identifiers (single source of truth) -------------------------
DS_ERA5 = "era5_openmeteo"          # ERA5/ERA5-Land-based reanalysis via Open-Meteo archive
DS_POWER = "nasa_power_monthly"     # NASA POWER monthly (MERRA-2 / GPM IMERG-based)
DS_SOIL = "isric_soilgrids_rest"    # ISRIC SoilGrids 2.0 REST point queries
DS_CMIP = "openmeteo_cmip6"         # CMIP6 HighResMIP via Open-Meteo Climate API
DS_ONI = "noaa_psl_oni"
DS_DMI = "noaa_psl_dmi"
SYNTHETIC_PREFIX = "TEST_"          # any dataset starting with this is synthetic test data

# ---- climatological conventions ---------------------------------------------
CLIMATE_START_YEAR = 1981
DEFAULT_BASELINE = (1991, 2020)     # WMO current standard normal
LEGACY_BASELINE = (1981, 2010)
DECADES = [(1981, 1990), (1991, 2000), (2001, 2010), (2011, 2020), (2021, 2100)]

# Kenyan seasons (Kenya Meteorological Department convention; west Kenya has a JJAS rainfall peak)
SEASONS = {"JF": [1, 2], "MAM": [3, 4, 5], "JJAS": [6, 7, 8, 9], "OND": [10, 11, 12]}

DEFAULT_POINTS_PER_COUNTY = 4
DEFAULT_POINTS_PER_COUNTRY = 9
