"""Merging sources into one analysis dataset. Every merged value keeps a record of where it came from.
Methods: priority (gap-fill), mean (ensemble of included sources), bias_adjusted (adjust to a reference station,
monthly factors/offsets estimated on overlap, then gap-fill). The output is DERIVED data, not an observation."""
from dataclasses import dataclass, field
import numpy as np
import pandas as pd

from acsis.data.standard import STANDARD, SourceData

METHODS = {
    "priority": "Priority gap-fill: take the highest-priority source that has a value",
    "mean": "Ensemble mean of all included sources that have a value",
    "bias_adjusted": "Bias-adjust other sources to a reference station (monthly), then gap-fill",
}
RATIO_VARS = {"PRECTOTCORR", "ALLSKY_SFC_SW_DWN", "WS2M"}


@dataclass
class MergeResult:
    df: pd.DataFrame
    source_map: pd.DataFrame
    method: str
    priority: list
    log: list = field(default_factory=list)
    adjustments: pd.DataFrame = field(default_factory=pd.DataFrame)

    def shares(self, sources: dict) -> pd.DataFrame:
        rows = {}
        for v in self.df.columns:
            m = self.source_map[v][self.df[v].notna()]
            if len(m):
                rows[STANDARD[v][0]] = (m.value_counts(normalize=True) * 100).round(1)
        return pd.DataFrame(rows).fillna(0).T

    def contributing(self) -> set:
        ids = set()
        for lab in pd.unique(self.source_map.values.ravel()):
            if isinstance(lab, str) and lab:
                ids.update(p.split(" (")[0] for p in lab.replace("mean:", "").split("+"))
        return ids


def _adjust(ref: pd.Series, src: pd.Series, var: str, min_days: int = 20):
    """Returns (adjusted series, per-month table) using monthly ratio or offset from overlapping days."""
    x = pd.concat([ref, src], axis=1, keys=["r", "s"], sort=True).dropna()
    adj, rows = src.copy(), []
    for m in range(1, 13):
        xm = x[x.index.month == m]
        if len(xm) < min_days:
            rows.append((m, np.nan, len(xm)))
            continue
        if var in RATIO_VARS:
            k = xm.r.sum() / xm.s.sum() if xm.s.sum() > 0 else np.nan
            k = float(np.clip(k, 0.2, 5.0)) if np.isfinite(k) else np.nan
            if np.isfinite(k):
                adj[adj.index.month == m] = src[src.index.month == m] * k
        else:
            k = float((xm.r - xm.s).mean())
            adj[adj.index.month == m] = src[src.index.month == m] + k
        rows.append((m, k, len(xm)))
    if var == "PRECTOTCORR":
        adj = adj.clip(lower=0)
    if var == "RH2M":
        adj = adj.clip(0, 100)
    return adj, rows


def merge_sources(sources: dict[str, SourceData], method: str, priority: list, reference: str | None = None,
                  min_overlap: int = 365) -> MergeResult:
    priority = [p for p in priority if p in sources]
    if not priority:
        raise ValueError("Select at least one source to merge.")
    if method == "bias_adjusted" and reference not in priority:
        raise ValueError("Choose a reference source that is among the merged sources.")
    idx = sorted(set().union(*[sources[p].df.index for p in priority]))
    idx = pd.DatetimeIndex(pd.date_range(idx[0], idx[-1], freq="D"), name="date")
    cols = [v for v in STANDARD if any(v in sources[p].df for p in priority)]
    out, smap, log, adj_rows = {}, {}, [], []
    for v in cols:
        avail = {p: sources[p].df[v].reindex(idx) for p in priority if v in sources[p].df and sources[p].df[v].notna().any()}
        val = pd.Series(np.nan, index=idx)
        lab = pd.Series("", index=idx, dtype=object)
        if method == "mean":
            M = pd.DataFrame(avail)
            val = M.mean(axis=1, skipna=True)
            present = M.notna()
            names = {c: c for c in M}
            lab = present.apply(lambda r: "mean:" + "+".join(c for c in M if r[c]) if r.any() else "", axis=1)
            if len(avail) < 2:
                log.append(f"{STANDARD[v][0]}: only one source available; value taken as is.")
        else:
            order = list(avail)
            use = dict(avail)
            names = {p: p for p in order}
            if method == "bias_adjusted":
                ref = reference
                order = ([ref] if ref in avail else []) + [p for p in order if p != ref]
                for p in list(order):
                    if p == ref or ref not in avail:
                        continue
                    if pd.concat([avail[ref], avail[p]], axis=1, sort=True).dropna().shape[0] < min_overlap:
                        log.append(f"{STANDARD[v][0]}: {sources[p].label} has < {min_overlap} overlapping days with the reference; not used.")
                        order.remove(p)
                        continue
                    use[p], rows = _adjust(avail[ref], avail[p], v)
                    names[p] = f"{p} (bias-adjusted to {ref})"
                    adj_rows += [{"Variable": STANDARD[v][0], "Source": sources[p].label, "Month": m,
                                  "Adjustment": k, "Type": "ratio" if v in RATIO_VARS else "offset", "Overlap days": n}
                                 for m, k, n in rows]
                    if any(np.isnan(k) for _, k, _ in rows):
                        log.append(f"{STANDARD[v][0]}: {sources[p].label} left unadjusted in months with < 20 overlapping days.")
            for p in order:
                s = use[p]
                m = val.isna() & s.notna()
                val[m] = s[m]
                lab[m] = names[p]
        out[v], smap[v] = val, lab
    df = pd.DataFrame(out)
    df.attrs["method"] = method
    return MergeResult(df, pd.DataFrame(smap), method, priority, log, pd.DataFrame(adj_rows))
