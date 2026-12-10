# Ireland: what to assume, and what to check (compiled 2026-12-10)

Items marked **[verify]** came from installer/comparison sites or from memory, not an official source. Check them before quoting.

## Money
| Item | Value used | Source / status |
|---|---|---|
| SEAI Solar Electricity Grant | EUR 700/kWp for the first 2 kWp + EUR 200/kWp for 2-4 kWp, max EUR 1,800; no extra above 4 kWp; SEAI-registered installer required | [pv-magazine, Nov 2025](https://www.pv-magazine.com/2025/11/21/ireland-confirms-residential-rooftop-solar-grant-to-remain-at-e1800-in-2026/), [SEAI grant page](https://www.seai.ie/grants/home-energy-grants/solar-electricity-grant/). Eligibility (build/occupancy date) is reported inconsistently: **[verify]** on SEAI |
| Battery grant | not applied (`--battery-grant` = 0) | one installer site mentions a flat EUR 600 for >= 5 kWh: **[verify]** |
| VAT on supply + install | 0% assumed in prices | reported 0% since May 2023; one source says to 31 Oct 2026: **[verify]** if extended |
| Export payment (Clean Export Guarantee) | EUR 0.185/kWh default | sources quote 18-24 c/kWh by supplier, **[verify]**; compare suppliers, it changes the optimum size |
| Export income tax | EUR 400/yr exempt (reported extended through 2026) | **[verify]** |
| Unit price | EUR 0.35/kWh incl. VAT default (flat) | placeholder: read your bill; use `--night-rate` for day/night or smart tariffs |
| Install cost | EUR 1,500 fixed + EUR 900/kWp, battery EUR 550/kWh | placeholders: use real quotes |

## Grid / rules
- Smart meter data: ESB Networks account (myaccount.esbnetworks.ie) -> download **HDF** (30-min kW, "Active Import Interval"). Import only: if PV already exists, self-consumed energy is missing from it.
- Microgeneration export limit: single-phase up to ~6 kW, three-phase up to ~11 kW is the usual ESB Networks microgen threshold; default `--export-kw 6`. **[verify]** and register the system with ESB Networks before export.
- Planning: domestic rooftop solar is exempt with no panel-area cap (2022 change), subject to roof-edge setbacks and the usual limits for protected structures and Architectural Conservation Areas. [gov.ie](https://www.gov.ie/en/publication/00203-solar-planning-exemptions), [SEAI](https://www.seai.ie/grants/home-energy-grants/solar-electricity-grant/). Check the exact setback and any airport safeguarding zone for the address.
- No grant or planning rule depends on roof orientation; it only affects yield.

## Climate / design heuristics (Irish latitudes 51-55.5 N)
- PVGIS (SARAH3 irradiance) covers Ireland. Expect roughly 850-1,000 kWh/kWp/yr for south, 30-40 deg tilt; verify with the script for the site.
- Roughly half the annual irradiation is diffuse, so shading from a chimney/tree costs less than in sunny countries, and optimisers rarely pay back (see `pv-shading-optimiser`).
- Winter noon sun is low (about 12-15 deg), so long shadows from neighbours and chimneys matter most Nov-Feb when output is least.
- Summer evening sun is useful: west and east faces both produce in the hours Irish homes use power. Always run the split orientation (`--orient`) rather than assuming.
- Self-consumption is the lever: export pays a fraction of the import price, so arrays beyond daytime demand add little. Day/night tariffs make a battery's value depend on charging off-peak.
- Heat pumps, EVs and hot-water diverters change the load: model the future load, not only history.
- A BER/DEAP re-assessment credits PV by its own method; this skill's output is not a DEAP input.

## County coordinates
`scripts/ie_counties.json` holds approximate county-town coordinates for the 26 counties plus NI. PVGIS resolution is ~5 km: for a precise site give `--lat/--lon`.
