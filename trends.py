"""Trend and drought-index methods."""
import math

import numpy as np
import pandas as pd
import pymannkendall as mk
from scipy import stats


def monthly_totals(daily: pd.Series, min_days: int = 25) -> pd.Series:
    """Monthly sums; months with fewer than min_days valid days become NaN (no silent under-counting)."""
    g = daily.resample("MS")
    s, n = g.sum(min_count=1), g.count()
    return s.where(n >= min_days)


def mann_kendall(annual: pd.Series, alpha: float = 0.05) -> dict:
    x = annual.dropna()
    if len(x) < 10:
        return {"n": len(x), "status": "insufficient data (need >= 10 values)"}
    r = mk.original_test(x.values, alpha=alpha)
    return {"n": len(x), "trend": r.trend, "p": float(r.p), "tau": float(r.Tau),
            "sen_slope_per_year": float(r.slope), "significant": bool(r.h), "alpha": alpha}


def _cdf_gamma(cal: pd.Series, x: np.ndarray):
    q = (cal == 0).mean()
    pos = cal[cal > 0]
    if len(pos) < 10:
        return None
    a, _, b = stats.gamma.fit(pos.values, floc=0)
    return q + (1 - q) * stats.gamma.cdf(x, a, loc=0, scale=b)


def _cdf_loglogistic(cal: pd.Series, x: np.ndarray):
    """3-parameter log-logistic fitted by probability-weighted moments (Vicente-Serrano et al., 2010, J. Climate)."""
    v = np.sort(cal.values)
    n = len(v)
    F = (np.arange(1, n + 1) - 0.35) / n
    w0, w1, w2 = v.mean(), np.mean((1 - F) * v), np.mean((1 - F) ** 2 * v)
    den = 6 * w1 - w0 - 6 * w2
    if den == 0:
        return None
    beta = (2 * w1 - w0) / den
    if not np.isfinite(beta) or beta <= 1:
        return None
    g = math.gamma(1 + 1 / beta) * math.gamma(1 - 1 / beta)
    alpha = (w0 - 2 * w1) * beta / g
    if alpha <= 0:
        return None
    gam = w0 - alpha * g
    d = x - gam
    safe = np.where(d > 0, d, 1.0)
    return np.where(d > 0, 1.0 / (1.0 + (alpha / safe) ** beta), 1e-6)


def _standardise(acc: pd.Series, dist: str, ref=None, calibration: pd.Series | None = None) -> pd.Series:
    src = acc if calibration is None else calibration
    out = pd.Series(np.nan, index=acc.index)
    for m in range(1, 13):
        tgt = acc[acc.index.month == m].dropna()
        cal = src[src.index.month == m].dropna()
        if ref is not None:
            cal = cal[(cal.index.year >= ref[0]) & (cal.index.year <= ref[1])]
        if len(cal) < 20 or tgt.empty:
            continue
        F = _cdf_gamma(cal, tgt.values) if dist == "gamma" else _cdf_loglogistic(cal, tgt.values)
        if F is None:
            continue
        out.loc[tgt.index] = stats.norm.ppf(np.clip(F, 1e-6, 1 - 1e-6))
    return out


def spi(monthly: pd.Series, scale: int = 3, ref: tuple[int, int] | None = None,
        calibration: pd.Series | None = None) -> pd.Series:
    """Standardised Precipitation Index (McKee et al., 1993), gamma fit per calendar month, mixed distribution for zeros.
    ref=(first_year, last_year) selects the calibration period; `calibration` supplies a separate monthly series
    (e.g. baseline) to calibrate against, so scenario series are expressed relative to the baseline climate."""
    acc = monthly.rolling(scale, min_periods=scale).sum()
    cal = None if calibration is None else calibration.rolling(scale, min_periods=scale).sum()
    return _standardise(acc, "gamma", ref, cal).rename(f"SPI-{scale}")


def spei(balance_monthly: pd.Series, scale: int = 3, ref: tuple[int, int] | None = None,
         calibration: pd.Series | None = None) -> pd.Series:
    """Standardised Precipitation-Evapotranspiration Index (Vicente-Serrano et al., 2010) on monthly P - ET0."""
    acc = balance_monthly.rolling(scale, min_periods=scale).sum()
    cal = None if calibration is None else calibration.rolling(scale, min_periods=scale).sum()
    return _standardise(acc, "loglogistic", ref, cal).rename(f"SPEI-{scale}")
