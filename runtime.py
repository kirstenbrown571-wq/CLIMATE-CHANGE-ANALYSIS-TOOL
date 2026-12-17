"""Process-wide runtime store shared by all sessions and background threads (an app script is re-executed on every interaction, so this
must live in a module). Entries: key -> (time, value). A failure is stored as {"error": message} and expires quickly so it can be retried."""
import time

STORE: dict = {}
OK_TTL, ERR_TTL = 6 * 3600, 120


def get(key):
    v = STORE.get(key)
    if v is None:
        return None
    ttl = ERR_TTL if isinstance(v[1], dict) and "error" in v[1] else OK_TTL
    return v[1] if time.time() - v[0] < ttl else None


def put(key, value) -> None:
    STORE[key] = (time.time(), value)


def drop_errors() -> None:
    for k in [k for k, v in STORE.items() if isinstance(v[1], dict) and "error" in v[1]]:
        STORE.pop(k, None)
