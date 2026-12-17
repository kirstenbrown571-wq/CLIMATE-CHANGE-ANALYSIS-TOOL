"""Standard daily variables and the container every source (API or manual) is converted into."""
from dataclasses import dataclass, field
import pandas as pd

from acsis.provenance import Provenance

STANDARD = {
    "PRECTOTCORR": ("Rainfall", "mm/day"),
    "T2M": ("Mean temperature", "°C"),
    "T2M_MAX": ("Maximum temperature", "°C"),
    "T2M_MIN": ("Minimum temperature", "°C"),
    "WS2M": ("Wind speed at 2 m", "m/s"),
    "RH2M": ("Relative humidity", "%"),
    "ALLSKY_SFC_SW_DWN": ("Solar radiation", "MJ/m²/day"),
}


@dataclass
class SourceData:
    id: str
    label: str
    kind: str                 # reanalysis | observation (user-supplied) | merged (derived)
    df: pd.DataFrame          # daily index named 'date'; columns subset of STANDARD
    prov: Provenance
    meta: dict
    notes: list = field(default_factory=list)

    def coverage(self) -> pd.DataFrame:
        rows = []
        for v, (lab, unit) in STANDARD.items():
            if v in self.df and self.df[v].notna().any():
                s = self.df[v].dropna()
                rows.append({"Variable": lab, "Units": unit, "First": s.index[0].date(), "Last": s.index[-1].date(),
                             "Valid days": len(s),
                             "Completeness (%)": round(100 * len(s) / ((s.index[-1] - s.index[0]).days + 1), 1)})
        return pd.DataFrame(rows)
