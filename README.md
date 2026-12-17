# ACSIS: African Climate and Soil Intelligence System

Streamlit platform for county-level climate and soil analysis. Kenya's 47 counties first; the data layer works anywhere.

## Run on Windows (Command Prompt)
Open two Command Prompt windows in this folder, one per app. Both read and write the same `content/` and `static/uploads/` folders, so run them from the same project folder on the same machine.
```
python -m streamlit run app.py                          :: public app, http://localhost:8501
python -m streamlit run admin.py --server.port 8502     :: admin app, http://localhost:8502
```
Back up `content/` and `static/uploads/` before replacing the code folder with a new version.

### Run on Windows (single app)
```
cd path\to\acsis
python -m pip install -r requirements.txt
python -m streamlit run app.py
```
Or double-click `run_acsis.bat`. Run from this folder so the bundled fonts (`static\fonts`) load. Tests: `python -m pytest -q tests`.

## What it does
| Tab | Purpose |
|---|---|
| Overview | Walter–Lieth climate diagram, rainfall and temperature anomalies with Mann–Kendall/Sen trends, aridity index, source agreement |
| Map | 47-county layers (rainfall, temperature, aridity, water balance, trend, SPI-3, SPEI-3, ERA5 vs POWER difference); detail map with query point, stations and product grid scale |
| National report | Analyses all 47 counties and writes a report: current drought, heat, heavy rain and dry-spell levels, climate regimes (UNEP aridity classes), rainfall trends with false-discovery control, optional ERA5 disagreement; downloadable as HTML (prints to PDF) and CSV |
| Sites | Upload your own list of sites (anywhere in the world, up to 100): current alerts, aridity and trend per site, ranked, mapped and written up as a downloadable report |
| Soil | SoilGrids texture, pH, organic carbon, bulk density with 5th–95th percentile uncertainty; plant-available water used by the water-balance model |
| What if | Sensitivity scenarios: temperature, rainfall, wind, radiation, humidity. FAO-56 Penman–Monteith ET0, soil-water bucket, SPEI-3 shift |
| Warnings | Drought, heat, heavy rain and dry-spell levels from percentile and index thresholds; replay any past date |
| Data and sources | Retrieval status, manual station input with validation, pairwise comparison, three merge methods, attribution, exports |

## Speed and soil data
Only the tab you are viewing is computed, and tabs have shareable links (for example `?page=Warnings`). The soil service (ISRIC SoilGrids REST) is a free beta service with a 5-calls-per-minute limit, so the app never waits for it: it loads in the background and an assumed soil-water value is used until it arrives. To make soil instant for every county, run once (about 10 minutes, resumable):
```
python -m acsis.tools.prefetch_soil
```

## Commercial use
`ACSIS_COMMERCIAL_MODE=1` switches off the free Open-Meteo tier (non-commercial only). Set `OPEN_METEO_API_KEY` for a paid plan. See `docs/COMMERCIAL.md` for licences, gaps and a plan. Confirm the origin and licence of `data/reference/*.geojson` before selling.

## Admin app
Run `python -m streamlit run admin.py --server.port 8502` (or double-click `run_admin.bat`). The first run asks you to create a password (10+ characters); or set `ACSIS_ADMIN_PASSWORD`. Sessions expire after an hour; five wrong passwords lock sign-in for five minutes.

| Section | What you can do |
|---|---|
| Facts and slides | Edit, add, reorder, hide, duplicate and delete loading-screen slides. A climate fact must name its source; a photo needs alt text and a credit. Live preview. |
| Media library | Upload photos, background images, watermark logos and fonts (WOFF2/WOFF/TTF/OTF). Images are re-encoded and location (EXIF) data removed; SVG is refused. |
| Stations | Upload station CSVs with column mapping, units and validation. Active stations appear automatically in the public app for counties within 50 km. |
| Design | Colours, glass opacity/blur, corner roundness, fonts, background (gradient, solid or photo), watermark (text or image, also on reports). Live preview, readability check that blocks unreadable text, apply or discard. |
| Site text | Brand name, tagline, welcome message, footer note, slide timing. |
| Backups and security | Export/import all content (never includes the password), restore earlier versions (last 30 kept), change password, activity log. |

Content lives in `content/` (JSON and station CSVs) and `static/uploads/` (public media, hashed names). The public app reads both on every page load, so nothing needs restarting. Only upload photos you have the right to use and record the credit and licence. If admin is reachable from the internet, serve it over HTTPS behind a network-level login too.

## Loading and welcome
On landing, a welcome screen (Karibu, time-of-day greeting, optional name from the sidebar) shows data collection with a percentage, per-source status and a time-left estimate. The estimate comes from how long each source took on earlier runs on this computer (defaults on the first run) and is labelled as an estimate. The 47-county analysis shows the same kind of progress screen and is stored on disk afterwards. A dismissible welcome band explains the tabs.

## Data sources (all shown in the app with citations)
| Source | Type | Resolution | Used for |
|---|---|---|---|
| NASA POWER (MERRA-2) | reanalysis | 0.5° × 0.625°, daily | rain, temperature, wind, humidity, radiation |
| ERA5 via Open-Meteo | reanalysis | ~0.25°, daily | rain, temperature, radiation (cross-check and merging) |
| ISRIC SoilGrids 2.0 | ML-modelled prediction | 250 m | soil profile, available water |
| User stations | observation (user-supplied) | point | reference and merging, after range checks |

Nothing is simulated. If a source fails, it is shown as failed and nothing replaces it. Merged data are labelled derived; the CSV export keeps a per-value source column.

## Scientific notes and limits
- Scenarios are sensitivity tests (delta-change), not projections. Rainfall change is uniform across days.
- Warnings are monitoring against baseline climatology, not forecasts; thresholds are statistical conventions, not impact-calibrated.
- One representative point per county; reanalysis cells smooth mountains and lake shores.
- Stations farther than 50 km are excluded from comparison and merging unless you opt in.
- Methods: McKee et al. 1993 (SPI); Vicente-Serrano et al. 2010 (SPEI); Allen et al. 1998 (FAO-56); Walter and Lieth 1960; Poggio et al. 2021 (SoilGrids).
- Not included yet: NDVI and remote sensing, crop yield modelling, machine-learning prediction, forecast data.

## Climate identity
Every page opens on a hero: a sky-to-horizon scene (sun in the theme's heat colour, hills in its vegetation colour) and **warming stripes**, one stripe per complete year of the selected dataset's mean temperature, coloured by its difference from the baseline mean (blue cooler, red warmer; colour scale at least ±0.6 °C so noise is not exaggerated). Every stripe has a tooltip, and the summary sentence is computed from the same numbers. The record is a few decades of reanalysis, so the stripes illustrate local temperature change; they are not a proof of attribution. Admin, Site text can switch the banner off.

## Design
"Blue glass": frosted translucent panels over a layered sky-and-water gradient, Newsreader and Public Sans (bundled, OFL). Text always sits on glass at 4.5:1 contrast or better; users who set "reduce transparency" (or whose browser cannot blur) get solid panels. Hazard levels use a word, a meter and a colour together. Motion: the climate curves draw once on the Overview, loading slides fade in, and all of it is disabled under reduced-motion settings. All tokens and CSS live in `acsis/ui/theme.py`.

## While data loads
The loading screen shows progress and a time estimate on the left and a rotating climate slide on the right: an original illustration, a sourced fact, and general advice. Facts shown (IPCC AR6 WGI and Synthesis Report, World Weather Attribution 2023, Clausius–Clapeyron) are listed with sources in `acsis/ui/climate_facts.py`; advice is general guidance with no numbers. If one source is slow, the screen says so and asks the user to wait kindly while the rest is ready.

## Layout
`acsis/data` connectors, manual input, county table · `acsis/analysis` climate, scenario, warning, comparison and merge maths · `acsis/geo` maps · `acsis/ui` theme, charts, panels, progress, climate_facts, illustrations, report_html · `tests` offline unit tests (synthetic data, never used by the app).
