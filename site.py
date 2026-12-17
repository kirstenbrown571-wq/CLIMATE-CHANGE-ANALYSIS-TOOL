"""Site-wide text settings."""
import re

from acsis.cms import store

DEFAULT_SITE = {"brand_name": "ACSIS", "tagline": "African Climate and Soil Intelligence System", "welcome_text": "", "slides_enabled": True, "slide_seconds": 9, "hero_art": True, "footer_note": ""}
LIMITS = {"brand_name": 30, "tagline": 90, "welcome_text": 400, "footer_note": 240}


def _clean(v, n):
    return re.sub(r"[\x00-\x1f]", " ", str(v)).replace("<", "").replace(">", "").strip()[:n]


def validate(raw: dict) -> dict:
    s = dict(DEFAULT_SITE)
    for k, n in LIMITS.items():
        if k in (raw or {}):
            s[k] = _clean(raw[k], n)
    if not s["brand_name"]:
        s["brand_name"] = DEFAULT_SITE["brand_name"]
    if "hero_art" in (raw or {}):
        s["hero_art"] = bool(raw["hero_art"])
    if "slides_enabled" in (raw or {}):
        s["slides_enabled"] = bool(raw["slides_enabled"])
    try:
        s["slide_seconds"] = min(30, max(3, int(raw.get("slide_seconds", 9))))
    except (TypeError, ValueError):
        pass
    return s


def load() -> dict:
    return validate(store.read_json("site", {}))


def save(s: dict, who: str = "admin") -> None:
    store.write_json("site", validate(s), who=who, note="site settings")
