"""Design tokens, global CSS and the shared Plotly template ('Blue glass'): frosted translucent panels over a layered sky-and-water
background. Text always sits on glass panels with at least 4.5:1 contrast; users who reduce transparency get solid panels."""
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

PAPER, PANEL, SIDEBAR, RULE = "#DCEBF6", "#F4F9FD", "#E6F0F8", "rgba(11,37,64,0.14)"
INK, INK2 = "#0B2540", "#33506B"
FOREST = "#0B5A8F"                       # primary (ocean blue); name kept so existing charts keep working
RAIN, RAIN_LT = "#1F78C1", "#A8D1F0"
HEAT, HEAT_DK = "#B9822C", "#8A5E14"
LEAF, LATERITE = "#4F8F58", "#A2452B"
SOIL = {"clay": "#8A4B33", "silt": "#C7A36A", "sand": "#E8D8AE"}
LEVEL_COLOUR = {-1: "#66746C", 0: "#4F7F43", 1: "#98690A", 2: "#C2601F", 3: "#A8322B"}
LEVEL_NAME = {-1: "Not assessed", 0: "Normal", 1: "Watch", 2: "Warning", 3: "Emergency"}
SRC_COLOURS = [RAIN, HEAT, LEAF, LATERITE, "#6F5BA8"]
SANS = "Public Sans, Segoe UI, Helvetica, Arial, sans-serif"
SERIF = "Newsreader, Georgia, Times New Roman, serif"
GRID = "#C7DCEC"



def _mix_hex(a: str, b: str, w: float) -> str:
    """w of colour a mixed with colour b."""
    ca, cb = [int(a[k:k + 2], 16) for k in (1, 3, 5)], [int(b[k:k + 2], 16) for k in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(round(w * x + (1 - w) * y) for x, y in zip(ca, cb))


def _template():
    pio.templates["acsis"] = go.layout.Template(layout=dict(
        font=dict(family=SANS, color=INK, size=13), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        colorway=SRC_COLOURS, xaxis=dict(gridcolor=GRID, linecolor="#AFC8DD", zeroline=False, ticks="outside", tickcolor="#AFC8DD", automargin=True),
        yaxis=dict(gridcolor=GRID, linecolor="#AFC8DD", zeroline=False, automargin=True),
        hoverlabel=dict(font_family=SANS, bgcolor=PANEL, bordercolor="#AFC8DD", font_color=INK),
        legend=dict(orientation="h", y=-0.24, x=0, yanchor="top", font=dict(size=12)), margin=dict(l=18, r=18, t=56, b=14)))
    pio.templates.default = "acsis"


def apply(t: dict | None = None) -> dict:
    """Load the saved design (or use the given one) and update the colour and font tokens that charts read at draw time."""
    global INK, INK2, FOREST, RAIN, RAIN_LT, HEAT, HEAT_DK, LEAF, LATERITE, SRC_COLOURS, SANS, SERIF
    from acsis.cms import fonts, themes
    t = t or themes.load()
    INK, INK2, FOREST, RAIN, HEAT, LEAF, LATERITE = t["ink"], t["ink2"], t["primary"], t["rain"], t["heat"], t["leaf"], t["laterite"]
    RAIN_LT, HEAT_DK = _mix_hex(RAIN, "#FFFFFF", 0.35), _mix_hex(HEAT, "#000000", 0.72)
    SRC_COLOURS = [RAIN, HEAT, LEAF, LATERITE, "#6F5BA8"]
    SANS, SERIF = fonts.stack(t["font_body"]), fonts.stack(t["font_heading"])
    _template()
    return t


_template()


def build_css(t: dict, base: str = "") -> str:
    """Complete stylesheet for a validated design dictionary. base prefixes asset URLs (empty in the app, absolute in the admin preview)."""
    from acsis.cms import assets, fonts
    INK, INK2, FOREST, HEAT, LEAF, LATERITE = t["ink"], t["ink2"], t["primary"], t["heat"], t["leaf"], t["laterite"]
    op, op2 = t["glass_opacity"], min(0.95, t["glass_opacity"] + 0.18)
    rop, R = min(0.95, t["glass_opacity"] + 0.24), t["radius"]
    face = fonts.font_face_css([t["font_body"], t["font_heading"]], base)
    SANS, SERIF = fonts.stack(t["font_body"]), fonts.stack(t["font_heading"])
    bg_rule, bg_layer = _background(t, base)
    wm_rule = _watermark(t, base)
    return f"""<style>
{face}
:root {{--glass:rgba(255,255,255,{op}); --glass2:rgba(255,255,255,{op2}); --raised:rgba(255,255,255,{rop}); --edge:rgba(11,37,64,.09); --blur:blur({t['glass_blur']}px) saturate(1.2);
  --r:{R}px; --r-lg:{R + 4}px; --r-sm:{max(R - 4, 4)}px; --font-body:{SANS}; --font-head:{SERIF}; --rule:rgba(11,37,64,.12);
  --rain:{t['rain']}; --heat:{t['heat']}; --leaf:{t['leaf']};
  --s1:4px; --s2:8px; --s3:12px; --s4:16px; --s5:24px; --s6:32px; --s7:48px;
  --lift:0 1px 2px rgba(11,37,64,.05), 0 6px 20px rgba(11,37,64,.05); --ease:cubic-bezier(.2,.8,.2,1);}}
.stApp {{font-variant-numeric:tabular-nums;}}
h1, h2, h3, h4, .mast p {{font-optical-sizing:auto;}}
.stApp button:focus-visible, .stApp [role="tab"]:focus-visible, .stApp input:focus-visible, .stApp a:focus-visible, .stApp [role="slider"]:focus-visible, .stApp [data-baseweb="select"]:focus-within {{outline:2px solid {FOREST}; outline-offset:2px;}}
.stApp {{isolation:isolate; {bg_rule}}}
{bg_layer}{wm_rule}
html, body, .stApp, .stApp p, .stApp li, .stApp label, .stApp button, .stApp input, .stApp textarea, .stApp td, .stApp th, .stApp span, [data-baseweb="select"], [data-baseweb="popover"], [role="tab"] {{font-family:var(--font-body);}}
h1, h2, h3, h4, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h1 span, .stApp h2 span, .stApp h3 span, .stApp h4 span {{font-family:var(--font-head) !important;}}
.stApp [data-testid="stIconMaterial"], .stApp .material-symbols-rounded, .stApp [class*="material-symbols" i] {{font-family:"Material Symbols Rounded" !important;}}
[data-testid="stHeader"] {{background:transparent;}}
.block-container {{padding-top:1.6rem; max-width:1320px;}}
[data-testid="stSidebar"] {{background:var(--glass) !important; backdrop-filter:var(--blur); -webkit-backdrop-filter:var(--blur); border-right:1px solid var(--edge) !important;}}
[data-testid="stSidebar"] .block-container {{padding-top:1.2rem;}}
[data-testid="stSidebar"] h4 {{font-size:1.12rem; margin:1.1rem 0 .2rem 0;}}
h1,h2,h3,h4 {{font-family:var(--font-head); font-weight:500; letter-spacing:-0.005em; color:{INK};}}
h3 {{font-size:1.55rem; margin-top:1.6rem;}}
[data-testid="stHeaderActionElements"] {{display:none;}}
/* glass surfaces */
[data-testid="stPlotlyChart"], [data-testid="stDataFrame"], [data-testid="stExpander"] {{background:var(--raised); border:1px solid var(--edge); border-radius:var(--r); box-shadow:var(--lift); padding:0; overflow:hidden;}}
[data-testid="stExpander"] {{padding:0;}}
.stTabs [role="tablist"] {{background:var(--glass); border:1px solid var(--edge); border-radius:var(--r-sm); padding:var(--s1); gap:var(--s1); backdrop-filter:var(--blur); -webkit-backdrop-filter:var(--blur);}}
.stTabs [role="tab"] {{font-size:1rem; padding:var(--s2) var(--s4); min-height:40px; border-radius:calc(var(--r-sm) - 2px); color:{INK2}; transition:background .15s var(--ease), color .15s var(--ease);}}
.stTabs [role="tab"]:hover {{background:rgba(11,37,64,.05);}}
.stTabs [role="tab"][aria-selected="true"] {{font-weight:600; color:{FOREST}; background:var(--raised);}}
.stTabs [data-baseweb="tab-highlight"] {{background:{FOREST}; height:3px; border-radius:3px;}}
.stTabs [data-baseweb="tab-border"] {{display:none;}}
.stButton > button, .stDownloadButton > button {{background:var(--raised); border:1px solid var(--edge); border-radius:var(--r-sm); color:{INK}; min-height:40px; transition:background .15s var(--ease), border-color .15s var(--ease), transform .1s var(--ease);}}
.stButton > button:hover, .stDownloadButton > button:hover {{background:#fff; border-color:{FOREST}; color:{FOREST};}}
.stButton > button:active, .stDownloadButton > button:active {{transform:scale(.97);}}
.stButton > button[kind="primary"] {{background:{FOREST}; color:#fff; border:1px solid {FOREST};}}
.stButton > button[kind="primary"]:hover {{background:{FOREST}; color:#fff; filter:brightness(1.1);}}
[data-baseweb="select"] > div, [data-baseweb="input"] > div, [data-baseweb="base-input"] {{background:var(--raised) !important; border-color:var(--edge) !important; border-radius:var(--r-sm) !important;}}
.brand {{font-family:var(--font-head); font-size:1.7rem; font-weight:600; line-height:1; color:{FOREST};}}
.brand small {{display:block; font-family:var(--font-body); font-size:.78rem; font-weight:400; color:{INK2}; margin-top:.35rem; line-height:1.3;}}
.mast h1 {{font-size:clamp(2.6rem, 6vw, 4.6rem); line-height:1; margin:.1rem 0 .55rem 0; padding:0; font-weight:500;}}
.mast p {{font-family:var(--font-head); font-size:1.28rem; line-height:1.5; color:{INK2}; max-width:62ch; margin:0 0 .4rem 0;}}
.mast p b {{color:{INK}; font-weight:600;}}
.mast {{margin-bottom:.9rem;}}
.ledger {{margin:0; padding:var(--s2) var(--s5); background:var(--raised); border:1px solid var(--edge); border-radius:var(--r); box-shadow:var(--lift);}}
.ledger div {{border-top:1px solid var(--rule); padding:var(--s3) 0;}}
.ledger div:first-child {{border-top:0;}}
.ledger dt {{font-size:.86rem; color:{INK2}; margin:0;}}
.ledger dd {{margin:.05rem 0 0 0; font-family:var(--font-head); font-size:1.5rem; line-height:1.2; color:{INK};}}
.ledger dd.long {{font-size:1.08rem; line-height:1.35;}}
.ledger dd .nt {{display:block; font-family:var(--font-body); font-size:.8rem; color:{INK2}; margin-top:.12rem;}}
.note, .warn, .welcome {{background:var(--raised); border:1px solid var(--edge); border-left:3px solid {FOREST}; border-radius:var(--r-sm); padding:var(--s3) var(--s4); margin:var(--s3) 0; color:{INK2}; font-size:.88rem;}}
.warn {{border-left-color:{HEAT}; color:{INK};}}
.welcome {{padding:var(--s3) var(--s4); margin:0 0 var(--s2) 0; font-size:.95rem;}}
.welcome .w1 {{font-family:var(--font-head); font-size:1.55rem; line-height:1.25; color:{INK}; margin:0 0 .3rem 0;}}
.welcome p {{margin:.15rem 0; color:{INK2}; max-width:80ch;}}
.src {{border-top:1px solid var(--rule); margin-top:1.6rem; padding-top:.6rem; color:{INK2}; font-size:.8rem; max-width:110ch;}}
.ribbon {{display:grid; grid-template-columns:repeat(4, 1fr); background:var(--raised); border:1px solid var(--edge); border-radius:var(--r); margin:var(--s4) 0 var(--s5) 0; box-shadow:var(--lift); overflow:hidden;}}
.sig {{padding:var(--s4) var(--s5) var(--s5) var(--s5); border-left:1px solid var(--rule);}}
.sig:first-child {{border-left:0;}}
.sig .nm {{font-size:.9rem; color:{INK2};}}
.sig .lv {{font-family:var(--font-head); font-size:2.1rem; line-height:1.1; color:var(--c); margin:.15rem 0 .5rem 0;}}
.sig .meter {{display:flex; gap:4px; margin-bottom:.6rem;}}
.sig .meter i {{height:6px; flex:1; background:rgba(11,37,64,.12); border-radius:3px;}}
.sig .meter i.on {{background:var(--c);}}
.sig .val {{font-size:.92rem; color:{INK};}}
.sig .dt {{font-size:.76rem; color:{INK2}; margin-top:.35rem; line-height:1.4;}}
.pill {{display:inline-block; font-size:.78rem; color:{INK2}; border:1px solid var(--edge); border-radius:6px; padding:2px var(--s2); margin:0 var(--s1) var(--s1) 0; background:var(--raised);}}
.headline {{font-family:var(--font-head); font-size:1.35rem; line-height:1.45; color:{INK}; max-width:70ch; margin:.2rem 0 1rem 0;}}
.report p, .report li {{font-size:1.02rem; max-width:80ch; line-height:1.6;}}
.report h3 {{font-size:1.4rem; margin-top:1.6rem;}}
/* loading screen */
.splash {{background:var(--glass); border:1px solid var(--edge); border-radius:var(--r-lg); box-shadow:var(--lift); padding:var(--s5) var(--s6); backdrop-filter:var(--blur); -webkit-backdrop-filter:var(--blur);}}
.splash .hello {{font-family:var(--font-head); font-size:clamp(3rem, 7vw, 4.8rem); line-height:1; color:{FOREST}; font-weight:500;}}
.splash h2 {{font-size:1.5rem; margin:.9rem 0 .2rem 0; border:0; padding:0;}}
.splash .lead {{font-family:var(--font-head); font-size:1.25rem; color:{INK2}; margin:.2rem 0 1.2rem 0; line-height:1.45;}}
.splash .pct {{font-family:var(--font-head); font-size:2.8rem; line-height:1; color:{INK}; margin-bottom:.4rem;}}
.splash .bar {{height:8px; background:rgba(11,37,64,.12); border-radius:4px; overflow:hidden;}}
.splash .bar i {{display:block; width:100%; height:100%; background:{FOREST}; border-radius:4px; transform-origin:left; transition:transform .25s var(--ease);}}
.splash .eta {{color:{INK2}; margin:.55rem 0 0 0; font-size:.95rem;}}
.splash .wait {{margin-top:.8rem; font-size:.95rem; color:{INK}; background:rgba(242,179,61,.16); border:1px solid rgba(185,130,44,.35); border-radius:var(--r-sm); padding:.55rem .8rem;}}
.splash ul {{list-style:none; padding-inline-start:0 !important; margin:1.1rem 0 0 0 !important;}}
.splash li {{display:flex; justify-content:space-between; gap:1rem; border-top:1px solid var(--rule); padding:.55rem 0; font-size:.95rem;}}
.splash li:last-child {{border-bottom:1px solid var(--rule);}}
.splash li .st {{color:{INK2}; text-align:right;}}
.splash li .st::before {{content:""; display:inline-block; width:.5rem; height:.5rem; border-radius:50%; margin-right:.5rem; background:{INK2};}}
.splash li.running .st::before {{background:{HEAT};}} .splash li.done .st::before {{background:{LEAF};}} .splash li.failed .st::before {{background:{LATERITE};}}
.slide {{background:var(--glass); border:1px solid var(--edge); border-radius:var(--r-lg); box-shadow:var(--lift); overflow:hidden; backdrop-filter:var(--blur); -webkit-backdrop-filter:var(--blur);}}
.slide svg {{display:block; width:100%; height:auto;}}
.slide figure.ph {{margin:0; position:relative;}}
.slide figure.ph img {{display:block; width:100%; height:230px; object-fit:cover;}}
.slide figure.ph figcaption {{position:absolute; left:0; right:0; bottom:0; padding:.35rem .8rem; font-size:.72rem; color:#fff; background:linear-gradient(transparent, rgba(0,0,0,.62));}}
.slide figure.ph figcaption a {{color:#fff;}}
.slide a {{color:{FOREST};}}
.slide .txt {{padding:1.1rem 1.4rem 1.3rem 1.4rem;}}
.slide .kind {{display:inline-block; font-size:.8rem; color:{FOREST}; background:color-mix(in srgb, {FOREST} 10%, transparent); border-radius:6px; padding:2px var(--s2);}}
.slide h3 {{font-size:1.45rem; margin:.5rem 0 .35rem 0; line-height:1.2;}}
.slide p {{margin:.25rem 0; color:{INK}; font-size:.97rem; line-height:1.55;}}
.slide .adv {{border-left:3px solid {FOREST}; padding-left:.75rem; color:{INK2}; margin-top:.7rem;}}
.slide .srcl {{font-size:.76rem; color:{INK2}; margin-top:.7rem;}}
@property --n {{syntax:'<integer>'; initial-value:0; inherits:false;}}
.cu {{--n:var(--to); counter-reset:n var(--n);}}
.cu::after {{content:counter(n);}}
.sr {{position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); white-space:nowrap;}}
@media (prefers-reduced-motion: no-preference) {{
  @keyframes cu {{from {{--n:0;}} to {{--n:var(--to);}}}}
  @keyframes rise {{from {{opacity:0; transform:translateY(6px);}} to {{opacity:1; transform:none;}}}}
  @keyframes fadein {{from {{opacity:0;}} to {{opacity:1;}}}}
  @keyframes fall {{0% {{transform:translateY(-8px); opacity:0;}} 20% {{opacity:1;}} 100% {{transform:translateY(26px); opacity:0;}}}}
  @keyframes grow {{from {{transform:scaleY(0);}} to {{transform:scaleY(1);}}}}
  @keyframes drawsvg {{from {{stroke-dashoffset:320;}} to {{stroke-dashoffset:0;}}}}
  @keyframes fillx {{from {{transform:scaleX(0);}} to {{transform:scaleX(1);}}}}
  .cu {{animation:cu .9s var(--ease) both;}}
  .ledger > div {{animation:rise .35s var(--ease) both;}}
  .sig .meter i.on {{transform-origin:left; animation:fillx .5s var(--ease) both;}}
  [data-baseweb="tab-panel"] {{animation:fadein .25s ease both;}}
  [data-testid="stPlotlyChart"], [data-testid="stDataFrame"], .slide {{animation:fadein .35s ease both;}}
  .a-drop > *, path.a-drop {{animation:fall 1.7s ease-in infinite;}}
  .stripes i {{transform-origin:bottom; animation:grow .6s var(--ease) both; animation-delay:calc(var(--i) * 16ms);}}
  .a-grow {{transform-box:fill-box; transform-origin:bottom; animation:grow .7s var(--ease) both;}}
  .a-draw, .a-draw > * {{stroke-dasharray:320; animation:drawsvg 1.4s ease-out both;}}
}}
@media (max-width: 700px) {{.hero .sun {{display:none;}} .stripes {{height:56px;}} .stripes-meta .stripes-sum {{display:none;}} .block-container {{padding-top:3.6rem;}} .stButton > button, .stDownloadButton > button, .stTabs [role="tab"] {{min-height:44px;}}}}
@media (max-width: 900px) {{.ribbon {{grid-template-columns:1fr 1fr;}} .sig:nth-child(3) {{border-left:0;}}}}
@media (max-width: 560px) {{.ribbon {{grid-template-columns:1fr;}} .sig {{border-left:0; border-top:1px solid var(--rule);}} .sig:first-child {{border-top:0;}}}}
[data-testid="stMetricValue"] {{font-family:var(--font-head);}}
/* climate hero: sky to horizon, a sun in the theme's heat colour, hills in its vegetation colour, and the warming stripes */
.hero {{position:relative; overflow:hidden; border:1px solid var(--edge); border-radius:var(--r-lg); padding:var(--s5) var(--s5) 0 var(--s5); margin:0 0 var(--s4) 0;
  background:linear-gradient(180deg, color-mix(in srgb, var(--rain) 24%, #fff) 0%, color-mix(in srgb, var(--rain) 8%, #fff) 60%, color-mix(in srgb, var(--heat) 16%, #fff) 100%);}}
.hero .sun {{position:absolute; right:56px; top:20px; width:84px; height:84px; border-radius:50%; pointer-events:none;
  background:radial-gradient(circle, color-mix(in srgb, var(--heat) 45%, #FFC857) 0 34%, rgba(255, 200, 87, .38) 36% 62%, transparent 68%);}}
.hero .mast, .hero .stripes-wrap {{position:relative; z-index:1;}}
.hero .mast {{margin-bottom:var(--s4);}}
.stripes {{display:flex; height:72px; border-radius:var(--r-sm); overflow:hidden; box-shadow:0 0 0 1px var(--edge);}}
.stripes i {{flex:1; min-width:0;}}
.stripes-meta {{display:flex; justify-content:space-between; gap:var(--s3); font-size:.8rem; color:{INK2}; margin-top:var(--s2);}}
.stripes-meta .stripes-sum {{flex:1; text-align:center;}}
.stripes-legend {{display:flex; align-items:center; flex-wrap:wrap; gap:var(--s2); font-size:.78rem; color:{INK2}; margin-top:var(--s1);}}
.stripes-legend b {{display:block; width:120px; height:8px; border-radius:4px; background:linear-gradient(90deg, #2166AC, #F7F7F7, #B2182B);}}
.stripes-legend .stripes-note {{margin-left:var(--s3);}}
.hills {{display:block; width:calc(100% + 48px); height:56px; margin:var(--s3) -24px 0 -24px;}}
.hills .h1 {{fill:color-mix(in srgb, var(--leaf) 34%, transparent);}} .hills .h2 {{fill:color-mix(in srgb, var(--leaf) 60%, transparent);}}
/* one orchestrated moment: the climate curves draw in on the Overview hero */
@keyframes draw {{from {{stroke-dashoffset:2600;}} to {{stroke-dashoffset:0;}}}}
.st-key-hero .scatterlayer .js-line {{stroke-dasharray:2600; animation:draw 1.5s ease-out both;}}
@media (prefers-reduced-motion: reduce) {{.st-key-hero .scatterlayer .js-line, .slide {{animation:none; stroke-dasharray:none;}} .splash .bar i, .stButton > button, .stTabs [role="tab"] {{transition:none;}}}}
/* accessibility: solid panels when the user asks for less transparency or the browser cannot blur */
@media (prefers-reduced-transparency: reduce) {{:root {{--glass:rgba(255,255,255,.96); --glass2:#fff; --blur:none;}} [data-testid="stSidebar"] {{background:#EEF5FB !important;}}}}
@supports not ((backdrop-filter: blur(1px)) or (-webkit-backdrop-filter: blur(1px))) {{:root {{--glass:rgba(255,255,255,.88); --glass2:rgba(255,255,255,.94);}} [data-testid="stSidebar"] {{background:#EEF5FB !important;}}}}
</style>"""


def _hex_rgb(h: str) -> str:
    return ",".join(str(int(h[i:i + 2], 16)) for i in (1, 3, 5))


def _background(t: dict, base: str):
    """(css for .stApp, css for the optional photo layer)."""
    if t["bg_mode"] == "solid":
        return f"background:{t['bg_solid']};", ""
    if t["bg_mode"] == "image" and t["bg_image"]:
        from acsis.cms import assets
        u = assets.url(t["bg_image"])
        if u:
            rgb = _hex_rgb(t["bg_tint"])
            return f"background:{t['bg_solid']};", (
                f".stApp::before {{content:''; position:fixed; inset:-{t['bg_blur'] * 2}px; z-index:-1; pointer-events:none; "
                f"background:linear-gradient(rgba({rgb},{t['bg_overlay']}), rgba({rgb},{t['bg_overlay']})), url('{base}{u}') center/cover no-repeat; filter:blur({t['bg_blur']}px);}}\n")
    glow = (f"radial-gradient(900px 620px at 6% -8%, {t['bg_blob1']} 0%, transparent 62%), radial-gradient(800px 560px at 96% 4%, {t['bg_blob2']} 0%, transparent 58%), "
            f"radial-gradient(1000px 760px at 78% 112%, {t['bg_blob3']} 0%, transparent 62%), ") if t.get("bg_glow") else ""
    return f"background:{glow}linear-gradient(180deg, {t['bg_from']} 0%, {t['bg_to']} 100%); background-attachment:fixed;", ""


def watermark_svg(text: str, ink: str, opacity: float, size: int, rotate: int = -20) -> str:
    """Self-contained SVG tile (text already restricted to safe characters by cms.themes). The font size shrinks so the text always fits."""
    import urllib.parse
    w, h = max(size * 2, 200), max(size, 100)
    fs = max(10, min(size // 3, int(w * 0.9 / (0.62 * max(len(text), 1)))))
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}'><text x='50%' y='55%' text-anchor='middle' font-family='Segoe UI, Arial, sans-serif' "
           f"font-weight='600' font-size='{fs}' fill='{ink}' fill-opacity='{opacity}' transform='rotate({rotate} {w // 2} {h // 2})'>{text}</text></svg>")
    return "data:image/svg+xml," + urllib.parse.quote(svg)


def _watermark(t: dict, base: str) -> str:
    if not t["wm_enabled"]:
        return ""
    pos = {"bottom-right": "right:24px; bottom:18px;", "bottom-left": "left:24px; bottom:18px;", "top-right": "right:24px; top:70px;", "top-left": "left:24px; top:70px;",
           "center": "left:50%; top:50%; transform:translate(-50%,-50%);"}
    size = t["wm_size"]
    if t["wm_type"] == "image" and t["wm_image"]:
        from acsis.cms import assets
        u = assets.url(t["wm_image"])
        if not u:
            return ""
        img, op = f"url('{base}{u}')", f"opacity:{t['wm_opacity']};"
        tile = f"background-size:{size}px auto;"
    else:
        if not t["wm_text"]:
            return ""
        img, op = f"url(\"{watermark_svg(t['wm_text'], t['ink'], t['wm_opacity'], size, -20 if t['wm_position'] in ('tiled', 'center') else 0)}\")", ""
        tile = f"background-size:{size * 2}px auto;"
    if t["wm_position"] == "tiled":
        geom = f"position:fixed; inset:0; background-repeat:repeat; {tile}"
    else:
        geom = f"position:fixed; {pos[t['wm_position']]} width:{size * (1 if t['wm_type'] == 'image' else 2)}px; height:{size}px; background-repeat:no-repeat; background-size:contain; background-position:center;"
    return f".stApp::after {{content:''; z-index:99999; pointer-events:none; {geom} background-image:{img}; {op}}}\n"


def inject(t: dict | None = None) -> dict:
    t = apply(t)
    st.markdown(build_css(t), unsafe_allow_html=True)
    return t


def show(fig, key=None, **kw):
    st.plotly_chart(fig, theme=None, width="stretch", key=key, **kw)


def titled(fig, title, h=340):
    fig.update_layout(title=dict(text=title, font=dict(family=SERIF, size=19, color=INK), x=0, xanchor="left"), height=h)
    return fig
