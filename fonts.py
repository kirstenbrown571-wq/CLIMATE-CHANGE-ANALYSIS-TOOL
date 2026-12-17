"""Font catalogue: bundled variable fonts (SIL OFL) plus fonts uploaded by the administrator."""
from acsis.cms import assets, store

BUNDLED = {   # family: (file, weight range, role)
    "Public Sans": ("public-sans-latin-wght-normal.woff2", "100 900", "sans"),
    "Inter": ("inter-latin-wght-normal.woff2", "100 900", "sans"),
    "DM Sans": ("dm-sans-latin-wght-normal.woff2", "100 1000", "sans"),
    "Source Sans 3": ("source-sans-3-latin-wght-normal.woff2", "200 900", "sans"),
    "Newsreader": ("newsreader-latin-wght-normal.woff2", "200 800", "serif"),
    "Lora": ("lora-latin-wght-normal.woff2", "400 700", "serif"),
    "Source Serif 4": ("source-serif-4-latin-wght-normal.woff2", "200 900", "serif"),
    "Fraunces": ("fraunces-latin-wght-normal.woff2", "100 900", "serif"),
    "Playfair Display": ("playfair-display-latin-wght-normal.woff2", "400 900", "serif"),
}
FALLBACK = {"sans": "Segoe UI, Helvetica, Arial, sans-serif", "serif": "Georgia, Times New Roman, serif"}


def catalogue() -> dict:
    cat = {f: {"url": f"app/static/fonts/{file}", "weight": w, "role": r, "format": "woff2", "bundled": True} for f, (file, w, r) in BUNDLED.items()}
    for m in assets.list_assets("font").values():
        cat[m["family"]] = {"url": store.ASSET_URL + m["file"], "weight": m["weight"], "role": m["role"], "format": m["format"], "bundled": False}
    return cat


def font_face_css(families, prefix: str = "") -> str:
    cat, out = catalogue(), []
    for fam in dict.fromkeys(families):
        c = cat.get(fam)
        if c:
            fmt = {"ttf": "truetype", "otf": "opentype"}.get(c["format"], c["format"])
            out.append(f'@font-face{{font-family:"{fam}";src:url("{prefix}{c["url"]}") format("{fmt}");font-weight:{c["weight"]};font-style:normal;font-display:swap;}}')
    return "".join(out)


def stack(family: str) -> str:
    c = catalogue().get(family)
    return f'"{family}", {FALLBACK[c["role"] if c else "sans"]}'


def file_path(family: str):
    """Filesystem path of a catalogued font (for embedding in downloadable reports)."""
    from acsis import config
    c = catalogue().get(family)
    if not c:
        return None
    name = c["url"].rsplit("/", 1)[-1]
    p = (config.ROOT / "static" / "fonts" / name) if c["bundled"] else (store.asset_dir() / name)
    return p if p.exists() else None
