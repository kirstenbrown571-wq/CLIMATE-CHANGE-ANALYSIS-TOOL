"""Admin authentication. PBKDF2-HMAC-SHA256 with a per-install salt; global lockout after repeated failures (survives page reloads).
ACSIS_ADMIN_PASSWORD (environment or .env) overrides the stored password. This protects against casual access; when the admin app is
reachable from the internet, also put it behind HTTPS and a network-level login."""
import hashlib
import hmac
import os
import secrets
import time

from acsis.cms import store

ITERATIONS = 240_000
MAX_FAILS, WINDOW_S = 5, 300
MIN_LEN = 10


def _env_pw() -> str:
    return os.getenv("ACSIS_ADMIN_PASSWORD", "")


def is_configured() -> bool:
    return bool(_env_pw()) or bool(store.read_json("admin", {}).get("hash"))


def check_policy(pw: str) -> str:
    if len(pw) < MIN_LEN:
        return f"Use at least {MIN_LEN} characters."
    if len(set(pw)) < 5:
        return "Use a password with more variety."
    return ""


def _hash(pw: str, salt: bytes, iters: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, iters).hex()


def set_password(pw: str, who: str = "admin") -> None:
    msg = check_policy(pw)
    if msg:
        raise ValueError(msg)
    salt = secrets.token_bytes(16)
    store.write_json("admin", {"salt": salt.hex(), "iterations": ITERATIONS, "hash": _hash(pw, salt, ITERATIONS)}, who=who, note="admin password changed")


def _attempts() -> list:
    now = time.time()
    return [t for t in store.read_json("auth_attempts", []) if now - t < WINDOW_S]


def locked_for() -> int:
    a = _attempts()
    return int(WINDOW_S - (time.time() - a[0])) + 1 if len(a) >= MAX_FAILS else 0


def verify(pw: str) -> tuple[bool, str]:
    wait = locked_for()
    if wait:
        return False, f"Too many failed attempts. Try again in {wait} seconds."
    env = _env_pw()
    if env:
        ok = hmac.compare_digest(pw.encode(), env.encode())
    else:
        d = store.read_json("admin", {})
        ok = bool(d.get("hash")) and hmac.compare_digest(_hash(pw, bytes.fromhex(d["salt"]), int(d["iterations"])), d["hash"])
    if ok:
        store.write_json("auth_attempts", [], who="system", backup=False, log=False)
        store.audit("admin login")
        return True, ""
    store.write_json("auth_attempts", _attempts() + [time.time()], who="system", backup=False, log=False)
    store.audit("failed admin login", who="unknown")
    return False, "Incorrect password."
