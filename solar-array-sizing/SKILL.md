---
name: solar-array-sizing
description: Size a home PV array (and optional battery) from real consumption data, optimised for Ireland - ESB Networks HDF smart-meter export, any interval CSV, Home Assistant hourly stats, or annual kWh - using hourly PVGIS yield, an hourly self-consumption simulation, SEAI grant, Clean Export Guarantee and payback/NPV. Works anywhere via lat/lon and --country none. Use when someone asks how many panels/kWp to fit, whether a battery is worth it, east/west vs south, what a bigger array adds, or to re-check an existing array against actual usage.
---

# Solar array sizing from real usage (Ireland-first)

Rule-of-thumb sizing (annual kWh / peak sun hours) over-sizes: export earns far less than avoided import. This skill simulates every hour of
a typical year against the actual load profile and shows the marginal value of each extra kWp.

## Workflow
1. **Inputs** (ask only for what is missing): county or lat/lon, roof tilt + azimuth per face (PVGIS convention: 0=S, -90=E, +90=W),
   max panels / roof area, module Wp, inverter AC limit, single or three phase, tariff(s), real quotes, battery interest.
2. **Load profile** (best first):
   - ESB Networks HDF (`--hdf`): 30-min import from the customer's ESB account; needs a smart meter.
   - Any CSV (`--csv f --csv-time col --csv-kwh col --csv-minutes 30`), Home Assistant stats (`scripts/ha_export_load.py` then `--ha-csv`).
   - Only annual kWh (`--annual-kwh`): synthetic domestic shape - say it is approximate.
3. **Run** (pandas/numpy/requests; first run fetches 8 PVGIS years, then cached):
   `python3 scripts/pv_size.py --county Cork --tilt 35 --azimuth 0 --hdf HDF.csv --panel-w 450 --max-kwp 8`
   Options: `--battery 5 --battery-kw 3`, `--inverter-kw`, `--export-kw`, `--night-rate 0.19 --day-rate 0.35`, `--export-rate`, `--orient "35:-90:0.5,35:90:0.5"`,
   `--year 2020` (single year), `--json`.
4. **Interpret**: SC (share of PV used on site) vs SS (share of load met by PV), then marginal EUR/kWp. The knee is where the last increment
   no longer pays back within `--target-payback` years. Compare knee, max-NPV size and roof limit; prefer the knee unless export is paid well.
5. **Sensitivity**: rerun with +/-20% prices, a different export rate, battery on/off, east-west split, and a load-growth scenario (heat pump/EV).
6. **Shaded roof?** Use the `pv-shading-optimiser` skill and reduce yield by its shading loss.

## Irish specifics (details and sources: `references/ireland.md`)
SEAI grant auto-computed for `--country ie` (700/kWp first 2, 200/kWp next 2, max 1,800 - confirm eligibility), 0% VAT assumed in prices, export default 18.5 c (CEG),
export limit default 6 kW single-phase. Values marked [verify] in the reference must be checked before they go in front of a customer.
Other countries: `--country none` and supply `--day-rate --export-rate --export-kw --grant --cost-per-kwp`.

## Caveats to state every time
- Import-only meter data under-states load if PV already exists (self-used PV is invisible). Use gross consumption or pre-PV months. The script warns below 330 days of data.
- Prices, costs and tariffs are placeholders until the user supplies bills/quotes. NPV and payback inherit that uncertainty.
- PVGIS yield is the mean of 2015-2022; interannual spread in Ireland is about +/-5-8%.
- Validated against one measured Irish system: modelled PV was ~8% above measured (autumn 2026) and a greedy battery is a best case versus a controller that grid-charges (see `VALIDATION.md`). Present yield as an upper estimate; try `--loss 18` for shaded or dusty roofs.
- Not a quote, not a BER/DEAP input, not a grid-connection assessment.

## Output to give the user
Recommended kWp (and panel count), annual yield, SC/SS, export, bill saving, payback, NPV, battery verdict, the single assumption that would change the answer, and what to check next (quotes, tariff, shading).

See `BENCHMARK.md` at the repo root for how this compares with other solar skills.
