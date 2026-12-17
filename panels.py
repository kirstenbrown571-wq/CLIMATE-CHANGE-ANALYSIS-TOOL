"""Attribution, provenance and small HTML components."""
import html
import re

import pandas as pd

from acsis.ui import theme


def attribution_table(sources: list, extra_prov=()) -> pd.DataFrame:
    rows = []
    for s in sources:
        cov = s.coverage()
        span = f"{cov['First'].min()} to {cov['Last'].max()}" if len(cov) else "no data"
        p = s.prov
        rows.append({"Source": p.source, "Type": p.data_type, "Product": p.product, "Spatial resolution": p.spatial_resolution,
                     "Temporal resolution": p.temporal_resolution, "Coverage returned": span,
                     "Variables": ", ".join(cov["Variable"]) if len(cov) else "", "Retrieved (UTC)": p.retrieved_utc,
                     "Licence": p.license, "Citation": p.citation, "URL": p.url, "Caveats": p.caveats})
    for p in extra_prov:
        rows.append({"Source": p.source, "Type": p.data_type, "Product": p.product, "Spatial resolution": p.spatial_resolution,
                     "Temporal resolution": p.temporal_resolution, "Coverage returned": "static", "Variables": "soil properties",
                     "Retrieved (UTC)": p.retrieved_utc, "Licence": p.license, "Citation": p.citation, "URL": p.url, "Caveats": p.caveats})
    return pd.DataFrame(rows)


def footer(sources: list, merge_note: str = "", extra: str = "", open_meteo: bool = False) -> str:
    if not sources:
        return ""
    parts = "; ".join(f"{html.escape(s.label)} ({html.escape(s.kind)})" for s in sources)
    tail = " ".join(x for x in (html.escape(merge_note), html.escape(extra)) if x)
    om = ' Weather data by <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo.com</a> (CC BY 4.0).' if (open_meteo or any(s.id == "open_meteo_era5" for s in sources)) else ""
    return (f'<div class="src"><b>Data used in this view:</b> {parts}. {tail}{om} '
            'Citations, resolution, coverage and caveats are listed under Data and sources.</div>')


_INT = re.compile(r"^(\d{1,3})(?![\d,.])(.*)$")


def _count_up(v: str) -> str:
    """A plain whole number below 1000 counts up when it appears (CSS only). The real number stays in the page for screen readers and for
    browsers that cannot animate it."""
    m = _INT.match(v)
    if not m:
        return html.escape(v)
    n, rest = m.group(1), m.group(2)
    return f'<span class="cu" style="--to:{int(n)}" aria-hidden="true"></span><span class="sr">{n}</span>{html.escape(rest)}'


def ledger(rows) -> str:
    """rows: (label, value, note). A definition list, not a card grid. Rows rise in one after another."""
    items = "".join(f'<div style="animation-delay:{i * 0.05:.2f}s"><dt>{html.escape(l)}</dt><dd' + (' class="long"' if len(v) > 24 else "") + f">{_count_up(v)}" + (f'<span class="nt">{html.escape(n)}</span>' if n else "") + "</dd></div>"
                    for i, (l, v, n) in enumerate(rows))
    return f'<dl class="ledger">{items}</dl>'


def ribbon(items) -> str:
    """items: (name, level_int, value, detail)."""
    out = []
    for name, lvl, val, det in items:
        on = max(lvl, 0)
        meter = "".join(f'<i class="{"on" if i < on else ""}" style="animation-delay:{0.1 + i * 0.12:.2f}s"></i>' for i in range(3)) if lvl >= 0 else "".join("<i></i>" for _ in range(3))
        out.append(f'<div class="sig" style="--c:{theme.LEVEL_COLOUR[lvl]}"><div class="nm">{html.escape(name)}</div>'
                   f'<div class="lv">{theme.LEVEL_NAME[lvl]}</div><div class="meter">{meter}</div>'
                   f'<div class="val">{html.escape(val)}</div><div class="dt">{html.escape(det)}</div></div>')
    return f'<div class="ribbon">{"".join(out)}</div>'


def pills(labels) -> str:
    return "".join(f'<span class="pill">{html.escape(l)}</span>' for l in labels)
