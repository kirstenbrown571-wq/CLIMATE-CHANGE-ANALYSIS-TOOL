"""Walter–Lieth climate diagram inputs (Walter & Lieth, 1960): monthly rainfall against temperature at 1 °C : 2 mm;
months where rainfall exceeds 2 × temperature are humid, otherwise dry."""
import numpy as np
import pandas as pd
from scipy.interpolate import CubicSpline


def monthly_normals(d: pd.DataFrame) -> pd.DataFrame | None:
    """Mean monthly rainfall total (mm) and mean temperature (°C) by calendar month, or None if any month is unavailable."""
    g = d["PRECTOTCORR"].resample("MS").agg(["sum", "count"])
    rain = g[g["count"] >= 25]["sum"]
    temp = d["T2M"].resample("MS").mean()
    out = pd.DataFrame({"rain_mm": rain.groupby(rain.index.month).mean(), "temp_c": temp.groupby(temp.index.month).mean()}).reindex(range(1, 13))
    return None if out.isna().any().any() else out


def humid_mask(n: pd.DataFrame) -> pd.Series:
    return n["rain_mm"] > 2.0 * n["temp_c"]


def smooth_curves(n: pd.DataFrame, per_month: int = 12):
    """Periodic cubic spline through the 12 monthly values; rainfall clipped at zero."""
    x = np.arange(1, 14)
    xs = np.linspace(0.5, 12.5, 12 * per_month + 1)
    out = []
    for col in ("rain_mm", "temp_c"):
        y = np.r_[n[col].values, n[col].values[0]]
        out.append(CubicSpline(x, y, bc_type="periodic")(xs))
    rain, temp = out
    return xs, np.clip(rain, 0, None), temp


def sen_line(series: pd.Series) -> tuple[float, float]:
    """Sen's slope per year and intercept for plotting a trend line."""
    x, y = series.index.values.astype(float), series.values.astype(float)
    slopes = [(y[j] - y[i]) / (x[j] - x[i]) for i in range(len(x)) for j in range(i + 1, len(x))]
    s = float(np.median(slopes))
    return s, float(np.median(y - s * x))
