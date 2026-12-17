"""Climate-native visual identity built from the selected data: 'warming stripes' (one stripe per year of the county's own annual mean
temperature, coloured by its difference from the baseline mean) and a sky-and-horizon hero. Nothing here is decorative data: every stripe
is a computed value with a tooltip, and the summary sentence is generated from the same numbers."""
import html
import math

import pandas as pd

# ColorBrewer RdBu (11 classes, reversed so blue = cooler, red = warmer). Apache-2.0 licensed palette.
PALETTE = ["#053061", "#2166AC", "#4393C3", "#92C5DE", "#D1E5F0", "#F7F7F7", "#FDDBC7", "#F4A582", "#D6604D", "#B2182B", "#67001F"]
MIN_YEARS = 10


def _rgb(h: str):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def colour(a: float, v: float) -> str:
    """Colour for an anomaly a on a symmetric scale of +-v (linear blend between adjacent palette steps)."""
    x = (max(-v, min(v, a)) + v) / (2 * v) * (len(PALETTE) - 1)
    i = min(int(math.floor(x)), len(PALETTE) - 2)
    f = x - i
    c0, c1 = _rgb(PALETTE[i]), _rgb(PALETTE[i + 1])
    return "#%02X%02X%02X" % tuple(round(p + (q - p) * f) for p, q in zip(c0, c1))


def stripes_html(tann: pd.Series, ref: float, ref_label: str) -> str:
    """tann: annual mean temperature by calendar year (complete years only). Returns '' when there are too few years to show a pattern."""
    t = tann.dropna()
    if len(t) < MIN_YEARS:
        return ""
    a = t - ref
    v = max(0.6, math.ceil(float(a.abs().max()) * 10) / 10)
    bars = "".join(f'<i style="--i:{k}; background:{colour(x, v)}" title="{int(y)}: {x:+.2f} °C"></i>' for k, (y, x) in enumerate(a.items()))
    warm, cool = a.idxmax(), a.idxmin()
    recent = float(a.tail(10).mean())
    summary = (f"Warmest year {int(warm)} ({a[warm]:+.2f} °C), coolest {int(cool)} ({a[cool]:+.2f} °C). The last 10 years averaged {recent:+.2f} °C "
               f"against the {ref_label} mean.")
    return (f'<div class="stripes-wrap"><div class="stripes" role="img" aria-label="Warming stripes, {int(t.index.min())} to {int(t.index.max())}. {html.escape(summary)}">{bars}</div>'
            f'<div class="stripes-meta"><span>{int(t.index.min())}</span><span class="stripes-sum">{html.escape(summary)}</span><span>{int(t.index.max())}</span></div>'
            f'<div class="stripes-legend"><span>{-v:.1f} °C</span><b aria-hidden="true"></b><span>+{v:.1f} °C</span>'
            f'<span class="stripes-note">Each stripe is one year\'s mean temperature minus the {html.escape(ref_label)} average.</span></div></div>')


HILLS = ('<svg class="hills" viewBox="0 0 1200 56" preserveAspectRatio="none" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'
         '<path d="M0 34 C120 8 240 8 380 28 C520 48 640 10 800 20 C940 30 1060 12 1200 26 L1200 56 L0 56Z" class="h1"/>'
         '<path d="M0 44 C160 24 300 34 460 42 C620 50 760 30 920 38 C1040 44 1120 36 1200 40 L1200 56 L0 56Z" class="h2"/></svg>')


def hero_html(county: str, lede_html: str, pills_html: str, stripes: str = "") -> str:
    """Masthead on a sky-to-horizon hero. lede_html and pills_html must already be safe (built by the app); the county name is escaped here."""
    return (f'<div class="hero"><div class="sun" aria-hidden="true"></div><div class="mast"><h1>{html.escape(county)}</h1><p>{lede_html}</p><div>{pills_html}</div></div>'
            f'{stripes}{HILLS}</div>')
