"""Loading experience. Sources are retrieved concurrently; progress per task is measured against the time that task took on
earlier runs (stored on this computer), so the percentage and the time left are estimates and are labelled as such.
No Streamlit calls happen in worker threads."""
import html
import json
import math
import statistics
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

from acsis import config
from acsis.cms import assets as cms_assets, site as cms_site, slides as cms_slides
from acsis.ui import illustrations

DEFAULT_SECONDS = {"nasa_power": 15.0, "open_meteo_era5": 8.0, "soilgrids": 6.0}
TIPS = [
    "Humid and dry months on the Overview follow the Walter–Lieth rule: a month is humid when rainfall is above twice the temperature.",
    "Add your own station data under Data and sources to compare it with the reanalysis records.",
    "What if lets you raise the temperature and see what happens to evaporative demand and drought.",
    "Warnings can replay any past date, so you can check how a known drought would have looked.",
    "The National report turns all 47 counties into a written summary you can download.",
    "Every number is traced to its source. Citations are listed under Data and sources.",
]


def _path():
    return config.cache_dir() / "timings.json"


def load_timings() -> dict:
    try:
        return json.loads(_path().read_text())
    except (OSError, ValueError):
        return {}


def expected_seconds(key: str) -> float:
    vals = load_timings().get(key)
    return float(statistics.median(vals)) if vals else DEFAULT_SECONDS.get(key, 10.0)


def record_timing(key: str, secs: float) -> None:
    """Only real network waits are recorded; sub-1.5 s results came from the local cache and would distort the estimate."""
    if secs < 1.5:
        return
    t = load_timings()
    t[key] = (t.get(key) or [])[-4:] + [round(secs, 1)]
    try:
        _path().write_text(json.dumps(t))
    except OSError:
        pass


def greeting(now: datetime | None = None) -> str:
    h = (now or datetime.now()).hour
    return "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening"


def fmt_eta(seconds) -> str:
    if seconds is None:
        return "Almost there. Waiting on one slower source."
    s = max(1, math.ceil(seconds))
    if s <= 3:
        return "A few seconds left (estimate)."
    if s < 60:
        return f"About {s} seconds left (estimate)."
    return f"About {s // 60} min {s % 60:02d} s left (estimate)."


@dataclass
class Task:
    key: Any
    label: str
    fn: Callable
    timing_key: str
    expected: float = 10.0
    status: str = "waiting"          # waiting | running | done | failed
    started: float = 0.0
    ended: float = 0.0
    result: Any = None
    error: str = ""


def _work(t: Task):
    try:
        t.result = t.fn()
        return "done"
    except Exception as e:           # noqa: BLE001  shown to the user as a failed source, never hidden
        t.error = (str(e) or type(e).__name__)[:200]
        return "failed"


def snapshot(tasks: list, t0: float) -> dict:
    now, parts, items = time.time(), [], []
    for t in tasks:
        if t.status in ("done", "failed"):
            p, detail = 1.0, (f"Done in {t.ended - t.started:.1f} s" if t.status == "done" else f"Not available: {t.error[:90]}")
        elif t.status == "running":
            over = (now - t.started) > max(t.expected, 1.0)
            p, detail = min(0.95, (now - t.started) / max(t.expected, 1.0)), ("Still retrieving. Kindly wait" if over else "Retrieving")
        else:
            p, detail = 0.0, "Waiting"
        parts.append(p)
        items.append((t.label, t.status, detail))
    left = [t.expected - (now - t.started) for t in tasks if t.status == "running"]
    eta = None if (left and max(left) <= 0) else (max(left) if left else 0.0)
    slow = [t.label for t in tasks if t.status == "running" and (now - t.started) > max(t.expected, 1.0)]
    return {"pct": 100.0 * sum(parts) / max(len(parts), 1), "eta": eta, "items": items, "elapsed": now - t0, "slow": slow}


def run_tasks(tasks: list, render: Callable, tick: float = 0.25) -> None:
    """Run all tasks at once; call render(snapshot) every tick until every task has finished."""
    t0 = time.time()
    for t in tasks:
        t.expected = expected_seconds(t.timing_key)
    with ThreadPoolExecutor(max_workers=max(len(tasks), 1)) as ex:
        futs = {}
        for t in tasks:
            t.status, t.started = "running", time.time()
            futs[ex.submit(_work, t)] = t
        pending = set(futs)
        while pending:
            render(snapshot(tasks, t0))
            done, pending = wait(pending, timeout=tick)
            for f in done:
                t = futs[f]
                t.ended, t.status = time.time(), f.result()
                if t.status == "done":
                    record_timing(t.timing_key, t.ended - t.started)
    render(snapshot(tasks, t0))


def splash_html(*, title: str, lead: str, pct: float, eta: str, items, hello: str = "", wait: str = "") -> str:
    pct = max(0, min(100, pct))
    lis = "".join(f'<li class="{s}"><span>{html.escape(l)}</span><span class="st">{html.escape(d)}</span></li>' for l, s, d in items)
    return (f'<div class="splash">{f"<div class=hello>{html.escape(hello)}</div>" if hello else ""}'
            f'<h2>{html.escape(title)}</h2><p class="lead">{html.escape(lead)}</p>'
            f'<div class="pct">{pct:.0f}%</div>'
            f'<div class="bar" role="progressbar" aria-label="Data retrieval progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{pct:.0f}"><i style="transform:scaleX({pct / 100:.3f})"></i></div>'
            f'<div class="eta">{html.escape(eta)}</div>'
            + (f'<div class="wait" role="status">{html.escape(wait)}</div>' if wait else "") + f'<ul>{lis}</ul></div>')


def slide_html(idx: int) -> str:
    """One slide from the content store: an illustration or a credited photo, a sourced fact and general advice. All text is escaped."""
    sl_list = cms_slides.active()
    return render_slide(sl_list[idx % len(sl_list)]) if sl_list else ""


def render_slide(sl: dict) -> str:
    """HTML for one validated slide dictionary (also used by the admin preview)."""
    e, vis = html.escape, sl["visual"]
    if vis["type"] == "photo" and cms_assets.url(vis["asset"]):
        meta = cms_assets.registry().get(vis["asset"], {})
        link = f' <a href="{e(meta["source_url"])}" target="_blank" rel="noopener noreferrer">source</a>' if meta.get("source_url") else ""
        art = (f'<figure class="ph"><img src="{e(cms_assets.url(vis["asset"]))}" alt="{e(vis["alt"])}" loading="eager"/>'
               f'<figcaption>Photo: {e(vis["credit"])}{" · " + e(vis["licence"]) if vis.get("licence") else ""}{link}</figcaption></figure>')
    else:
        art = illustrations.ART.get(vis.get("key"), illustrations.greenhouse)()
    src = e(sl["source"]) + (f' <a href="{e(sl["source_url"])}" target="_blank" rel="noopener noreferrer">link</a>' if sl.get("source_url") else "")
    checked = f' Checked {e(sl["verified_on"])}.' if sl.get("verified_on") else ""
    adv = f'<p class="adv"><b>What you can do.</b> {e(sl["advice"])}</p>' if sl.get("advice") else ""
    return (f'<div class="slide">{art}<div class="txt"><span class="kind">{e(sl["kind"])}</span><h3>{e(sl["title"])}</h3>'
            f'<p>{e(sl["body"])}</p>{adv}<div class="srcl">{("Source: " + src + "." + checked) if sl["source"] else ""}</div></div></div>')


def slow_message(labels: list, with_slides: bool = True) -> str:
    if not labels:
        return ""
    return (f"Kindly wait. {', '.join(labels)} comes from an external service that is slow right now. "
            "Your other data is ready, and the page will open as soon as it arrives." + (" Meanwhile, here is something worth knowing about the climate." if with_slides else ""))


class SplashView:
    """Loading screen: progress on the left, a rotating slide on the right when slides are enabled and available. The slot is a placeholder
    that always exists in the page, so the layout (and the selected tab) never shifts."""

    def __init__(self, slot, *, county: str = "", welcome: bool = False, name: str = "", interval: float | None = None):
        import streamlit as st
        site = cms_site.load()
        self.n_slides = len(cms_slides.active()) if site["slides_enabled"] else 0
        with slot.container():
            if self.n_slides:
                c1, c2 = st.columns([1.05, 1], gap="large")
                self._l, self._r = c1.empty(), c2.empty()
            else:
                self._l, self._r = st.empty(), None
        self.county, self.welcome, self.name, self._idx = county, welcome, name, -1
        self.interval = float(interval or site["slide_seconds"])
        self._start = datetime.now().toordinal() % max(self.n_slides, 1)   # a returning visitor starts on a different slide

    def left(self, markup: str) -> None:
        self._l.markdown(markup, unsafe_allow_html=True)

    def slide(self, elapsed: float) -> None:
        if not self.n_slides:
            return
        idx = (self._start + int(elapsed // self.interval)) % self.n_slides
        if idx != self._idx:                      # update only on change, so the entrance animation plays once per slide
            self._r.markdown(slide_html(idx), unsafe_allow_html=True)
            self._idx = idx

    def update_tasks(self, snap: dict) -> None:
        hello = (f"Karibu, {self.name.strip()}." if self.name.strip() else "Karibu.") if self.welcome else ""
        lead = (f"{greeting()}. We are gathering the climate and soil record for {self.county}." if self.welcome
                else f"Gathering the climate and soil record for {self.county}.")
        self.left(splash_html(title="Collecting data", lead=lead, pct=snap["pct"], eta=fmt_eta(snap["eta"]), items=snap["items"], hello=hello,
                              wait=slow_message(snap.get("slow", []), bool(self.n_slides))))
        self.slide(snap["elapsed"])


class FractionProgress:
    """Callable for jobs that report a completed fraction (for example 47 counties). Time left = elapsed x (1 - f) / f.
    `view` needs left(markup) and slide(elapsed), as SplashView provides."""

    def __init__(self, view, title: str, lead: str, unit: str):
        self.view, self.title, self.lead, self.unit, self.t0 = view, title, lead, unit, time.time()

    def __call__(self, f: float) -> None:
        el = time.time() - self.t0
        eta = fmt_eta(el * (1 - f) / f) if f >= 0.04 else "Estimating time left…"
        if f >= 1:
            eta = "Finishing up."
        item = (self.unit, "done" if f >= 1 else "running", f"{f * 100:.0f}% complete")
        self.view.left(splash_html(title=self.title, lead=self.lead, pct=f * 100, eta=eta, items=[item]))
        self.view.slide(el)
