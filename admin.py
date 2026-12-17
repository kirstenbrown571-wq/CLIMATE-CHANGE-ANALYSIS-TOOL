"""ACSIS administration: facts and slides, media library, stations, design, site text, backups.
Run:  python -m streamlit run admin.py --server.port 8502      (the public app runs on its own port and reads the same content)"""
import html
import json
import time
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from acsis.cms import assets, auth, backup, fonts, site as cms_site, slides as cms_slides, stations as cms_stations, store, themes
from acsis.data import geo, manual
from acsis.data.standard import STANDARD
from acsis.geo import maps
from acsis.ui import illustrations, panels, progress, theme

st.set_page_config(page_title="ACSIS administration", layout="wide")
theme.inject(themes.DEFAULT_THEME)          # the admin screens always use the stable default look; only previews use the draft design
ss = st.session_state
st.markdown("<style>.admin-note{font-size:.85rem;color:#33506B}</style>", unsafe_allow_html=True)


def flash(msg: str, kind: str = "success"):
    ss["_flash"] = (kind, msg)


def show_flash():
    if ss.get("_flash"):
        kind, msg = ss.pop("_flash")
        {"success": st.success, "error": st.error, "warning": st.warning}.get(kind, st.info)(msg)


def preview(t: dict, inner: str, height: int = 560):
    css = theme.build_css(t, base="/app/static/")          # absolute path: the preview lives in an iframe
    doc = f'<!doctype html><html><head><meta charset="utf-8">{css}<style>body{{margin:0;padding:18px;min-height:100vh}}</style></head><body class="stApp">{inner}</body></html>'
    # Only HTML generated here is passed: colours, fonts and watermark text are validated, and slide text is escaped. Never pass uploaded or typed HTML.
    if hasattr(st, "iframe"):
        st.iframe(doc, height=height)
    else:
        components.html(doc, height=height, scrolling=True)


# slide actions run as callbacks (before the page redraws), so they may change the selected slide
def _save_slide(clean, new, pick, lst):
    out = list(lst)
    if new:
        out.append(clean)
        ss["slide_pick"] = len(out)
    else:
        out[pick - 1] = clean
    cms_slides.save(out)
    flash("Slide saved.")


def _move_slide(lst, pick, delta):
    j = pick - 1 + delta
    lst[pick - 1], lst[j] = lst[j], lst[pick - 1]
    cms_slides.save(lst)
    ss["slide_pick"] = pick + delta


def _dup_slide(lst, pick, clean):
    cms_slides.save(lst[:pick] + [dict(clean, id="", title=clean["title"] + " (copy)")] + lst[pick:])
    ss["slide_pick"] = pick + 1
    flash("Slide duplicated.")


def _del_slide(lst, pick):
    cms_slides.save(lst[:pick - 1] + lst[pick:])
    ss["slide_pick"] = 0
    flash("Slide deleted.")


def _reset_slides():
    cms_slides.save(cms_slides.defaults())
    ss.pop("confirm_reset_slides", None)
    ss["slide_pick"] = 0
    flash("Defaults restored.")


# ---------------------------------------------------------------- authentication
IDLE_LIMIT_S = 60 * 60
if ss.get("admin_ok") and time.time() - ss.get("admin_seen", 0) > IDLE_LIMIT_S:      # sessions expire after an hour without activity
    ss["admin_ok"], ss["_expired"] = False, True
st.markdown('<div class="brand">ACSIS<small>Administration</small></div>', unsafe_allow_html=True)
if not auth.is_configured():
    st.markdown("### Create the administrator password")
    st.caption(f"First run. Use at least {auth.MIN_LEN} characters. You can also set the ACSIS_ADMIN_PASSWORD environment variable instead.")
    with st.form("setup"):
        a, b = st.text_input("New password", type="password"), st.text_input("Repeat password", type="password")
        if st.form_submit_button("Create password", type="primary"):
            if a != b:
                st.error("The two passwords do not match.")
            else:
                try:
                    auth.set_password(a)
                    ss["admin_ok"] = True
                    ss["admin_seen"] = time.time()
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
    st.stop()
if not ss.get("admin_ok"):
    st.markdown("### Sign in")
    if ss.pop("_expired", False):
        st.info("You were signed out after an hour of inactivity.")
    with st.form("login"):
        pw = st.text_input("Administrator password", type="password")
        if st.form_submit_button("Sign in", type="primary"):
            ok, msg = auth.verify(pw)
            if ok:
                ss["admin_ok"] = True
                ss["admin_seen"] = time.time()
                st.rerun()
            st.error(msg)
    st.stop()

ss["admin_seen"] = time.time()
SECTIONS = ["Overview", "Facts and slides", "Media library", "Stations", "Design", "Site text", "Backups and security"]
with st.sidebar:
    st.markdown('<div class="brand">ACSIS<small>Administration</small></div>', unsafe_allow_html=True)
    section = st.radio("Section", SECTIONS, label_visibility="collapsed", key="admin_section")
    st.caption("Changes are saved to the shared content store and appear on the public app at its next page load. Nothing needs restarting.")
    if st.button("Sign out"):
        ss.clear()
        st.rerun()
show_flash()
live = themes.load()

# ================================================================ Overview
if section == "Overview":
    st.markdown("### Overview")
    sl, reg, stn = cms_slides.load(), assets.registry(), cms_stations.list_stations()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Slides shown", f"{sum(s['enabled'] for s in sl)} of {len(sl)}")
    c2.metric("Photos", len(assets.list_assets("photo")))
    c3.metric("Stations active", f"{sum(s['status'] == 'active' for s in stn)} of {len(stn)}")
    c4.metric("Media size", f"{sum(m['bytes'] for m in reg.values()) / 1e6:.1f} MB")
    problems = []
    if not any(s["enabled"] for s in sl):
        problems.append("No slide is enabled, so the loading screen shows progress only.")
    problems += [f"Photo '{m['name']}' has no alt text in the library (you must give one when using it in a slide)." for m in assets.list_assets("photo").values() if not m.get("alt")]
    problems += [f"Contrast: {p}" for p in themes.blocking_problems(live)]
    old = [s["title"] for s in sl if s.get("verified_on") and s["verified_on"] < str(date.today().replace(year=date.today().year - 1))]
    problems += [f"Fact '{t[:50]}' was last checked over a year ago." for t in old]
    st.markdown("#### Needs attention")
    for p in problems or ["Nothing needs attention."]:
        st.markdown(f"- {p}")
    st.markdown("#### Recent changes")
    st.dataframe(pd.DataFrame(store.read_audit(12)), hide_index=True, width="stretch")
    st.markdown('<div class="note">The public app and this admin app read the same content. Run the public app with <code>python -m streamlit run app.py</code> and this one with '
                '<code>python -m streamlit run admin.py --server.port 8502</code>. If admin is reachable from the internet, put it behind HTTPS and a network login as well as this password.</div>', unsafe_allow_html=True)

# ================================================================ Facts and slides
elif section == "Facts and slides":
    st.markdown("### Facts and slides")
    st.caption("These appear on the loading screen while data is collected. A climate fact must name its source; a photo needs alt text and a credit.")
    lst = cms_slides.load()
    titles = ["New slide"] + [f"{i + 1}. {'' if s['enabled'] else '(hidden) '}{s['title'][:60]}" for i, s in enumerate(lst)]
    pick = st.selectbox("Slide to edit", range(len(titles)), format_func=lambda i: titles[i], key="slide_pick")
    new = pick == 0
    cur = {"id": "", "enabled": True, "kind": "Climate fact", "title": "", "body": "", "advice": "", "source": "", "source_url": "", "verified_on": str(date.today()),
           "visual": {"type": "illustration", "key": "greenhouse"}} if new else dict(lst[pick - 1])
    k = f"sl{pick}_"
    left, right = st.columns([1.1, 1], gap="large")
    with left:
        cur["enabled"] = st.toggle("Show this slide", value=cur["enabled"], key=k + "en")
        cur["kind"] = st.radio("Type", cms_slides.KINDS, index=cms_slides.KINDS.index(cur["kind"]), horizontal=True, key=k + "kind")
        cur["title"] = st.text_input("Headline", cur["title"], max_chars=cms_slides.LIMITS["title"], key=k + "t")
        cur["body"] = st.text_area("Text", cur["body"], max_chars=cms_slides.LIMITS["body"], height=120, key=k + "b")
        cur["advice"] = st.text_area("What you can do (optional)", cur["advice"], max_chars=cms_slides.LIMITS["advice"], height=80, key=k + "a")
        cur["source"] = st.text_input("Source" + (" (required for a climate fact)" if cur["kind"] == "Climate fact" else ""), cur["source"], max_chars=200, key=k + "s")
        c1, c2 = st.columns(2)
        cur["source_url"] = c1.text_input("Source link (optional, https://…)", cur["source_url"], key=k + "u")
        vd = c2.date_input("Date you checked it", value=date.fromisoformat(cur["verified_on"]) if cur["verified_on"] else date.today(), key=k + "v")
        cur["verified_on"] = str(vd)
        vis = dict(cur["visual"])
        mode = st.radio("Picture", ["Built-in illustration", "Photo from the media library"], index=0 if vis["type"] == "illustration" else 1, key=k + "m", horizontal=True)
        if mode.startswith("Built-in"):
            keys = list(illustrations.ART)
            key = st.selectbox("Illustration", keys, index=keys.index(vis.get("key", "greenhouse")) if vis.get("key") in keys else 0, key=k + "ill")
            vis = {"type": "illustration", "key": key}
        else:
            photos = assets.list_assets("photo")
            if not photos:
                st.info("The library has no photos yet. Add some under Media library.")
                vis = {"type": "photo", "asset": "", "alt": "", "credit": "", "licence": ""}
            else:
                ids = list(photos)
                idx = ids.index(vis["asset"]) if vis.get("type") == "photo" and vis.get("asset") in ids else 0
                aid = st.selectbox("Photo", ids, index=idx, format_func=lambda i: f"{photos[i]['name']} ({photos[i]['width']}×{photos[i]['height']})", key=k + "ph")
                st.image(store.asset_dir() / photos[aid]["thumb"], width=260)
                m = photos[aid]
                same = vis.get("type") == "photo" and vis.get("asset") == aid
                vis = {"type": "photo", "asset": aid, "alt": st.text_input("Alt text (describe the photo for screen readers)", vis.get("alt") if same else m.get("alt", ""), key=k + f"alt{aid}"),
                       "credit": st.text_input("Credit (photographer or source)", vis.get("credit") if same else m.get("credit", ""), key=k + f"cr{aid}"),
                       "licence": st.text_input("Licence", vis.get("licence") if same else m.get("licence", ""), key=k + f"li{aid}")}
        cur["visual"] = vis
        clean, errs = cms_slides.validate(cur)
        for e in errs:
            st.warning(e)
        b1, b2, b3, b4, b5 = st.columns(5)
        b1.button("Save", type="primary", disabled=bool(errs), on_click=_save_slide, args=(clean, new, pick, lst))
        if not new:
            b2.button("Move up", disabled=pick == 1, on_click=_move_slide, args=(lst, pick, -1))
            b3.button("Move down", disabled=pick == len(lst), on_click=_move_slide, args=(lst, pick, 1))
            b4.button("Duplicate", on_click=_dup_slide, args=(lst, pick, clean))
            sure = st.checkbox("Confirm delete", key=k + "del")
            b5.button("Delete", disabled=not sure, on_click=_del_slide, args=(lst, pick))
        if st.button("Restore the built-in default slides"):
            ss["confirm_reset_slides"] = True
        if ss.get("confirm_reset_slides"):
            st.warning("This replaces all slides with the six defaults (photos stay in the library).")
            st.button("Yes, restore defaults", on_click=_reset_slides)
    with right:
        st.markdown("**Preview** (uses the live design)")
        if clean["title"]:
            preview(live, progress.render_slide(clean), 640)
        else:
            st.info("Fill in the slide to see a preview.")

# ================================================================ Media library
elif section == "Media library":
    st.markdown("### Media library")
    st.markdown('<div class="warn">Only upload photos you have the right to use. Add the photographer and licence: free sources include Wikimedia Commons, NASA Earth Observatory '
                'and Unsplash, but check each image’s licence. Credits are shown on the slide. Uploads are re-encoded and location data (EXIF) is removed; SVG is not accepted.</div>', unsafe_allow_html=True)
    tabs = st.tabs(["Photos", "Backgrounds", "Watermarks and logos", "Fonts"])
    for tab, kind, label, hint in ((tabs[0], "photo", "photos", "Resized to 1600 px on the longest side."), (tabs[1], "background", "background images", "Resized to 2560 px. Wide, soft images work best behind glass."),
                                   (tabs[2], "watermark", "watermark images", "PNG with a transparent background works best. Resized to 800 px.")):
        with tab:
            with st.expander(f"Add {label}", expanded=not assets.list_assets(kind)):
                st.caption(hint)
                files = st.file_uploader("Image files (JPEG, PNG or WebP, up to 12 MB each)", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True, key=f"up_{kind}")
                c1, c2, c3 = st.columns(3)
                credit, licence = c1.text_input("Credit", key=f"cr_{kind}"), c2.text_input("Licence", key=f"li_{kind}")
                srcurl = c3.text_input("Source link (optional)", key=f"su_{kind}")
                alt = st.text_input("Default alt text (optional now, required when used in a slide)", key=f"alt_{kind}") if kind == "photo" else ""
                if st.button("Add to library", key=f"add_{kind}", disabled=not files):
                    done, bad = 0, []
                    for f in files:
                        try:
                            assets.save_image(f.getvalue(), f.name, kind, alt=alt, credit=credit, licence=licence, source_url=srcurl); done += 1
                        except assets.AssetError as e:
                            bad.append(f"{f.name}: {e}")
                    flash(f"{done} added." + (" Not added: " + "; ".join(bad) if bad else ""), "warning" if bad else "success"); st.rerun()
            items = assets.list_assets(kind)
            cols = st.columns(3)
            for n, (aid, m) in enumerate(items.items()):
                with cols[n % 3]:
                    st.image(store.asset_dir() / m["thumb"], width="stretch")
                    st.caption(f"{m['name']} · {m['width']}×{m['height']} · {m['bytes'] // 1024} KB")
                    with st.expander("Details"):
                        a = st.text_input("Alt text", m.get("alt", ""), key=f"a_{aid}")
                        cr, li = st.text_input("Credit", m.get("credit", ""), key=f"c_{aid}"), st.text_input("Licence", m.get("licence", ""), key=f"l_{aid}")
                        if st.button("Save details", key=f"sd_{aid}"):
                            assets.update_meta(aid, alt=a, credit=cr, licence=li); flash("Details saved."); st.rerun()
                        use = assets.usage(aid)
                        st.caption("Used in: " + ("; ".join(use) if use else "nothing"))
                        if st.button("Delete", key=f"del_{aid}", disabled=bool(use)):
                            assets.delete(aid); flash("Deleted."); st.rerun()
    with tabs[3]:
        st.caption("Bundled fonts are free (SIL Open Font License). To use another font, upload a WOFF2, WOFF, TTF or OTF file and make sure its licence allows web use.")
        up = st.file_uploader("Font file", type=["woff2", "woff", "ttf", "otf"], key="fontup")
        c1, c2, c3 = st.columns(3)
        fam, role = c1.text_input("Family name", max_chars=40), c2.radio("Fallback style", ["sans", "serif"], horizontal=True)
        var, lic = c3.checkbox("Variable font (many weights)"), st.text_input("Licence")
        if st.button("Add font", disabled=not (up and fam)):
            try:
                assets.save_font(up.getvalue(), up.name, fam, variable=var, role=role, licence=lic); flash("Font added. Choose it under Design."); st.rerun()
            except assets.AssetError as e:
                st.error(str(e))
        rows = [{"Family": f, "Source": "bundled" if c["bundled"] else "uploaded", "Style": c["role"], "Weights": c["weight"]} for f, c in fonts.catalogue().items()]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        for aid, m in assets.list_assets("font").items():
            if st.button(f"Delete font {m['family']}", key=f"df_{aid}", disabled=bool(assets.usage(aid))):
                assets.delete(aid); flash("Font deleted."); st.rerun()

# ================================================================ Stations
elif section == "Stations":
    st.markdown("### Stations")
    st.caption("Stations added here appear automatically in the public app's comparison and merge for any county within 50 km. Data are range-checked on upload and never repaired silently.")
    stn = cms_stations.list_stations()
    if stn:
        theme_show = lambda fig: st.plotly_chart(fig, theme=None, width="stretch")
        theme_show(maps.stations_map(stn))
        cr = geo.counties()
        for s in stn:
            near = [r.county for r in cr.itertuples() if manual.distance_km(r.lat, r.lon, s["lat"], s["lon"]) <= 50]
            with st.expander(f"{s['name']}: {s['first']} to {s['last']} · {s['n_days']:,} days · {s['status']}"):
                st.markdown(f"**Licence:** {s['licence'] or 'not stated'} · **Owner:** {s['owner'] or 'not stated'} · **Location:** {s['lat']:.4f}, {s['lon']:.4f}"
                            + (f" · **Elevation:** {s['elevation_m']:.0f} m" if s.get("elevation_m") is not None else ""))
                st.markdown("**Counties within 50 km (will use this station):** " + (", ".join(near) if near else "none"))
                st.markdown("**Variables:** " + ", ".join(STANDARD[v][0] for v in s["variables"]))
                if s["report"]:
                    st.dataframe(pd.DataFrame(s["report"]), hide_index=True, width="stretch")
                b1, b2, b3 = st.columns(3)
                if b1.button("Hide" if s["status"] == "active" else "Show", key="tg" + s["id"]):
                    cms_stations.set_status(s["id"], s["status"] != "active"); st.rerun()
                b2.download_button("Download cleaned CSV", cms_stations.export_csv(s["id"]), f"{s['id']}.csv", "text/csv", key="dl" + s["id"])
                if b3.button("Delete", key="rm" + s["id"]):
                    cms_stations.delete(s["id"]); flash("Station deleted."); st.rerun()
    st.markdown("#### Add or replace a station")
    up = st.file_uploader("Daily CSV (one row per day)", type=["csv", "txt"], key="stn_up")
    if up is not None:
        try:
            raw = pd.read_csv(up, sep=None, engine="python")
        except Exception as e:  # noqa: BLE001
            st.error(f"Could not read the file: {e}"); raw = None
        if raw is not None:
            st.dataframe(raw.head(5), width="stretch")
            cols = list(raw.columns); guess = manual.guess_columns(cols)
            date_col = st.selectbox("Date column", cols, index=next((i for i, c in enumerate(cols) if "date" in str(c).lower()), 0))
            cmap, units = {}, {}
            for var, (lab, _) in STANDARD.items():
                a, b = st.columns([2, 1])
                pk = a.selectbox(lab, ["—"] + cols, index=(cols.index(guess[var]) + 1) if var in guess else 0, key=f"sm_{var}")
                if pk != "—":
                    cmap[var] = pk; units[var] = b.selectbox("Units", manual.unit_choices(var), key=f"su_{var}")
            m1, m2, m3 = st.columns(3)
            name, lat = m1.text_input("Station name"), m2.number_input("Latitude", -90.0, 90.0, 0.0, 0.01, format="%.4f")
            lon = m3.number_input("Longitude", -180.0, 180.0, 0.0, 0.01, format="%.4f")
            m4, m5, m6 = st.columns(3)
            elev, wh, dfirst = m4.text_input("Elevation, m (optional)"), m5.number_input("Wind measurement height (m)", 0.5, 30.0, 2.0, 0.5), m6.checkbox("Dates are day-first")
            lic, owner = st.text_input("Licence or terms of use (required)"), st.text_input("Owner or provider")
            derive, notes = st.checkbox("Approximate mean temperature as (Tmax + Tmin) / 2 if missing"), st.text_input("Notes on instruments or quality control")
            if st.button("Validate", type="primary", disabled=not (name and lic)):
                try:
                    sd, rep = manual.parse_station(raw, date_col, cmap, units, name=name, lat=lat, lon=lon, elevation_m=float(elev) if elev.strip() else None, wind_height_m=wh,
                                                   dayfirst=dfirst, derive_tmean=derive, notes=notes)
                    ss["stn_ready"] = (sd, rep, lic, owner, notes)
                except (manual.ManualDataError, ValueError) as e:
                    ss.pop("stn_ready", None); st.error(str(e))
            if ss.get("stn_ready"):
                sd, rep, lic, owner, notes = ss["stn_ready"]
                st.success(f"Valid: {sd.df.notna().any(axis=1).sum():,} days from {sd.df.index.min():%Y-%m-%d} to {sd.df.index.max():%Y-%m-%d}.")
                st.dataframe(pd.DataFrame(rep) if rep else pd.DataFrame({"Validation": ["Nothing to flag"]}), hide_index=True, width="stretch")
                st.dataframe(sd.coverage(), hide_index=True, width="stretch")
                if st.button("Save station", type="primary"):
                    sid = cms_stations.save_station(sd, rep, licence=lic, owner=owner, notes=notes); ss.pop("stn_ready"); flash(f"Saved {sd.meta['station']}."); st.rerun()

# ================================================================ Design
elif section == "Design":
    st.markdown("### Design")
    if "draft" not in ss:
        ss["draft"] = dict(live)
    d = ss["draft"]
    left, right = st.columns([1, 1.25], gap="large")
    with left:
        tabs = st.tabs(["Colours", "Glass", "Background", "Fonts", "Watermark"])
        with tabs[0]:
            for key, lab in (("primary", "Primary (tabs, buttons)"), ("ink", "Main text"), ("ink2", "Secondary text"), ("rain", "Rain and water"), ("heat", "Heat"), ("leaf", "Vegetation"), ("laterite", "Soil and warning accents")):
                d[key] = st.color_picker(lab, d[key], key=f"d_{key}")
            st.caption("Hazard level colours (Normal, Watch, Warning, Emergency) stay fixed so alerts always look the same.")
        with tabs[1]:
            d["glass_opacity"] = st.slider("Panel opacity", 0.2, 0.95, float(d["glass_opacity"]), 0.01, key="d_go")
            d["glass_blur"] = st.slider("Blur behind panels (px)", 0, 40, int(d["glass_blur"]), key="d_gb")
            d["radius"] = st.slider("Corner roundness (px)", 0, 32, int(d["radius"]), key="d_r")
        with tabs[2]:
            d["bg_mode"] = st.radio("Background", ["gradient", "solid", "image"], index=["gradient", "solid", "image"].index(d["bg_mode"]), horizontal=True, key="d_bm")
            if d["bg_mode"] == "gradient":
                d["bg_glow"] = st.toggle("Soft colour glow behind the content", value=d.get("bg_glow", False), key="d_glow")
                c = st.columns(2)
                for n, (key, lab) in enumerate((("bg_from", "Top"), ("bg_to", "Bottom"), ("bg_blob1", "Glow 1"), ("bg_blob2", "Glow 2"), ("bg_blob3", "Glow 3"))):
                    d[key] = c[n % 2].color_picker(lab, d[key], key=f"d_{key}")
            elif d["bg_mode"] == "solid":
                d["bg_solid"] = st.color_picker("Colour", d["bg_solid"], key="d_bs")
            else:
                imgs = assets.list_assets("background")
                if not imgs:
                    st.info("Add a background image under Media library first.")
                else:
                    ids = list(imgs)
                    d["bg_image"] = st.selectbox("Image", ids, index=ids.index(d["bg_image"]) if d["bg_image"] in ids else 0, format_func=lambda i: imgs[i]["name"], key="d_bi")
                    st.image(store.asset_dir() / imgs[d["bg_image"]]["thumb"], width=240)
                    d["bg_overlay"] = st.slider("Tint over the photo", 0.0, 0.9, float(d["bg_overlay"]), 0.05, key="d_bo")
                    d["bg_tint"] = st.color_picker("Tint colour", d["bg_tint"], key="d_bt")
                    d["bg_blur"] = st.slider("Blur the photo (px)", 0, 24, int(d["bg_blur"]), key="d_bl")
                    d["bg_solid"] = st.color_picker("Fallback colour while the photo loads", d["bg_solid"], key="d_bs2")
        with tabs[3]:
            cat = list(fonts.catalogue())
            d["font_body"] = st.selectbox("Body and data font", cat, index=cat.index(d["font_body"]) if d["font_body"] in cat else 0, key="d_fb")
            d["font_heading"] = st.selectbox("Heading and numeral font", cat, index=cat.index(d["font_heading"]) if d["font_heading"] in cat else 0, key="d_fh")
            st.caption("Add more fonts under Media library, Fonts.")
        with tabs[4]:
            d["wm_enabled"] = st.toggle("Show a watermark", value=d["wm_enabled"], key="d_we")
            d["wm_type"] = st.radio("Type", ["text", "image"], index=["text", "image"].index(d["wm_type"]), horizontal=True, key="d_wt")
            if d["wm_type"] == "text":
                d["wm_text"] = st.text_input("Text (letters and numbers, up to 40)", d["wm_text"], max_chars=40, key="d_wx")
            else:
                wms = assets.list_assets("watermark")
                if wms:
                    ids = list(wms)
                    d["wm_image"] = st.selectbox("Image", ids, index=ids.index(d["wm_image"]) if d["wm_image"] in ids else 0, format_func=lambda i: wms[i]["name"], key="d_wi")
                else:
                    st.info("Add a watermark image under Media library first.")
            d["wm_position"] = st.selectbox("Position", list(themes.ENUMS["wm_position"]), index=list(themes.ENUMS["wm_position"]).index(d["wm_position"]), key="d_wp")
            d["wm_opacity"] = st.slider("Opacity", 0.02, 0.5, float(d["wm_opacity"]), 0.01, key="d_wo")
            d["wm_size"] = st.slider("Size (px)", 60, 600, int(d["wm_size"]), 10, key="d_ws")
            d["wm_report"] = st.checkbox("Also put it on downloadable reports", value=d["wm_report"], key="d_wr")
    clean, errs = themes.validate(d)
    with right:
        st.markdown("**Live preview** of the public app")
        slide = (cms_slides.active() or [None])[0]
        inner = (f'<div class="mast"><h1>Kakamega</h1><p><b>1,021 mm</b> of rain a year and a mean temperature of <b>21.6 °C</b> over 1991 to 2020, with 10 humid months.</p>'
                 f'<div>{panels.pills(["NASA POWER (MERRA-2), reanalysis", "ERA5 via Open-Meteo, reanalysis"])}</div></div>'
                 f'<div style="display:grid;grid-template-columns:1.3fr 1fr;gap:18px;margin-top:10px"><div>'
                 f'{panels.ribbon([("Drought", 1, "SPI-3 = -1.12", "Watch"), ("Heat", 0, "0 days", "Normal")])}<div class="note">A note panel: methods and caveats appear like this.</div>'
                 f'<div class="slide">{illustrations.seasons()}<div class="txt"><h3>Heading font sample</h3><p>Body font sample: rainfall, temperature and soil water for every county.</p></div></div></div>'
                 f'<div>{panels.ledger([("Rainfall", "1,021 mm a year", "715 to 1,722 mm"), ("Temperature", "21.6 °C", "No significant trend"), ("Humid months", "10 of 12", "")])}</div></div>')
        preview(clean, inner, 700)
        st.markdown("**Readability**")
        rows = pd.DataFrame(themes.contrast_report(clean))
        st.dataframe(rows.assign(Result=rows["ok"].map({True: "Pass", False: "Fail"}))[["check", "ratio", "needs", "Result"]].rename(columns={"check": "Check", "ratio": "Contrast", "needs": "Needs"}),
                     hide_index=True, width="stretch")
        for e in errs:
            st.warning(e)
        block = themes.blocking_problems(clean)
        b1, b2, b3 = st.columns(3)
        if b1.button("Apply to the live site", type="primary", disabled=bool(block or errs)):
            themes.save(clean); ss.pop("draft"); flash("Design applied. The public app picks it up on its next page load."); st.rerun()
        if b2.button("Discard changes"):
            for k in [k for k in ss if k.startswith("d_")]:
                del ss[k]
            ss.pop("draft", None); st.rerun()
        if b3.button("Reset to the default design"):
            for k in [k for k in ss if k.startswith("d_")]:
                del ss[k]
            ss["draft"] = dict(themes.DEFAULT_THEME); st.rerun()

# ================================================================ Site text
elif section == "Site text":
    st.markdown("### Site text")
    s = cms_site.load()
    s["brand_name"] = st.text_input("Name shown in the sidebar and welcome", s["brand_name"], max_chars=30)
    s["tagline"] = st.text_input("Tagline", s["tagline"], max_chars=90)
    s["welcome_text"] = st.text_area("Welcome message (leave empty for the default)", s["welcome_text"], max_chars=400, height=100)
    s["footer_note"] = st.text_area("Footer note under every page (optional)", s["footer_note"], max_chars=240, height=70)
    s["hero_art"] = st.toggle("Show the warming-stripes banner above every page", value=s["hero_art"])
    s["slides_enabled"] = st.toggle("Show slides on the loading screen", value=s["slides_enabled"])
    s["slide_seconds"] = st.slider("Seconds per slide", 3, 30, int(s["slide_seconds"]))
    if st.button("Save site text", type="primary"):
        cms_site.save(s); flash("Saved."); st.rerun()

# ================================================================ Backups and security
else:
    st.markdown("### Backups and security")
    t1, t2, t3, t4 = st.tabs(["Export and import", "Restore earlier versions", "Password", "Activity log"])
    with t1:
        st.download_button("Download all content (zip)", backup.export_zip(), f"acsis_content_{date.today()}.zip", "application/zip")
        st.caption("Includes slides, design, site text, media and stations. It never includes the administrator password.")
        up = st.file_uploader("Import a content zip (replaces matching items)", type=["zip"])
        if up and st.button("Import", type="primary"):
            try:
                n = backup.import_zip(up.getvalue()); flash(f"Imported: {n}"); st.rerun()
            except ValueError as e:
                st.error(str(e))
    with t2:
        name = st.selectbox("Content type", ["slides", "theme", "site", "assets"])
        files = store.list_backups(name)
        if files:
            f = st.selectbox("Version", files)
            if st.button("Restore this version"):
                store.restore_backup(name, f); flash("Restored."); st.rerun()
        else:
            st.info("No earlier versions yet. One is kept automatically before every change (the last 30).")
    with t3:
        if auth._env_pw():
            st.info("The password is set by the ACSIS_ADMIN_PASSWORD environment variable. Change it there.")
        else:
            with st.form("pw"):
                cur, a, b = st.text_input("Current password", type="password"), st.text_input("New password", type="password"), st.text_input("Repeat new password", type="password")
                if st.form_submit_button("Change password"):
                    ok, msg = auth.verify(cur)
                    if not ok:
                        st.error(msg)
                    elif a != b:
                        st.error("The new passwords do not match.")
                    else:
                        try:
                            auth.set_password(a); flash("Password changed."); st.rerun()
                        except ValueError as e:
                            st.error(str(e))
    with t4:
        st.dataframe(pd.DataFrame(store.read_audit(100)), hide_index=True, width="stretch")
