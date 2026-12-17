"""Original climate illustrations as inline SVG (no external images, no licensing, works offline). Blue climate palette."""
B1, B2, B3, B4, B5 = "#0B5A8F", "#1F78C1", "#5BB0E6", "#A8D1F0", "#E3F1FB"
SUN, SOIL, LEAF, INK = "#F2B33D", "#8A5A3C", "#4F8F58", "#0B2540"


def _svg(title: str, body: str) -> str:
    return (f'<svg viewBox="0 0 360 220" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{title}"><title>{title}</title>'
            f'<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{B4}"/><stop offset="1" stop-color="{B5}"/></linearGradient></defs>'
            f'<rect width="360" height="220" rx="14" fill="url(#sky)"/>{body}</svg>')


def greenhouse() -> str:
    return _svg("Sunlight warms the Earth and greenhouse gases hold some of the heat in", f'''
<circle cx="52" cy="46" r="24" fill="{SUN}"/><g stroke="{SUN}" stroke-width="3" stroke-linecap="round"><path d="M52 8v10M52 74v10M14 46h10M80 46h10M25 19l7 7M72 66l7 7M25 73l7-7M72 26l7-7"/></g>
<path d="M0 150 Q180 112 360 150 L360 220 L0 220Z" fill="{B1}"/><path d="M0 168 Q180 132 360 168 L360 220 L0 220Z" fill="{LEAF}" opacity=".85"/>
<path d="M0 96 Q180 60 360 96" fill="none" stroke="{B3}" stroke-width="16" stroke-linecap="round" opacity=".55"/>
<g fill="none" stroke-width="3" stroke-linecap="round"><path d="M86 66 L150 140" stroke="{SUN}"/><path d="M144 134 l6 6 -9 1" stroke="{SUN}"/>
<path d="M190 138 Q214 108 236 96" stroke="{B1}" stroke-dasharray="1 7"/><path d="M236 96 Q252 112 262 142" stroke="{B1}" stroke-dasharray="1 7"/><path d="M290 140 L318 70" stroke="{B1}"/><path d="M312 74 l6 -6 2 9" stroke="{B1}"/></g>
<text x="214" y="58" font-size="11" fill="{B1}" font-family="Public Sans, Segoe UI, sans-serif">greenhouse gases</text>''')


def drought() -> str:
    return _svg("A hot sun over cracked, dry soil with a thermometer", f'''
<circle cx="288" cy="48" r="30" fill="{SUN}"/><g stroke="{SUN}" stroke-width="3" stroke-linecap="round"><path d="M288 4v10M288 82v10M244 48h10M322 48h10M257 17l7 7M312 72l7 7M257 79l7-7M312 24l7-7"/></g>
<path d="M0 138 L360 138 L360 220 L0 220Z" fill="{SOIL}"/><path d="M0 138 L360 138" stroke="#6E4528" stroke-width="3"/>
<g class="a-draw" stroke="#4E2F1B" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="M40 138 L56 162 L44 184 L66 206"/><path d="M56 162 L90 170"/><path d="M150 138 L138 164 L162 188 L150 214"/><path d="M162 188 L196 192"/><path d="M250 138 L266 170 L244 196"/><path d="M266 170 L300 176 L318 210"/></g>
<rect x="76" y="40" width="14" height="76" rx="7" fill="#fff" stroke="{B1}" stroke-width="3"/><circle cx="83" cy="124" r="12" fill="#D1432F" stroke="{B1}" stroke-width="3"/><rect class="a-grow" x="80" y="62" width="6" height="58" rx="3" fill="#D1432F"/>
<g stroke="{B1}" stroke-width="2"><path d="M96 56h8M96 72h8M96 88h8"/></g>''')


def seasons() -> str:
    bars = [10, 14, 34, 60, 48, 18, 10, 9, 12, 30, 44, 20]
    rects = "".join(f'<rect class="a-grow" style="animation-delay:{i * 0.07:.2f}s" x="{30 + i * 25}" y="{170 - h * 1.6}" width="18" height="{h * 1.6}" rx="3" fill="{B2 if 2 <= i <= 4 or 9 <= i <= 11 else B3}" opacity=".9"/>' for i, h in enumerate(bars))
    return _svg("An illustration of two rainy seasons in a year", f'''
<g fill="#fff" opacity=".95"><ellipse cx="90" cy="40" rx="30" ry="14"/><ellipse cx="112" cy="34" rx="22" ry="12"/><ellipse cx="270" cy="52" rx="28" ry="13"/><ellipse cx="290" cy="46" rx="20" ry="11"/></g>
<g class="a-drop" stroke="{B1}" stroke-width="3" stroke-linecap="round"><path d="M82 62l-4 12M96 62l-4 12M110 62l-4 12M262 70l-4 12M276 70l-4 12M290 70l-4 12"/></g>
{rects}<path d="M20 170H340" stroke="{B1}" stroke-width="2"/>
<g font-size="11" fill="{B1}" font-family="Public Sans, Segoe UI, sans-serif" text-anchor="middle"><text x="130" y="192">Long rains</text><text x="305" y="192">Short rains</text></g>''')


def heavy_rain() -> str:
    drops = "".join(f'<path class="a-drop" style="animation-delay:{(i % 5) * 0.28:.2f}s" d="M{50 + i * 22} {96 + (i % 3) * 8} l-6 18" stroke="{B2}" stroke-width="3" stroke-linecap="round"/>' for i in range(13))
    return _svg("A dark cloud with heavy rain over a rising river", f'''
<g fill="#5C7C99"><ellipse cx="120" cy="58" rx="56" ry="26"/><ellipse cx="170" cy="46" rx="48" ry="26"/><ellipse cx="226" cy="60" rx="52" ry="24"/><ellipse cx="176" cy="68" rx="76" ry="20"/></g>
{drops}<path d="M0 168 L360 168 L360 220 L0 220Z" fill="{LEAF}" opacity=".8"/>
<path d="M-80 182 Q-40 170 0 182 T80 182 T160 182 T240 182 T320 182 T400 182 L400 220 L-80 220Z" fill="{B2}"/><path d="M-80 198 Q-40 188 0 198 T80 198 T160 198 T240 198 T320 198 T400 198 L400 220 L-80 220Z" fill="{B1}"/>
<g><path d="M278 168 L304 144 L330 168Z" fill="#C58A5B"/><rect x="284" y="168" width="40" height="12" fill="#E9D3B7"/></g>''')


def warning() -> str:
    return _svg("A radio tower sending an early warning signal to homes", f'''
<g stroke="{B1}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" fill="none"><path d="M120 190 L150 60 L180 190"/><path d="M132 140 H168"/><path d="M138 108 H162"/></g><circle cx="150" cy="52" r="7" fill="{SUN}"/>
<g fill="none" stroke="{B2}" stroke-width="3" stroke-linecap="round"><path d="M126 30 Q150 6 174 30"/><path d="M108 40 Q150 -2 192 40"/><path d="M92 50 Q150 -12 208 50"/></g>
<g><path d="M236 190 V150 L262 126 L288 150 V190Z" fill="#fff" stroke="{B1}" stroke-width="3"/><rect x="254" y="164" width="16" height="26" fill="{B3}"/><path d="M296 190 V160 L316 142 L336 160 V190Z" fill="#fff" stroke="{B1}" stroke-width="3"/><rect x="310" y="172" width="12" height="18" fill="{B3}"/></g>
<path d="M0 190 H360 V220 H0Z" fill="{LEAF}" opacity=".85"/>''')


def soil_water() -> str:
    return _svg("Soil layers with mulch on top, roots and stored water", f'''
<rect x="0" y="92" width="360" height="128" fill="{SOIL}"/><rect x="0" y="136" width="360" height="84" fill="#6E4528"/><rect x="0" y="178" width="360" height="42" fill="#4E2F1B"/>
<path d="M0 92 H360" stroke="{LEAF}" stroke-width="8"/><path d="M12 88 q12 -10 24 0 q12 -10 24 0 q12 -10 24 0 q12 -10 24 0 q12 -10 24 0 q12 -10 24 0 q12 -10 24 0 q12 -10 24 0 q12 -10 24 0 q12 -10 24 0" stroke="#C9A24B" stroke-width="5" fill="none" stroke-linecap="round"/>
<g stroke="{LEAF}" stroke-width="4" stroke-linecap="round" fill="none"><path d="M180 84 V30"/><path d="M180 60 Q158 54 150 36"/><path d="M180 50 Q202 44 210 26"/></g>
<g class="a-draw" stroke="#D9C4A6" stroke-width="3" fill="none" stroke-linecap="round"><path d="M180 92 V150"/><path d="M180 112 Q150 122 138 148"/><path d="M180 116 Q212 126 224 156"/><path d="M180 138 Q168 160 170 176"/></g>
<g fill="{B3}" opacity=".9"><path d="M70 120 q6 -12 12 0 a6 6 0 1 1 -12 0z"/><path d="M286 134 q6 -12 12 0 a6 6 0 1 1 -12 0z"/><path d="M110 164 q6 -12 12 0 a6 6 0 1 1 -12 0z"/><path d="M262 172 q6 -12 12 0 a6 6 0 1 1 -12 0z"/></g>
<text x="12" y="20" font-size="11" fill="{B1}" font-family="Public Sans, Segoe UI, sans-serif">mulch keeps water in</text>''')


ART = {"greenhouse": greenhouse, "drought": drought, "seasons": seasons, "heavy_rain": heavy_rain, "warning": warning, "soil_water": soil_water}
