# Reconciling this model with other reports

| Source | What it gives | How to compare |
|---|---|---|
| PVGIS PDF/JSON ([PVGIS](https://re.jrc.ec.europa.eu/pvg_tools/en/)) | unshaded yield, optional terrain horizon | model `array_yield_kwh` should match for the same kWp/tilt/azimuth/loss (within ~2%) |
| PVWatts ([NREL](https://pvwatts.nrel.gov/)) | unshaded yield, monthly weather | typically a few % higher than PVGIS; do not use it for shading |
| Design-app simulation CSV (hourly, 8760 rows) | itemised losses: irradiance shading, electrical (mismatch) shading, optimiser input/power limits, clipping | run `scripts/read_sim_report.py`; compare "Shading Electrical Loss" (+ irradiance shading) with the model's `shading_loss_no_optimisers_kwh` |
| Installer quote/claim | optimiser uplift % | claims of 5-25% assume heavy shading in sunny climates; compare to the model's `shading_loss_pct` |
| MLPE datasheet (e.g. Tigo TS4-A-O: 700 W, 15 A Imp, 16-80 V, 99.6%) | optimiser limits and efficiency | set `optimiser.eff`; check module Vmp/Imp fit |

Reading the numbers:
- Design-app CSVs often have more data columns than header columns (an extra trailing price column); read by name and ignore the tail.
- Sanity-check annual GTI first (Ireland ~ 900-1100 kWh/m2 on a 30-40 deg south plane). Wrong GTI = wrong export.
- Agreement within ~2x is normal (apps use 3D scene geometry, diffuse shading and finer time steps); beyond that, re-check obstacle heights and roof azimuth.
- Record which app produced each report in the project notes; files rarely say.
