"""Self-contained HTML national report: text from analysis.national, charts embedded (Plotly inlined once), fonts embedded.
Works offline and prints to PDF from any browser."""
import base64
import html
from datetime import datetime
from pathlib import Path

import pandas as pd

FONT_DIR = Path(__file__).resolve().parents[2] / "static" / "fonts"


def _font(name: str) -> str:
    p = FONT_DIR / name
    return base64.b64encode(p.read_bytes()).decode() if p.exists() else ""


def _face(family: str) -> str:
    """@font-face with the font file embedded, so the report looks the same offline."""
    from acsis.cms import fonts
    path, cat = fonts.file_path(family), fonts.catalogue().get(family)
    if not path or not cat:
        return ""
    mime = {"woff2": "font/woff2", "woff": "font/woff", "ttf": "font/ttf", "otf": "font/otf"}[cat["format"]]
    fmt = {"ttf": "truetype", "otf": "opentype"}.get(cat["format"], cat["format"])
    return f"@font-face{{font-family:'{family}';src:url(data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}) format('{fmt}');font-weight:{cat['weight']}}}"


CSS = """
%(faces)s
:root{--ink:%(ink)s;--ink2:%(ink2)s;--rule:#BCD2E4;--paper:%(bgto)s;--forest:%(primary)s}
body{margin:0;background:linear-gradient(180deg,%(bgfrom)s,%(bgto)s) fixed;color:var(--ink);font-family:%(sans)s;line-height:1.55}
main{max-width:980px;margin:0 auto;padding:3rem 1.4rem 4rem}
h1,h2,h3{font-family:%(serif)s;font-weight:500;line-height:1.15}
h1{font-size:3rem;margin:.2rem 0 .4rem} h2{font-size:1.7rem;margin:2.4rem 0 .6rem;border-top:1px solid var(--rule);padding-top:1.2rem}
.sub{font-family:%(serif)s;font-size:1.25rem;color:var(--ink2);max-width:60ch}
p{max-width:75ch} li{margin:.35rem 0;max-width:80ch}
table{border-collapse:collapse;width:100%%;font-size:.82rem;margin:1rem 0} th,td{border-bottom:1px solid var(--rule);padding:.35rem .5rem;text-align:left}
th{background:#E1EEF8;position:sticky;top:0} .num{text-align:right}
.fig{margin:1.2rem 0;break-inside:avoid} .src{color:var(--ink2);font-size:.85rem;border-top:1px solid var(--rule);margin-top:2.5rem;padding-top:1rem}
@media print{body{background:#fff} main{padding:0} h2{break-after:avoid} th{position:static}}
"""


def build_report(F: dict, sections: list, figs: list, table: pd.DataFrame, source_lines: list, design: dict | None = None, brand: str = "ACSIS", title: str = "National climate report",
                 scope: str = "Kenyan counties", fig_after: dict | None = None) -> str:
    esc = html.escape
    body = [f"<h1>{esc(title)}</h1><p class='sub'>{F['n_ok']} of {F['n_total']} {esc(scope)}, baseline {F['b0']} to {F['b1']}. "
            f"Generated {datetime.now():%d %B %Y %H:%M} by {esc(brand)}.</p>"]
    slots = fig_after if fig_after is not None else {"Climate regimes": [f for _, f in figs[:3]], "Rainfall trends": [f for _, f in figs[3:4]]}
    first_fig = False
    for s in sections:
        body.append(f"<h2>{esc(s['title'])}</h2>")
        body += [f"<p>{esc(p)}</p>" for p in s["paras"]]
        if s["items"]:
            body.append("<ul>" + "".join(f"<li>{esc(i)}</li>" for i in s["items"]) + "</ul>")
        for fig in slots.get(s["title"], []):
            body.append(f"<div class='fig'>{fig.to_html(full_html=False, include_plotlyjs=not first_fig, config={'displayModeBar': False, 'responsive': True})}</div>")
            first_fig = True
    body.append("<h2>Table</h2>" + table.to_html(index=False, border=0, na_rep="", classes="t"))
    body.append("<div class='src'><b>Data sources.</b><ul>" + "".join(f"<li>{esc(l)}</li>" for l in source_lines) + "</ul></div>")
    from acsis.cms import fonts, themes
    d = design or themes.DEFAULT_THEME
    wm = ""
    if d.get("wm_enabled") and d.get("wm_report"):
        from acsis.cms import assets, store
        from acsis.ui import theme as T
        if d["wm_type"] == "image" and d.get("wm_image") and assets.registry().get(d["wm_image"]):
            f = store.asset_dir() / assets.registry()[d["wm_image"]]["file"]
            img, op = f"url(data:image/png;base64,{base64.b64encode(f.read_bytes()).decode()})", f"opacity:{d['wm_opacity']};"
        elif d.get("wm_text"):
            img, op = f"url(\"{T.watermark_svg(d['wm_text'], d['ink'], d['wm_opacity'], d['wm_size'], -20 if d['wm_position'] in ('tiled', 'center') else 0)}\")", ""
        else:
            img, op = "", ""
        if img:
            pos = {"bottom-right": "right:16px;bottom:12px;", "bottom-left": "left:16px;bottom:12px;", "top-right": "right:16px;top:12px;", "top-left": "left:16px;top:12px;", "center": "left:50%;top:50%;transform:translate(-50%,-50%);"}
            geom = "inset:0;background-repeat:repeat;" if d["wm_position"] == "tiled" else f"{pos[d['wm_position']]}width:{d['wm_size'] * 2}px;height:{d['wm_size']}px;background-repeat:no-repeat;background-size:contain;"
            wm = f"body::after{{content:'';position:fixed;pointer-events:none;z-index:9;{geom}background-image:{img};{op}}}"
    css = CSS % {"faces": _face(d["font_body"]) + _face(d["font_heading"]), "ink": d["ink"], "ink2": d["ink2"], "primary": d["primary"], "bgfrom": d["bg_from"], "bgto": d["bg_to"],
                 "sans": fonts.stack(d["font_body"]), "serif": fonts.stack(d["font_heading"])} + wm
    return f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{esc(brand)} national climate report</title><style>{css}</style></head><body><main>{''.join(body)}</main></body></html>"
