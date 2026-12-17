"""Early-warning (monitoring) logic. Percentile-based thresholds derived from the selected baseline climatology.

IMPORTANT: this assesses the *current state* of recent reanalysis data against baseline climatology. It is not a
forecast. Thresholds are statistical conventions, not impact-calibrated for any crop, sector or county.
"""
from dataclasses import dataclass
import numpy as np
import pandas as pd

LEVELS = ("Normal", "Watch", "Warning", "Emergency")
SPI_CUTS = (-1.0, -1.5, -2.0)        # McKee et al. (1993) classes: moderate / severe / extreme
HEAT_RUN_CUTS = (3, 5, 7)            # consecutive days above the day-of-year P95 of Tmax (heatwave convention)
RAIN_PCTS = (95, 99, 99.9)           # percentiles of baseline 3-day rainfall totals
DRY_PCTS = (90, 95, 99)              # percentiles of baseline dry-spell lengths (wet-season days only)
WET_SEASON_MM_PER_DAY = 2.0          # 31-day mean rainfall above this = rainy-season window


def doy_percentile(s: pd.Series, q: float, half: int = 7) -> pd.Series:
    doy = s.index.day_of_year.values
    vals = s.values
    out = {}
    for d in range(1, 367):
        dist = np.abs(doy - d)
        dist = np.minimum(dist, 366 - dist)
        out[d] = float(np.nanpercentile(vals[dist <= half], q))
    return pd.Series(out)


def _runs_ending_in(mask_dry: np.ndarray, wet_season_end: np.ndarray) -> list[int]:
    lens, cur = [], 0
    for i, v in enumerate(mask_dry):
        if v:
            cur += 1
        else:
            if cur and wet_season_end[i - 1]:
                lens.append(cur)
            cur = 0
    return lens


@dataclass
class Thresholds:
    heat_p95_by_doy: pd.Series
    dry_cuts: tuple
    rain3_cuts: tuple
    wet_season_by_doy: pd.Series


def build_thresholds(base: pd.DataFrame) -> Thresholds:
    p, tx = base["PRECTOTCORR"], base["T2M_MAX"]
    heat = doy_percentile(tx, 95)
    clim = p.groupby(p.index.day_of_year).mean().reindex(range(1, 367)).interpolate().bfill().ffill()
    ext = pd.concat([clim.iloc[-15:], clim, clim.iloc[:15]])
    wet = (ext.rolling(31, center=True).mean().iloc[15:-15] >= WET_SEASON_MM_PER_DAY)
    wet.index = range(1, 367)
    in_wet = wet.reindex(p.index.day_of_year).values
    runs = _runs_ending_in((p < 1).values, in_wet)
    dry = tuple(float(np.percentile(runs, q)) for q in DRY_PCTS) if len(runs) >= 30 else (np.nan,) * 3
    r3 = p.rolling(3).sum().dropna()
    r3 = r3[r3 >= 1]
    rain3 = tuple(float(np.percentile(r3, q)) for q in RAIN_PCTS)
    return Thresholds(heat, dry, rain3, wet)


def _level(value: float, cuts, ascending: bool = True) -> int:
    if value is None or not np.isfinite(value):
        return -1
    hits = [(value >= c) if ascending else (value <= c) for c in cuts]
    return int(sum(hits))


def _trailing_run(b: np.ndarray) -> int:
    n = 0
    for v in b[::-1]:
        if v:
            n += 1
        else:
            break
    return n


def assess(d: pd.DataFrame, th: Thresholds, asof: pd.Timestamp, spi3: pd.Series, spei3: pd.Series) -> dict:
    """Hazard levels as of a date (use any past date to replay historical events)."""
    w = d.loc[:asof]
    res = {}
    # Drought (SPI-3 sets the level; SPEI-3 shown as supplementary)
    s = spi3.loc[:asof].dropna()
    e = spei3.loc[:asof].dropna()
    if len(s):
        res["Drought"] = {"level": _level(s.iloc[-1], SPI_CUTS, ascending=False),
                          "value": f"SPI-3 = {s.iloc[-1]:.2f}" + (f"; SPEI-3 = {e.iloc[-1]:.2f}" if len(e) else ""),
                          "detail": f"Last complete month: {s.index[-1]:%b %Y}. Watch ≤ −1.0, Warning ≤ −1.5, Emergency ≤ −2.0.", "raw": float(s.iloc[-1])}
    else:
        res["Drought"] = {"level": -1, "value": "n/a", "detail": "Not enough history to calibrate SPI.", "raw": np.nan}
    # Heat
    thr = th.heat_p95_by_doy.reindex(w.index.day_of_year).values
    run = _trailing_run((w["T2M_MAX"].values > thr))
    res["Heat"] = {"level": _level(run, HEAT_RUN_CUTS), "value": f"{run} consecutive day(s) above P95",
                   "detail": "Tmax above the day-of-year 95th percentile. Watch ≥ 3, Warning ≥ 5, Emergency ≥ 7 days.", "raw": float(run)}
    # Heavy rain
    r3 = float(w["PRECTOTCORR"].tail(3).sum())
    c = th.rain3_cuts
    res["Heavy rain"] = {"level": _level(r3, c), "value": f"{r3:.0f} mm in last 3 days",
                         "detail": f"Watch ≥ {c[0]:.0f}, Warning ≥ {c[1]:.0f}, Emergency ≥ {c[2]:.0f} mm (baseline P95 / P99 / P99.9 of 3-day totals).", "raw": r3}
    # Dry spell
    doy = asof.day_of_year
    if not bool(th.wet_season_by_doy.get(doy, False)):
        res["Dry spell"] = {"level": -1, "value": "Not assessed",
                            "detail": "Climatologically dry period for this county; dry spells are expected.", "raw": np.nan}
    else:
        run = _trailing_run((w["PRECTOTCORR"].values < 1))
        c = th.dry_cuts
        res["Dry spell"] = {"level": _level(run, c), "value": f"{run} consecutive day(s) < 1 mm",
                            "detail": f"Rainy-season window. Watch ≥ {c[0]:.0f}, Warning ≥ {c[1]:.0f}, Emergency ≥ {c[2]:.0f} days "
                                      "(baseline P90 / P95 / P99 of wet-season dry spells).", "raw": float(run)}
    return res
