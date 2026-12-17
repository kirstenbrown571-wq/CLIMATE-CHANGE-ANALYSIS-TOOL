"""Every dataset carries a Provenance record. Citations are shown in the dashboard and exports."""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone


@dataclass(frozen=True)
class Provenance:
    source: str
    product: str
    data_type: str          # observation (user-supplied) | reanalysis | satellite estimate | merged (derived)
    spatial_resolution: str
    temporal_resolution: str
    units: dict
    url: str
    license: str
    retrieved_utc: str
    caveats: str
    citation: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
