"""Facts and slides shown on the loading screen. A 'Climate fact' must name its source, because credibility is the point of showing it.
A photo must have alt text and a credit, because screen-reader users and photographers both depend on them."""
import re
import uuid
from datetime import date

from acsis.cms import assets, store
from acsis.ui import climate_facts, illustrations

KINDS = ("Climate fact", "Practical advice", "Did you know")
LIMITS = {"title": 90, "body": 600, "advice": 300, "source": 200}


def defaults() -> list:
    out = []
    for i, s in enumerate(climate_facts.SLIDES):
        out.append({"id": f"default-{i + 1}", "enabled": True, "kind": s["kind"], "title": s["title"], "body": s["body"], "advice": s["advice"], "source": s["source"],
                    "source_url": "", "verified_on": "2026-11-08", "visual": {"type": "illustration", "key": s["art"]}})
    return out


def _clean(v, n) -> str:
    return re.sub(r"[\x00-\x1f<>]", " ", str(v or "")).strip()[:n]


def validate(s: dict) -> tuple[dict, list]:
    errs, v = [], dict(s)
    v["id"] = re.sub(r"[^a-z0-9\-]", "", str(s.get("id") or uuid.uuid4().hex[:10]).lower()) or uuid.uuid4().hex[:10]
    v["enabled"] = bool(s.get("enabled", True))
    v["kind"] = s.get("kind") if s.get("kind") in KINDS else "Climate fact"
    for k, n in LIMITS.items():
        v[k] = _clean(s.get(k), n)
    v["source_url"] = assets.safe_url(s.get("source_url", ""))
    v["verified_on"] = _clean(s.get("verified_on"), 10)
    if not v["title"]:
        errs.append("Title is required.")
    if not v["body"]:
        errs.append("Text is required.")
    if v["kind"] == "Climate fact" and not v["source"]:
        errs.append("A climate fact needs a source (for example 'IPCC AR6 WGI, SPM A.1.2'). Use 'Practical advice' for guidance without a source.")
    if v["verified_on"] and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v["verified_on"]):
        errs.append("Verified-on date must look like 2026-11-08.")
    vis = s.get("visual") or {}
    if vis.get("type") == "photo":
        a = assets.registry().get(vis.get("asset", ""))
        if not a or a["kind"] != "photo":
            errs.append("Choose a photo from the media library.")
        alt, credit = _clean(vis.get("alt"), 200), _clean(vis.get("credit"), 160)
        if not alt:
            errs.append("A photo needs alt text describing what it shows.")
        if not credit:
            errs.append("A photo needs a credit (photographer or source).")
        v["visual"] = {"type": "photo", "asset": vis.get("asset", ""), "alt": alt, "credit": credit, "licence": _clean(vis.get("licence"), 120)}
    else:
        key = vis.get("key")
        if key not in illustrations.ART:
            errs.append("Choose one of the built-in illustrations.")
        v["visual"] = {"type": "illustration", "key": key if key in illustrations.ART else "greenhouse"}
    return v, errs


def load() -> list:
    raw = store.read_json("slides", None)
    if raw is None:
        return defaults()
    out = []
    for s in raw:
        v, errs = validate(s)
        if not errs:
            out.append(v)
    return out


def active() -> list:
    return [s for s in load() if s["enabled"]]


def save(slides: list, who: str = "admin") -> None:
    clean, seen = [], set()
    for s in slides:
        v, errs = validate(s)
        if errs:
            raise ValueError(f"{s.get('title', 'slide')}: " + " ".join(errs))
        if v["id"] in seen:
            v["id"] = uuid.uuid4().hex[:10]
        seen.add(v["id"])
        clean.append(v)
    store.write_json("slides", clean, who=who, note=f"{len(clean)} slides")
