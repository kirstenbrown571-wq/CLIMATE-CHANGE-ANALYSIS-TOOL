"""Pairwise comparison of sources on shared days. Differences between reanalyses are NOT errors against truth;
only user-supplied observations can act as a reference, and then only for the station's location."""
from itertools import combinations
import numpy as np
import pandas as pd

from acsis.data.standard import STANDARD, SourceData


def _monthly(x: pd.DataFrame, var: str) -> pd.DataFrame:
    g = x.resample("MS")
    agg = g.sum() if var == "PRECTOTCORR" else g.mean()
    return agg[g.count()["a"] >= 25]


def pair_stats(a: pd.Series, b: pd.Series, var: str) -> dict | None:
    x = pd.concat([a, b], axis=1, keys=["a", "b"], sort=True).dropna()
    if len(x) < 30:
        return None
    d = x.a - x.b
    m = _monthly(x, var)
    row = {"Overlap (days)": len(x), "Bias (A−B)": d.mean(), "MAE": d.abs().mean(), "RMSE": float(np.sqrt((d ** 2).mean())),
           "r (daily)": x.a.corr(x.b), "r (monthly)": m.a.corr(m.b) if len(m) >= 12 else np.nan,
           "Rain bias (%)": np.nan, "Wet-day agreement (%)": np.nan}
    if var == "PRECTOTCORR":
        row["Rain bias (%)"] = (x.a.sum() / x.b.sum() - 1) * 100 if x.b.sum() > 0 else np.nan
        row["Wet-day agreement (%)"] = ((x.a >= 1) == (x.b >= 1)).mean() * 100
    return row


def compare(sources: dict[str, SourceData], min_overlap: int = 365) -> pd.DataFrame:
    rows = []
    ids = sorted(sources, key=lambda s: (sources[s].kind.startswith("observation"), s))  # observations last = reference
    for var, (lab, unit) in STANDARD.items():
        have = [s for s in ids if var in sources[s].df and sources[s].df[var].notna().sum() >= min_overlap]
        for A, B in combinations(have, 2):
            st = pair_stats(sources[A].df[var], sources[B].df[var], var)
            if st and st["Overlap (days)"] >= min_overlap:
                rows.append({"Variable": lab, "Units": unit, "A": sources[A].label, "B": sources[B].label,
                         "B is station": "yes" if sources[B].kind.startswith("observation") else "no", **st})
    return pd.DataFrame(rows)


def common_index(sources: dict[str, SourceData], var: str) -> pd.DatetimeIndex:
    idx = None
    for s in sources.values():
        if var in s.df:
            v = s.df[var].dropna().index
            idx = v if idx is None else idx.intersection(v)
    return idx if idx is not None else pd.DatetimeIndex([])


def monthly_climatology(sources: dict[str, SourceData], var: str) -> pd.DataFrame:
    """Mean monthly rainfall total (or mean) per source on days valid in every source that has the variable."""
    have = {k: s for k, s in sources.items() if var in s.df and s.df[var].notna().any()}
    idx = common_index(have, var)
    if len(have) < 2 or len(idx) < 365:
        return pd.DataFrame()
    out = {}
    for k, s in have.items():
        x = s.df.loc[idx, var]
        g = x.resample("MS")
        m = (g.sum() if var == "PRECTOTCORR" else g.mean())[g.count() >= 25]
        out[s.label] = m.groupby(m.index.month).mean()
    return pd.DataFrame(out)
