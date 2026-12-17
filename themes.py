"""Design settings: defaults, validation and a contrast check. Only structured values are accepted (hex colours, numbers, known fonts,
known uploaded images) so the administrator can never inject arbitrary CSS."""
import re

from acsis.cms import assets, fonts, store

DEFAULT_THEME = {
    "primary": "#0B5A8F", "ink": "#0B2540", "ink2": "#33506B", "rain": "#1F78C1", "heat": "#B9822C", "leaf": "#4F8F58", "laterite": "#A2452B",
    "bg_mode": "gradient", "bg_glow": False, "bg_from": "#EEF4FA", "bg_to": "#E3EDF6", "bg_blob1": "#BFE2F8", "bg_blob2": "#9DD4EA", "bg_blob3": "#A7C6F0", "bg_solid": "#DCEBF6",
    "bg_image": "", "bg_overlay": 0.35, "bg_tint": "#FFFFFF", "bg_blur": 0,
    "glass_opacity": 0.62, "glass_blur": 16, "radius": 12,
    "font_body": "Public Sans", "font_heading": "Newsreader",
    "wm_enabled": False, "wm_type": "text", "wm_text": "ACSIS", "wm_image": "", "wm_opacity": 0.10, "wm_position": "bottom-right", "wm_size": 160, "wm_report": True,
}
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
COLOURS = ["primary", "ink", "ink2", "rain", "heat", "leaf", "laterite", "bg_from", "bg_to", "bg_blob1", "bg_blob2", "bg_blob3", "bg_solid", "bg_tint"]
RANGES = {"bg_overlay": (0.0, 0.9), "bg_blur": (0, 24), "glass_opacity": (0.2, 0.95), "glass_blur": (0, 40), "radius": (0, 32), "wm_opacity": (0.02, 0.5), "wm_size": (60, 600)}
ENUMS = {"bg_mode": ("gradient", "solid", "image"), "wm_type": ("text", "image"), "wm_position": ("bottom-right", "bottom-left", "top-right", "top-left", "center", "tiled")}


def load() -> dict:
    return validate(store.read_json("theme", {}))[0]


def validate(raw: dict) -> tuple[dict, list]:
    t, errs = dict(DEFAULT_THEME), []
    for k, default in DEFAULT_THEME.items():
        if k not in (raw or {}):
            continue
        v = raw[k]
        if k in COLOURS:
            if isinstance(v, str) and HEX.match(v):
                t[k] = v.upper()
            else:
                errs.append(f"{k}: not a #RRGGBB colour")
        elif k in RANGES:
            lo, hi = RANGES[k]
            try:
                f = float(v)
                if lo <= f <= hi:
                    t[k] = int(f) if isinstance(default, int) else f
                else:
                    errs.append(f"{k}: must be between {lo} and {hi}")
            except (TypeError, ValueError):
                errs.append(f"{k}: not a number")
        elif k in ENUMS:
            if v in ENUMS[k]:
                t[k] = v
            else:
                errs.append(f"{k}: unknown option")
        elif k in ("font_body", "font_heading"):
            if v in fonts.catalogue():
                t[k] = v
            else:
                errs.append(f"{k}: font not available, kept the default")
        elif k in ("bg_image", "wm_image"):
            want = "background" if k == "bg_image" else "watermark"
            if v == "" or assets.registry().get(v, {}).get("kind") == want:
                t[k] = v
            else:
                errs.append(f"{k}: image not found in the media library")
        elif k == "wm_text":
            t[k] = re.sub(r"[\x00-\x1f<>&\"']", "", str(v)).strip()[:40]
        elif isinstance(default, bool):
            t[k] = bool(v)
    return t, errs


def _rgb(h: str):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _lum(rgb) -> float:
    f = lambda c: (c / 255) / 12.92 if c / 255 <= 0.03928 else ((c / 255 + 0.055) / 1.055) ** 2.4
    r, g, b = (f(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a: str, b: str) -> float:
    la, lb = sorted((_lum(_rgb(a)), _lum(_rgb(b))), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _mix(a, b, w):   # w of a over b
    return tuple(round(w * x + (1 - w) * y) for x, y in zip(a, b))


def glass_colour(t: dict) -> str:
    """Approximate colour of a glass panel: white at the glass opacity over the page background."""
    if t["bg_mode"] == "solid":
        bg = _rgb(t["bg_solid"])
    elif t["bg_mode"] == "image":
        bg = _mix(_rgb(t["bg_tint"]), (128, 128, 128), t["bg_overlay"])        # unknown photo: assume mid-grey under the tint
    else:
        bg = tuple((x + y) // 2 for x, y in zip(_rgb(t["bg_from"]), _rgb(t["bg_to"])))
    return "#%02X%02X%02X" % _mix((255, 255, 255), bg, t["glass_opacity"])


def contrast_report(t: dict) -> list:
    g = glass_colour(t)
    rows = [("Main text on glass", t["ink"], g, 4.5, True), ("Secondary text on glass", t["ink2"], g, 4.5, True), ("Primary colour on glass (tabs, links)", t["primary"], g, 4.5, True),
            ("White text on primary buttons", "#FFFFFF", t["primary"], 4.5, True), ("Rain colour on glass (chart)", t["rain"], g, 3.0, False), ("Heat colour on glass (chart)", t["heat"], g, 3.0, False)]
    out = [{"check": n, "ratio": round(ratio(a, b), 2), "needs": need, "ok": ratio(a, b) >= need, "blocking": block} for n, a, b, need, block in rows]
    if t["bg_mode"] == "image":
        out.append({"check": "Photo background: contrast depends on the photo and cannot be fully verified; test on pages with charts", "ratio": 0, "needs": 0, "ok": True, "blocking": False})
    return out


def blocking_problems(t: dict) -> list:
    return [r["check"] for r in contrast_report(t) if r["blocking"] and not r["ok"]]


def save(t: dict, who: str = "admin") -> None:
    clean, errs = validate(t)
    if errs:
        raise ValueError("; ".join(errs))
    bad = blocking_problems(clean)
    if bad:
        raise ValueError("Not readable enough: " + "; ".join(bad))
    store.write_json("theme", clean, who=who, note="design applied")
