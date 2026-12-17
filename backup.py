"""Export and import of all content. The admin password hash and login attempts are never exported. Import accepts only known file
patterns, re-validates every image and font, and refuses path tricks (zip-slip) and oversized archives."""
import io
import json
import re
import zipfile

from PIL import Image

from acsis.cms import assets, store

JSON_OK = {"slides", "theme", "site", "assets"}
MAX_TOTAL = 200 * 1024 * 1024
PATTERNS = {
    "json": re.compile(r"^content/(slides|theme|site|assets)\.json$"),
    "station": re.compile(r"^content/stations/station-[a-z0-9\-]{1,40}\.(json|csv)$"),
    "image": re.compile(r"^uploads/[0-9a-f]{12}(_t)?\.(jpg|png)$"),
    "font": re.compile(r"^uploads/[0-9a-f]{12}\.(woff2|woff|ttf|otf)$"),
}


def export_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        c = store.content_dir()
        for name in JSON_OK:
            if (c / f"{name}.json").exists():
                z.write(c / f"{name}.json", f"content/{name}.json")
        for p in (c / "stations").glob("station-*.*"):
            z.write(p, f"content/stations/{p.name}")
        for p in store.asset_dir().iterdir():
            if re.fullmatch(r"[0-9a-f]{12}(_t)?\.(jpg|png|woff2|woff|ttf|otf)", p.name):
                z.write(p, f"uploads/{p.name}")
    return buf.getvalue()


def import_zip(data: bytes, who: str = "admin") -> dict:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("This is not a valid zip file.")
    infos = z.infolist()
    if sum(i.file_size for i in infos) > MAX_TOTAL:
        raise ValueError("Archive is too large (over 200 MB unpacked).")
    plan = []
    for i in infos:
        if i.is_dir():
            continue
        n = i.filename
        kind = next((k for k, rx in PATTERNS.items() if rx.match(n)), None)
        if kind is None or ".." in n or n.startswith("/"):
            raise ValueError(f"Unexpected file in archive: {n}")
        blob = z.read(n)
        if kind == "json":
            json.loads(blob.decode("utf-8"))
        elif kind == "image":
            try:
                im = Image.open(io.BytesIO(blob)); im.verify()
            except Exception:
                raise ValueError(f"Not a valid image: {n}")
            if im.format not in ("JPEG", "PNG"):
                raise ValueError(f"Unexpected image type: {n}")
        elif kind == "font" and blob[:4] not in assets.FONT_MAGIC:
            raise ValueError(f"Not a valid font: {n}")
        plan.append((n, kind, blob))
    n_files = {"json": 0, "station": 0, "image": 0, "font": 0}
    for n, kind, blob in plan:                       # nothing is written until every file has passed
        dest = (store.asset_dir() / n.split("/", 1)[1]) if n.startswith("uploads/") else (store.content_dir() / n.split("/", 1)[1])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob)
        n_files[kind] += 1
    store.audit("imported content", ", ".join(f"{v} {k}" for k, v in n_files.items()), who)
    return n_files
