"""Uploaded media. Everything is re-encoded or signature-checked and stored under a content-hash name, because Streamlit's static folder
serves any file placed in it. SVG and HTML are refused (they can carry scripts). Photo EXIF data (including GPS) is stripped by re-encoding."""
import hashlib
import io
import re
from datetime import datetime, timezone

from PIL import Image, ImageOps, UnidentifiedImageError

from acsis.cms import store

Image.MAX_IMAGE_PIXELS = 50_000_000
MAX_IMAGE_BYTES, MAX_FONT_BYTES = 12 * 1024 * 1024, 3 * 1024 * 1024
LIMITS = {"photo": 1600, "background": 2560, "watermark": 800}
FONT_MAGIC = {b"wOF2": "woff2", b"wOFF": "woff", b"\x00\x01\x00\x00": "ttf", b"true": "ttf", b"OTTO": "otf"}


class AssetError(ValueError):
    pass


def _clean(text: str, n: int) -> str:
    return re.sub(r"[\x00-\x1f<>]", "", (text or "")).strip()[:n]


def registry() -> dict:
    return store.read_json("assets", {})


def _register(aid: str, meta: dict) -> dict:
    reg = dict(registry())
    reg[aid] = meta
    store.write_json("assets", reg, note=f"added {meta['kind']} {aid}")
    return meta


def url(aid: str, thumb: bool = False) -> str:
    m = registry().get(aid)
    if not m:
        return ""
    return store.ASSET_URL + (m["thumb"] if thumb and m.get("thumb") else m["file"])


def list_assets(kind: str | None = None) -> dict:
    return {k: v for k, v in registry().items() if kind is None or v["kind"] == kind}


def save_image(data: bytes, filename: str, kind: str, *, alt: str = "", credit: str = "", licence: str = "", source_url: str = "") -> dict:
    if kind not in LIMITS:
        raise AssetError("Unknown image type.")
    if len(data) > MAX_IMAGE_BYTES:
        raise AssetError("Image is larger than 12 MB.")
    try:
        im = Image.open(io.BytesIO(data))
        im.verify()
        im = Image.open(io.BytesIO(data))
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError, ValueError):
        raise AssetError("This file is not a valid image.")
    if im.format not in ("JPEG", "PNG", "WEBP"):
        raise AssetError("Only JPEG, PNG or WebP images are accepted (SVG and GIF are refused).")
    im = ImageOps.exif_transpose(im)
    png = kind == "watermark"
    im = im.convert("RGBA" if png else "RGB")
    im.thumbnail((LIMITS[kind], LIMITS[kind]), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG" if png else "JPEG", **({"optimize": True} if png else {"quality": 85, "optimize": True, "progressive": True}))
    aid = hashlib.sha1(buf.getvalue()).hexdigest()[:12]
    ext = "png" if png else "jpg"
    d = store.asset_dir()
    (d / f"{aid}.{ext}").write_bytes(buf.getvalue())
    th = im.copy()
    th.thumbnail((420, 420), Image.LANCZOS)
    tb = io.BytesIO()
    th.save(tb, "PNG" if png else "JPEG", **({} if png else {"quality": 80}))
    (d / f"{aid}_t.{ext}").write_bytes(tb.getvalue())
    return _register(aid, {"id": aid, "kind": kind, "name": _clean(filename, 80), "file": f"{aid}.{ext}", "thumb": f"{aid}_t.{ext}", "width": im.width, "height": im.height,
                           "bytes": len(buf.getvalue()), "alt": _clean(alt, 200), "credit": _clean(credit, 160), "licence": _clean(licence, 120),
                           "source_url": safe_url(source_url), "created": datetime.now(timezone.utc).isoformat(timespec="seconds")})


def safe_url(u: str) -> str:
    u = (u or "").strip()
    return u[:300] if re.fullmatch(r"https?://[^\s<>\"']+", u) else ""


def save_font(data: bytes, filename: str, family: str, *, variable: bool, role: str = "sans", licence: str = "") -> dict:
    if len(data) > MAX_FONT_BYTES:
        raise AssetError("Font is larger than 3 MB.")
    ext = FONT_MAGIC.get(data[:4])
    if not ext:
        raise AssetError("This is not a WOFF2, WOFF, TTF or OTF font file.")
    fam = re.sub(r"[^A-Za-z0-9 \-]", "", family or "").strip()[:40]
    if not fam:
        raise AssetError("Give the font a family name (letters, numbers, spaces).")
    if role not in ("sans", "serif"):
        raise AssetError("Choose sans or serif as the fallback style.")
    aid = hashlib.sha1(data).hexdigest()[:12]
    (store.asset_dir() / f"{aid}.{ext}").write_bytes(data)
    return _register(aid, {"id": aid, "kind": "font", "name": _clean(filename, 80), "file": f"{aid}.{ext}", "thumb": "", "family": fam, "role": role,
                           "weight": "100 900" if variable else "400", "format": ext, "bytes": len(data), "licence": _clean(licence, 120),
                           "created": datetime.now(timezone.utc).isoformat(timespec="seconds")})


def update_meta(aid: str, **fields) -> None:
    reg = dict(registry())
    if aid not in reg:
        raise AssetError("Unknown asset.")
    for k in ("alt", "credit", "licence"):
        if k in fields:
            reg[aid][k] = _clean(fields[k], 200)
    if "source_url" in fields:
        reg[aid]["source_url"] = safe_url(fields["source_url"])
    store.write_json("assets", reg, note=f"edited details of {aid}")


def usage(aid: str) -> list:
    """Where an asset is used: slides, design, fonts."""
    from acsis.cms import slides, themes
    out = [f"slide: {s['title'][:40]}" for s in slides.load() if s["visual"].get("asset") == aid]
    t = themes.load()
    out += [f"design: {k}" for k in ("bg_image", "wm_image") if t.get(k) == aid]
    fam = registry().get(aid, {}).get("family")
    out += [f"design: {k}" for k in ("font_body", "font_heading") if fam and t.get(k) == fam]
    return out


def delete(aid: str) -> None:
    reg = dict(registry())
    m = reg.pop(aid, None)
    if not m:
        return
    if usage_list := usage(aid):
        raise AssetError("Still in use: " + "; ".join(usage_list))
    for f in (m.get("file"), m.get("thumb")):
        if f:
            (store.asset_dir() / f).unlink(missing_ok=True)
    store.write_json("assets", reg, note=f"deleted {m['kind']} {aid}")
