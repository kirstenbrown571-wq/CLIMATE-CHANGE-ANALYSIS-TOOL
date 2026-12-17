"""JSON content store: atomic writes, automatic backups, audit log. The public app only reads; the admin app writes.
Content lives in <project>/content (override with ACSIS_CONTENT_DIR); public media in <project>/static/uploads (ACSIS_ASSET_DIR)."""
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from acsis import config

ASSET_URL = "app/static/uploads/"      # relative URL: resolves under Streamlit's static serving
KEEP_BACKUPS = 30


def content_dir() -> Path:
    d = Path(os.getenv("ACSIS_CONTENT_DIR", str(config.ROOT / "content")))
    for sub in ("", "stations", "backups"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    return d


def asset_dir() -> Path:
    d = Path(os.getenv("ACSIS_ASSET_DIR", str(config.ROOT / "static" / "uploads")))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


_cache: dict = {}


def read_json(name: str, default):
    """Read content/<name>.json; cached by modification time so the public app can call it on every run."""
    p = content_dir() / f"{name}.json"
    try:
        m = p.stat().st_mtime_ns
    except OSError:
        return default
    hit = _cache.get(p)
    if hit and hit[0] == m:
        return hit[1]
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    _cache[p] = (m, obj)
    return obj


def write_json(name: str, obj, *, who: str = "admin", note: str = "", backup: bool = True, log: bool = True) -> None:
    """Atomic write (temp file then replace) after backing up the previous version."""
    d = content_dir()
    p = d / f"{name}.json"
    if backup and p.exists():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        (d / "backups" / f"{name}__{stamp}.json").write_bytes(p.read_bytes())
        olds = sorted((d / "backups").glob(f"{name}__*.json"))
        for old in olds[:-KEEP_BACKUPS]:
            old.unlink(missing_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, ensure_ascii=False)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    if log:
        audit(f"updated {name}", note, who)


def audit(action: str, detail: str = "", who: str = "admin") -> None:
    line = json.dumps({"ts": _now(), "who": who, "action": action, "detail": detail[:300]}, ensure_ascii=False)
    with open(content_dir() / "audit.jsonl", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def read_audit(n: int = 60) -> list:
    p = content_dir() / "audit.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines()[-n:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out[::-1]


def list_backups(name: str) -> list:
    return sorted((p.name for p in (content_dir() / "backups").glob(f"{name}__*.json")), reverse=True)


def restore_backup(name: str, filename: str, who: str = "admin") -> None:
    if not re.fullmatch(rf"{re.escape(name)}__[0-9\-]+\.json", filename):
        raise ValueError("Not a backup file name.")
    obj = json.loads((content_dir() / "backups" / filename).read_text(encoding="utf-8"))
    write_json(name, obj, who=who, note=f"restored from {filename}")
