"""Hydro-meteorological physics. FAO-56 Penman-Monteith (Allen et al., 1998, FAO Irrigation & Drainage Paper 56)
and a single-layer soil-water bucket (FAO-56 Ks formulation).

Simplifications (documented, not hidden): ea from mean RH and mean temperature; soil heat flux G = 0 (daily);
albedo 0.23 (grass reference); u2 floored at 0.5 m/s as FAO-56 recommends.
"""
import numpy as np
import pandas as pd

SIGMA = 4.903e-9   # MJ K-4 m-2 day-1
GSC = 0.0820       # MJ m-2 min-1


def es_kpa(t):
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def delta_kpa(t):
    return 4098.0 * es_kpa(t) / (t + 237.3) ** 2


def pressure_kpa(z):
    return 101.3 * ((293.0 - 0.0065 * z) / 293.0) ** 5.26


def ra_mj(lat_deg: float, doy) -> np.ndarray:
    phi = np.radians(lat_deg)
    doy = np.asarray(doy, dtype=float)
    dr = 1 + 0.033 * np.cos(2 * np.pi * doy / 365)
    dec = 0.409 * np.sin(2 * np.pi * doy / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(dec), -1, 1))
    return (24 * 60 / np.pi) * GSC * dr * (ws * np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.sin(ws))


def eto_pm(tmax, tmin, tmean, rh, u2, rs, lat: float, elev: float) -> pd.Series:
    """Daily reference evapotranspiration ET0 (mm/day). Inputs: pandas Series on a daily DatetimeIndex.
    rs in MJ m-2 day-1, u2 in m/s at 2 m, rh in %."""
    idx = tmax.index
    ra = pd.Series(ra_mj(lat, idx.day_of_year.values), index=idx)
    gamma = 0.000665 * pressure_kpa(elev)
    es = (es_kpa(tmax) + es_kpa(tmin)) / 2.0
    ea = np.clip(rh, 1, 100) / 100.0 * es_kpa(tmean)
    rso = (0.75 + 2e-5 * elev) * ra
    ratio = np.clip(rs / rso, 0.3, 1.0)
    rns = 0.77 * rs
    rnl = SIGMA * (((tmax + 273.16) ** 4 + (tmin + 273.16) ** 4) / 2.0) * (0.34 - 0.14 * np.sqrt(ea)) * (1.35 * ratio - 0.35)
    rn = rns - rnl
    u = np.maximum(u2, 0.5)
    d = delta_kpa(tmean)
    et = (0.408 * d * rn + gamma * 900.0 / (tmean + 273.0) * u * (es - ea)) / (d + gamma * (1 + 0.34 * u))
    return np.maximum(et, 0.0).rename("ET0")


def soil_water(p, eto, taw: float = 100.0, pfrac: float = 0.5) -> dict:
    """Single-layer bucket. taw = total available water (mm); pfrac = depletion fraction before stress.
    Ks = min(1, S / ((1-pfrac)*TAW)). Starts full. Excess above TAW leaves as runoff/drainage."""
    p = np.asarray(p, float); eto = np.asarray(eto, float)
    n = len(p)
    s = taw
    store, ks, aet, ro = (np.empty(n) for _ in range(4))
    ro[:] = 0.0
    for i in range(n):
        s += p[i]
        if s > taw:
            ro[i] = s - taw
            s = taw
        k = min(1.0, s / ((1 - pfrac) * taw))
        a = min(eto[i] * k, s)
        s -= a
        store[i], ks[i], aet[i] = s, k, a
    return {"store": store, "ks": ks, "aet": aet, "runoff": ro, "s0": taw}
