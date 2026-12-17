"""National (47-county) analysis: structured findings from the county table, and a written report generated only from those
findings. No sentence states a number that is not computed here. Statistics: UNEP aridity classes (rainfall / reference
evapotranspiration), Mann–Kendall trends with Benjamini–Hochberg false-discovery control across counties."""
import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests

from acsis.analysis import warnings as ew

ARIDITY_ORDER = ["Hyper-arid", "Arid", "Semi-arid", "Dry sub-humid", "Humid"]
_BREAKS = [(0.05, "Hyper-arid"), (0.20, "Arid"), (0.50, "Semi-arid"), (0.65, "Dry sub-humid")]
LEVELS = list(ew.LEVELS)


def aridity_class(ai: float) -> str:
    if not np.isfinite(ai):
        return "n/a"
    for hi, name in _BREAKS:
        if ai < hi:
            return name
    return "Humid"


def _plural(n: int, word: str, plural: str | None = None) -> str:
    return f"{n} {word if n == 1 else (plural or word + 's')}"


def _cnt(n: int) -> str:
    return "no counties" if n == 0 else "1 county" if n == 1 else f"{n} counties"


def _lst(df: pd.DataFrame, fmt, limit: int = 8) -> str:
    items = [f"{r.county} ({fmt(r)})" for r in df.itertuples()]
    return ", ".join(items) if len(items) <= limit else ", ".join(items[:limit]) + f" and {len(items) - limit} more"


def analyse(tbl: pd.DataFrame, b0: int, b1: int, n_total: int = 47) -> dict:
    ok = tbl[tbl["error"] == ""].copy().reset_index(drop=True)
    F = {"b0": b0, "b1": b1, "n_total": n_total, "n_ok": len(ok), "failed": list(tbl.loc[tbl["error"] != "", "county"]), "ok": ok}
    if ok.empty:
        return F
    ok["aridity_class"] = ok["aridity"].map(aridity_class)
    ok["trend_fdr"] = False
    t = ok.dropna(subset=["trend_p", "trend_mm_yr"])
    n = len(t)
    if n >= 5:
        rej = multipletests(t["trend_p"].values, alpha=0.05, method="fdr_bh")[0]
        ok.loc[t.index, "trend_fdr"] = rej
    F["trend"] = {"n": n, "expected_chance": 0.05 * n,
                  "median_decade": float(t["trend_mm_yr"].median() * 10) if n else np.nan,
                  "raw_up": ok[(ok["trend_p"] < 0.05) & (ok["trend_mm_yr"] > 0)], "raw_down": ok[(ok["trend_p"] < 0.05) & (ok["trend_mm_yr"] < 0)],
                  "fdr_up": ok[ok["trend_fdr"] & (ok["trend_mm_yr"] > 0)], "fdr_down": ok[ok["trend_fdr"] & (ok["trend_mm_yr"] < 0)]}
    F["data_end"] = ok["data_end"].max() if "data_end" in ok else ""
    F["asof_month"] = ok["asof"].mode().iloc[0] if "asof" in ok and ok["asof"].notna().any() else ""
    r = ok.sort_values("rain_mm")
    F["driest"], F["wettest"] = r.head(5), r.tail(5).iloc[::-1]
    tm = ok.sort_values("temp_c")
    F["coolest"], F["hottest"] = tm.head(5), tm.tail(5).iloc[::-1]
    F["rain_median"] = float(ok["rain_mm"].median())
    F["classes"] = {c: ok[ok["aridity_class"] == c].sort_values("aridity") for c in ARIDITY_ORDER if (ok["aridity_class"] == c).any()}
    F["wb_negative"] = int((ok["wb_mm"] < 0).sum())
    haz = {"drought": ("drought_lvl", "spi3", True), "heat": ("heat_lvl", "heat_run", False), "heavy": ("heavy_lvl", "rain3_mm", False), "dry": ("dry_lvl", "dry_run", False)}
    for k, (lc, vc, asc) in haz.items():
        if lc not in ok:
            continue
        counts = {LEVELS[i]: int((ok[lc] == i).sum()) for i in range(4)}
        F[k] = {"counts": counts, "not_assessed": int((ok[lc] < 0).sum()),
                "raised": ok[ok[lc] >= 1].sort_values(vc, ascending=asc)}
    F["spei_severe"], F["spi_severe"] = ok[ok["spei3"] <= -1.5], ok[ok["spi3"] <= -1.5]
    if "rain_diff_mm" in ok and ok["rain_diff_mm"].notna().any():
        c = ok.dropna(subset=["rain_diff_mm"]).copy()
        c["diff_pct"] = c["rain_diff_mm"] / c["rain_mm"] * 100
        F["agree"] = {"n": len(c), "median_pct": float(c["diff_pct"].median()), "big": c[c["diff_pct"].abs() > 20].sort_values("diff_pct", key=abs, ascending=False),
                      "wetter": int((c["diff_pct"] > 0).sum()), "drier": int((c["diff_pct"] < 0).sum())}
    return F


def narrative(F: dict) -> list:
    """Sections of plain sentences: [{'title': str, 'paras': [str], 'items': [str]}]. Empty if nothing was analysed."""
    if not F.get("n_ok"):
        return []
    n, b0, b1 = F["n_ok"], F["b0"], F["b1"]
    out = []
    # ---------------- summary
    p = [f"This report analyses {n} of {F['n_total']} counties for {b0} to {b1}. Climate values come from NASA POWER reanalysis at one representative "
         f"point per county, so they are regional estimates, not station measurements. Current conditions are as of {F['data_end']}."]
    if F["failed"]:
        p[0] += f" {_plural(len(F['failed']), 'county', 'counties')} could not be retrieved and {'is' if len(F['failed']) == 1 else 'are'} left out: {', '.join(F['failed'])}."
    d, w = F["driest"].iloc[0], F["wettest"].iloc[0]
    p.append(f"Mean annual rainfall ranges from {d.rain_mm:,.0f} mm in {d.county} to {w.rain_mm:,.0f} mm in {w.county}, with a county median of {F['rain_median']:,.0f} mm. "
             f"In {_plural(F['wb_negative'], 'county', 'counties')} annual rainfall is below reference evapotranspiration, so the climatic water balance is negative.")
    cl = {k: len(v) for k, v in F["classes"].items()}
    p.append("By UNEP aridity class (rainfall divided by reference evapotranspiration): " + ", ".join(f"{cl[k]} {k.lower()}" for k in ARIDITY_ORDER if k in cl) + ".")
    if "drought" in F:
        c = F["drought"]["counts"]
        raised = len(F["drought"]["raised"])
        p.append(f"For drought (SPI-3, last complete month {F['asof_month']}), " + (f"{raised} {'county is' if raised == 1 else 'counties are'} at Watch or worse: "
                 f"{c['Watch']} Watch, {c['Warning']} Warning, {c['Emergency']} Emergency." if raised else "no county is at Watch or worse."))
    tr = F["trend"]
    if tr["n"] >= 5:
        raw, fdr = len(tr["raw_up"]) + len(tr["raw_down"]), len(tr["fdr_up"]) + len(tr["fdr_down"])
        if raw == 0:
            p.append(f"No county rainfall series shows a significant trend at the 5% level; with {tr['n']} tests, about {tr['expected_chance']:.1f} would be expected by chance alone.")
        else:
            p.append(f"{raw} of {tr['n']} county rainfall series show a significant trend at the 5% level ({len(tr['raw_up'])} wetter, {len(tr['raw_down'])} drier), "
                     f"but with {tr['n']} tests about {tr['expected_chance']:.1f} would be expected by chance. After controlling the false discovery rate, "
                     + ("none remain significant." if fdr == 0 else f"{fdr} remain significant."))
    out.append({"title": "Summary", "paras": p, "items": []})
    # ---------------- current conditions
    items = []
    if "drought" in F:
        r = F["drought"]["raised"]
        items.append("Drought: " + (f"{_lst(r, lambda x: f'SPI-3 {x.spi3:.2f}')}." if len(r) else "no county at Watch or worse."))
        items.append(f"SPEI-3, which adds evaporative demand, is at or below −1.5 in {_cnt(len(F['spei_severe']))}; SPI-3 is in {_cnt(len(F['spi_severe']))}.")
    if "heat" in F:
        r = F["heat"]["raised"]
        items.append("Heat (consecutive days above the county's own 95th percentile of Tmax): " + (f"{_lst(r, lambda x: f'{x.heat_run:.0f} days')}." if len(r) else "no county at Watch or worse."))
    if "heavy" in F:
        r = F["heavy"]["raised"]
        items.append("Heavy rain (last 3 days against the county's baseline): " + (f"{_lst(r, lambda x: f'{x.rain3_mm:.0f} mm')}." if len(r) else "no county at Watch or worse."))
    if "dry" in F:
        r = F["dry"]["raised"]
        items.append(f"Dry spell (assessed only in a county's rainy season; {_cnt(F['dry']['not_assessed'])} in a climatologically dry period): "
                     + (f"{_lst(r, lambda x: f'{x.dry_run:.0f} days')}." if len(r) else "none at Watch or worse."))
    out.append({"title": "Current conditions", "paras": ["Levels compare recent reanalysis with each county's own baseline climatology. They are monitoring, not forecasts."], "items": items})
    # ---------------- regimes
    items = [f"Wettest: {_lst(F['wettest'], lambda x: f'{x.rain_mm:,.0f} mm')}.", f"Driest: {_lst(F['driest'], lambda x: f'{x.rain_mm:,.0f} mm')}.",
             f"Warmest: {_lst(F['hottest'], lambda x: f'{x.temp_c:.1f} °C')}.", f"Coolest: {_lst(F['coolest'], lambda x: f'{x.temp_c:.1f} °C')}."]
    items += [f"{k}: {_lst(v, lambda x: f'{x.aridity:.2f}', 12)}." for k, v in F["classes"].items()]
    out.append({"title": "Climate regimes", "paras": [], "items": items})
    # ---------------- trends
    items = []
    if tr["n"] >= 5:
        items.append(f"Median county rainfall trend: {tr['median_decade']:+.0f} mm per decade.")
        for lab, df in (("Wetter after false-discovery control", tr["fdr_up"]), ("Drier after false-discovery control", tr["fdr_down"]),
                        ("Significant before correction only (wetter)", tr["raw_up"][~tr["raw_up"]["trend_fdr"]]), ("Significant before correction only (drier)", tr["raw_down"][~tr["raw_down"]["trend_fdr"]])):
            if len(df):
                items.append(f"{lab}: {_lst(df, lambda x: f'{x.trend_mm_yr * 10:+.0f} mm per decade')}.")
    out.append({"title": "Rainfall trends", "paras": ["Mann–Kendall tests on annual rainfall with Sen's slope. Reanalysis trends can reflect changes in the observing system, so treat them as indicative."], "items": items})
    # ---------------- agreement
    if "agree" in F:
        a = F["agree"]
        items = [f"ERA5 minus NASA POWER mean annual rainfall: median {a['median_pct']:+.0f}% across {a['n']} counties ({a['wetter']} counties wetter in ERA5, {a['drier']} drier)."]
        if len(a["big"]):
            items.append(f"Counties where the two differ by more than 20%: {_lst(a['big'], lambda x: f'{x.diff_pct:+.0f}%')}.")
        else:
            items.append("No county differs by more than 20%.")
        out.append({"title": "Where the sources disagree", "paras": ["Disagreement between two reanalyses shows uncertainty, not error against truth. Station data would be needed to judge which is closer."], "items": items})
    else:
        out.append({"title": "Where the sources disagree", "paras": ["The ERA5 comparison has not been computed. Use Add ERA5 comparison on the Map tab or in this section to include it."], "items": []})
    # ---------------- method
    out.append({"title": "Method and limits", "paras": [
        "Drought: SPI-3 (McKee et al. 1993) with SPEI-3 (Vicente-Serrano et al. 2010) calibrated on the baseline. Evapotranspiration: FAO-56 Penman–Monteith (Allen et al. 1998). "
        "Aridity classes: UNEP; here rainfall is divided by FAO-56 reference evapotranspiration.",
        "Limits: one point per county; coarse reanalysis cells smooth mountains and lake shores; thresholds are statistical conventions, not impact-calibrated; "
        "no forecast data are used. This report does not rank counties by vulnerability, because that needs exposure and adaptive-capacity data that are not included."], "items": []})
    return out


def summary_table(ok: pd.DataFrame) -> pd.DataFrame:
    """Readable per-county table for display and export."""
    lvl = lambda s: s.map(lambda v: "Not assessed" if v < 0 else LEVELS[int(v)])
    t = pd.DataFrame({"County": ok["county"], "Rainfall (mm/yr)": ok["rain_mm"].round(0), "Temperature (°C)": ok["temp_c"].round(1),
                      "Aridity index": ok["aridity"].round(2), "Aridity class": ok["aridity"].map(aridity_class),
                      "Rain trend (mm/decade)": (ok["trend_mm_yr"] * 10).round(0), "Trend p": ok["trend_p"].round(3),
                      "SPI-3": ok["spi3"].round(2), "SPEI-3": ok["spei3"].round(2)})
    for lab, col in (("Drought", "drought_lvl"), ("Heat", "heat_lvl"), ("Heavy rain", "heavy_lvl"), ("Dry spell", "dry_lvl")):
        if col in ok:
            t[lab] = lvl(ok[col])
    return t.sort_values("County").reset_index(drop=True)
