"""Administrator-managed weather stations. Data are validated by acsis.data.manual before saving, then stored as a cleaned daily CSV plus a
metadata file. Active stations appear automatically as sources in the public app (within 50 km of a county's query point)."""
import io
import json
import re
from datetime import datetime, timezone

import pandas as pd

from acsis.cms import store
from acsis.data.standard import SourceData, STANDARD
from acsis.provenance import Provenance

KIND = "observation (administrator-supplied)"
_cache: dict = {}


def station_id(name: str) -> str:
    return "station-" + (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "unnamed")


def _paths(sid: str):
    if not re.fullmatch(r"station-[a-z0-9\-]{1,40}", sid):
        raise ValueError("Invalid station id.")
    d = store.content_dir() / "stations"
    return d / f"{sid}.json", d / f"{sid}.csv"


def save_station(sd: SourceData, report: list, *, licence: str, owner: str, notes: str = "", who: str = "admin") -> str:
    """sd comes from manual.parse_station (validated). Re-saving a station with the same name replaces it."""
    sid = station_id(sd.meta["station"])
    mp, cp = _paths(sid)
    df = sd.df.dropna(how="all")
    meta = {"id": sid, "name": sd.meta["station"], "lat": sd.meta["lat"], "lon": sd.meta["lon"], "elevation_m": sd.meta.get("elevation_m"),
            "licence": licence.strip()[:120], "owner": owner.strip()[:120], "notes": notes.strip()[:400], "status": "active", "report": report,
            "variables": [c for c in df.columns], "first": str(df.index.min().date()), "last": str(df.index.max().date()), "n_days": int(df.notna().any(axis=1).sum()),
            "updated": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if mp.exists():
        meta["status"] = json.loads(mp.read_text(encoding="utf-8")).get("status", "active")
    df.to_csv(cp, index_label="date")
    mp.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    store.audit("saved station", f"{meta['name']} ({meta['n_days']} days)", who)
    return sid


def list_stations(include_hidden: bool = True) -> list:
    out = []
    for p in sorted((store.content_dir() / "stations").glob("station-*.json")):
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if include_hidden or m.get("status") == "active":
            out.append(m)
    return out


def load_station(sid: str) -> SourceData:
    mp, cp = _paths(sid)
    key = (sid, mp.stat().st_mtime_ns, cp.stat().st_mtime_ns)
    if key in _cache:
        return _cache[key]
    m = json.loads(mp.read_text(encoding="utf-8"))
    df = pd.read_csv(cp, index_col="date", parse_dates=True)
    df = df[[c for c in df.columns if c in STANDARD]].astype("float64")
    prov = Provenance(source=f"Station: {m['name']} (provided by the administrator)", product="Station observations, daily, validated on upload", data_type=KIND,
                      spatial_resolution="point (station)", temporal_resolution="daily", units={v: STANDARD[v][1] for v in df.columns}, url="",
                      license=m.get("licence") or "Provided by the data owner", retrieved_utc=m["updated"],
                      caveats="Range and consistency checks only; the provider's own quality control is not verified here. " + (m.get("notes") or ""),
                      citation=f"{m['name']}" + (f", {m['owner']}" if m.get("owner") else "") + " (station record)")
    sd = SourceData(sid, f"Station: {m['name']}", KIND, df, prov, {"elevation_m": m.get("elevation_m"), "lat": m["lat"], "lon": m["lon"], "station": m["name"]})
    _cache.clear()
    _cache[key] = sd
    return sd


def load_active() -> dict:
    out = {}
    for m in list_stations(include_hidden=False):
        try:
            out[m["id"]] = load_station(m["id"])
        except (OSError, ValueError, KeyError):
            continue
    return out


def set_status(sid: str, active: bool, who: str = "admin") -> None:
    mp, _ = _paths(sid)
    m = json.loads(mp.read_text(encoding="utf-8"))
    m["status"] = "active" if active else "hidden"
    mp.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    store.audit(f"station {'shown' if active else 'hidden'}", m["name"], who)


def delete(sid: str, who: str = "admin") -> None:
    mp, cp = _paths(sid)
    name = json.loads(mp.read_text(encoding="utf-8")).get("name", sid) if mp.exists() else sid
    mp.unlink(missing_ok=True)
    cp.unlink(missing_ok=True)
    store.audit("deleted station", name, who)


def export_csv(sid: str) -> bytes:
    return _paths(sid)[1].read_bytes()
