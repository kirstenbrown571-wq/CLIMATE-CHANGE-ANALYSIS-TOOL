"""ISRIC SoilGrids 2.0 point profiles via the REST API (modelled predictions at 250 m, not measurements).
Docs: https://rest.isric.org/soilgrids/v2.0/docs  Fair use: 5 calls per minute, so soil is fetched per selected county only.
Values are converted to conventional units with the d_factor returned in the response; uncertainty is the 5th to 95th percentile."""
from dataclasses import dataclass
import numpy as np
import pandas as pd

from acsis.data import http
from acsis.data.http import DataUnavailable
from acsis.provenance import Provenance, now_utc

URL = "https://rest.isric.org/soilgrids/v2.0/properties/query"
# Light query (8 properties x 5 depths x mean = 40 values, was 9 x 6 x 3 = 162): ISRIC advises specific queries because payload size drives response time.
PROPS = ["clay", "silt", "sand", "phh2o", "soc", "bdod", "wv0033", "wv1500"]
DEPTHS = ["0-5cm", "5-15cm", "15-30cm", "30-60cm", "60-100cm"]
TIMEOUT_S, RETRIES = 25, 2
SPACING_S = 12.5            # fair use: 5 calls per minute
LABELS = {"clay": "Clay", "silt": "Silt", "sand": "Sand", "phh2o": "pH (water)", "soc": "Soil organic carbon",
          "bdod": "Bulk density", "cec": "Cation exchange capacity", "wv0033": "Water at field capacity (33 kPa)",
          "wv1500": "Water at wilting point (1500 kPa)"}
TTL_DAYS = 365              # soil does not change on this time scale


@dataclass
class SoilProfile:
    df: pd.DataFrame          # property, depth, top_cm, bottom_cm, mean, q05, q95 (conventional units)
    units: dict
    prov: Provenance
    meta: dict


def parse(payload: dict, lat: float, lon: float, stale: bool = False) -> SoilProfile:
    try:
        layers = payload["properties"]["layers"]
    except (KeyError, TypeError):
        raise DataUnavailable("Unexpected SoilGrids response structure.")
    rows, units = [], {}
    for lay in layers:
        d = float((lay.get("unit_measure") or {}).get("d_factor") or 1)
        units[lay["name"]] = (lay.get("unit_measure") or {}).get("target_units", "")
        for dep in lay.get("depths", []):
            v, rng = dep.get("values") or {}, dep.get("range") or {}
            g = lambda k: (np.nan if v.get(k) is None else float(v[k]) / d)
            rows.append({"property": lay["name"], "depth": dep.get("label"), "top_cm": rng.get("top_depth"),
                         "bottom_cm": rng.get("bottom_depth"), "mean": g("mean"), "q05": g("Q0.05"), "q95": g("Q0.95")})
    df = pd.DataFrame(rows)
    if df.empty or df["mean"].isna().all():
        raise DataUnavailable("SoilGrids has no soil estimate at this point (it may be open water, built-up land or rock).")
    note = " WARNING: network request failed; served from an expired local cache." if stale else ""
    prov = Provenance(
        source="ISRIC SoilGrids 2.0 (REST API)", product="Point profile: clay, silt, sand, pH, organic carbon, bulk density, CEC, water retention",
        data_type="modelled prediction (machine learning, not measurements)", spatial_resolution="250 m",
        temporal_resolution="static (soil does not vary by date here)", units=units, url="https://rest.isric.org/soilgrids/v2.0/docs",
        license="CC BY 4.0 per ISRIC data policy (check https://www.isric.org/about/data-policy)", retrieved_utc=now_utc(),
        caveats="Predictions with stated uncertainty (5th to 95th percentile shown), weakest where training profiles are sparse. "
                "Values describe the 250 m cell at the query point, not the whole county." + note,
        citation="Poggio et al. (2021) SoilGrids 2.0: producing soil information for the globe with quantified spatial uncertainty. "
                 "SOIL 7, 217–240, doi:10.5194/soil-7-217-2021.")
    return SoilProfile(df, units, prov, {"lat": lat, "lon": lon, "stale": stale})


def query_params(lat: float, lon: float) -> dict:
    return {"lon": round(lon, 5), "lat": round(lat, 5), "property": PROPS, "depth": DEPTHS, "value": ["mean"]}


def precomputed_path(lat: float, lon: float):
    from acsis import config
    return config.ROOT / "data" / "soil" / f"{lat:.4f}_{lon:.4f}.json"


def is_precomputed(lat: float, lon: float) -> bool:
    return precomputed_path(lat, lon).exists()


def fetch_profile(lat: float, lon: float) -> SoilProfile:
    """Local precomputed store first (instant, no network); otherwise the SoilGrids REST API with a short timeout and few retries."""
    import json
    pp = precomputed_path(lat, lon)
    if pp.exists():
        try:
            return parse(json.loads(pp.read_text(encoding="utf-8")), lat, lon)
        except (OSError, ValueError):
            pass
    payload, stale = http.get_json_cached(URL, query_params(lat, lon), "soilgrids", TTL_DAYS, timeout=TIMEOUT_S, retries=RETRIES)
    return parse(payload, lat, lon, stale)


def prefetch(points, progress=None, spacing: float = SPACING_S, sleep=None) -> dict:
    """Store raw SoilGrids payloads locally, one call per point, respecting the fair-use limit. Resumable: stored points are skipped.
    points: iterable of (name, lat, lon). Returns {'done', 'skipped', 'failed': [(name, message)]}."""
    import json
    import time
    sleep = sleep or time.sleep
    pts = list(points)
    out = {"done": 0, "skipped": 0, "failed": []}
    for n, (name, lat, lon) in enumerate(pts, 1):
        pp = precomputed_path(lat, lon)
        if pp.exists():
            out["skipped"] += 1
        else:
            try:
                payload, _ = http.get_json_cached(URL, query_params(lat, lon), "soilgrids", TTL_DAYS, timeout=TIMEOUT_S * 2, retries=RETRIES)
                parse(payload, lat, lon)                                   # refuse to store anything that does not parse
                pp.parent.mkdir(parents=True, exist_ok=True)
                pp.write_text(json.dumps(payload), encoding="utf-8")
                out["done"] += 1
            except Exception as e:                                          # noqa: BLE001  report and continue
                out["failed"].append((name, (str(e) or type(e).__name__)[:120]))
            if n < len(pts):
                sleep(spacing)
        if progress:
            progress(n, len(pts), name)
    return out


def awc_mm(p: SoilProfile, max_depth_cm: float = 100.0) -> float | None:
    """Plant-available water capacity to max_depth_cm: sum over layers of (field capacity - wilting point) x thickness.
    Uses mean values; coarse fragments are not subtracted. Returns None unless both water layers are present and in vol%."""
    u = lambda k: p.units.get(k, "").replace("³", "3")
    if not ("cm3/cm3" in u("wv0033") and "cm3/cm3" in u("wv1500")):
        return None
    fc = p.df[p.df.property == "wv0033"].set_index("depth")
    wp = p.df[p.df.property == "wv1500"].set_index("depth")
    total = 0.0
    for dep in fc.index:
        top, bot = fc.loc[dep, "top_cm"], fc.loc[dep, "bottom_cm"]
        if dep not in wp.index or top is None or bot is None or top >= max_depth_cm:
            continue
        bot = min(float(bot), max_depth_cm)
        diff = fc.loc[dep, "mean"] - wp.loc[dep, "mean"]
        if not np.isfinite(diff):
            return None
        total += max(diff, 0.0) / 100.0 * (bot - float(top)) * 10.0
    return total if total > 0 else None
