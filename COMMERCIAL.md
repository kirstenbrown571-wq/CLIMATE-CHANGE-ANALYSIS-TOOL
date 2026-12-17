# Making ACSIS a paid product: what is ready, what is not

Honest status as of this build. Nothing here is legal advice; confirm each licence yourself before charging money.

## What the product genuinely offers (all built and tested)
- Two independent climate reanalyses compared side by side, with bias and agreement statistics, instead of one unexplained number.
- A merge of sources, or of your own station data, where every value records where it came from, plus per-source citations and licences on screen and in exports.
- Physics-based what-if testing (FAO-56 evaporation, SPEI) rather than a chart of past data.
- Explainable early-warning levels (thresholds shown, any past date replayable).
- Kenya's 47 counties **and** screening of any list of sites anywhere in the world, ranked and written up in a downloadable report.
- A white-label admin app: the customer's name, colours, fonts, photos, watermark, stations and slides without code changes.
I have not audited competitors, so I will not claim what they lack. Check three or four directly before writing sales material.

## Licences that decide whether you can charge (verified where marked)
| Item | Position | Action |
|---|---|---|
| Open-Meteo free API | **Verified: non-commercial use only**, and attribution link required | Done: link added; `ACSIS_COMMERCIAL_MODE=1` switches the free tier off; set `OPEN_METEO_API_KEY` for a paid plan (confirm the host in your plan docs), or replace with direct Copernicus ERA5 access |
| SoilGrids | Verified: CC BY 4.0 (attribution required, done) | The REST service is beta with no uptime promise; use the prefetch tool (below) so customers never wait on it |
| NASA POWER | Open NASA data with acknowledgement (done) | Not verified for commercial terms: read their current policy |
| ERA5 (Copernicus) | Believed permissive with attribution | Not verified: read the Copernicus licence |
| **County and country boundary files** | **Origin unknown to me.** Their field names (`gid`, `hasc`) resemble GADM, which restricts commercial use | **Confirm where these came from before selling. If GADM, replace with geoBoundaries (CC BY 4.0), Natural Earth or official Kenyan boundaries** |
| Fonts | SIL Open Font Licence (bundled) | None |
| Photos customers upload | Their responsibility; credit and licence are required fields | Add terms of use |

## Not built yet (needed to run it as a business)
1. User accounts, sign-in (SSO for enterprise) and separate workspaces per customer.
2. Billing and plans (card and M-Pesa), usage limits per plan.
3. Shared database and file storage so several app copies and the admin share content safely (see the storage plan), plus backups and monitoring.
4. Alerts by email, SMS or WhatsApp, and scheduled reports.
5. An API for customers' own systems.
6. Terms of service, privacy policy, data-protection review (site locations can be sensitive), security review, uptime commitments.
7. Real-data validation against station records for the counties you sell into.

## Suggested packaging (a starting hypothesis, not market-tested)
- **Community:** the county dashboard and national report, branded, limited exports.
- **Professional:** site screening (up to 100 sites), reports, white-label, your own stations.
- **Enterprise:** private deployment, SSO, API, custom data sources, service agreement.
- **Services:** setup, training and bespoke reports are often the first revenue.
Set prices only after talking to 8 to 10 prospects (insurers, agri-lenders, agribusinesses, NGOs, county governments). I have not tested willingness to pay.

## Suggested order of work
1. Confirm the boundary-file licence; run the soil prefetch; switch commercial mode on.
2. Two paid pilots using Sites and white-label on a single server, charging for setup.
3. Accounts, workspaces and shared storage once a pilot needs several users.
4. Alerts and scheduled reports (usually the feature that makes customers renew).
