"""Cached JSON GET with retries. A stale cache is used only if the network fails, and the caller is told."""
import hashlib
import json
import time
from datetime import datetime, timedelta, timezone

import requests

from acsis import config


class DataUnavailable(RuntimeError):
    pass


def get_json_cached(url: str, params: dict, ns: str, ttl_days: int = 30, timeout: int = 60,
                    retries: int = 3) -> tuple[dict, bool]:
    """Returns (payload, served_from_stale_cache)."""
    key = hashlib.sha1((ns + url + json.dumps(params, sort_keys=True)).encode()).hexdigest()
    path = config.cache_dir() / f"{ns}_{key}.json"
    if path.exists():
        age = datetime.now(timezone.utc) - datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        if age < timedelta(days=ttl_days):
            return json.loads(path.read_text()), False
    last = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            payload = r.json()
            path.write_text(json.dumps(payload))
            return payload, False
        except (requests.RequestException, ValueError) as e:
            last = e
            time.sleep(2 ** attempt)
    if path.exists():
        return json.loads(path.read_text()), True
    raise DataUnavailable(f"{ns} request failed: {last}")
