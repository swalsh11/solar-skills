---
name: pv-shading-optimiser
description: Model roof shading (chimney, dormer, gable, trees, neighbouring block) on a PV array and decide how many module-level optimisers (Tigo TS4, SolarEdge, Huawei) are worth fitting and on which panels, tuned for Irish conditions (low winter sun, high diffuse share). Hourly shadow geometry + real PVGIS beam irradiance + bypass-diode string model gives kWh/yr recovered per optimiser and payback. Reconciles with design-app simulation reports, PVGIS and PVWatts. Use for "will the chimney shade my panels", "do I need optimisers", "which panels", or to sanity-check an installer's shading loss claim.
---

# PV shading + optimiser value (Ireland-first, works anywhere)

Companion to `solar-array-sizing` (how big). This answers: how much does shade cost, and what recovers it?

## Setup (once)
```bash
python3 -m venv ~/.venvs/pvshade && ~/.venvs/pvshade/bin/pip install pvlib shapely pandas numpy requests
```
Do not use `--break-system-packages` on a managed system Python.

## Workflow
1. **Survey inputs**: location (`"county": "Cork"` or lat/lon), roof tilt and compass azimuth (180 = S), module size/Wp,
   panel positions in the roof frame (metres): `a` across the slope to the viewer's right looking at the roof from outside, `b` up-slope from the eave,
   obstacle footprints with a height at each corner (chimney, dormer, gable wall, tree block), string membership. Say which numbers are measured and which assumed.
2. **Config**: copy `examples/ie_semi_chimney_south.json`; use `blocks` for grids, `panels` for single modules, several obstacles are merged.
3. **Run**: `~/.venvs/pvshade/bin/python scripts/shade_model.py cfg.json [--json] [--target-payback 8]`
4. **Read**: shading loss with no optimisers (kWh/yr, %), most-shaded panel order, recovered kWh/payback for 1..N optimisers, recommended count and panels
   (each added optimiser must pay back within the target). Usually one or two on the worst panels get nearly all of the benefit.
5. **Reconcile** with PVGIS/PVWatts/app reports (`references/reports-reconciliation.md`, `scripts/read_sim_report.py`). Beyond ~2x disagreement, find the geometry or data error first.
6. Pass the shading-loss % to `solar-array-sizing` if material.

## Irish context
- Latitude 51-55.5 N: noon sun in December is only ~12-15 deg high, so long shadows matter, but output is lowest then.
- Roughly half of annual irradiation is diffuse. Diffuse is barely shaded by a chimney, so beam-only shading losses are small (a typical single-chimney case is 1-4% of yield) and optimisers rarely pay back. Quotes that quote sunny-climate uplifts overstate it.
- East/west arrays and split roofs have different shadow timing: model each face separately (one config per face).
- Only SEAI-registered installers qualify for the grant; optimisers are not grant-funded: price them from quotes (default EUR 50 each).

## Model (what it is and is not)
- Hourly sun position (pvlib) at PVGIS timestamps; shadow = convex hull of the obstacle base plus top corners projected onto the roof plane.
- Each module = N bypass groups (default 3, bands along the slope; `group_split: "across"` for the other layout). A group's capacity = unshaded fraction;
  string MPP = best `I x (groups able to carry I)`. Optimised modules run at their own MPP x optimiser efficiency.
- Hour loss = PVGIS array output x (beam share Gb/G(i)) x (1 - shaded power fraction). Real beam share, no assumed ratio.
- Not modelled: diffuse shading, soiling/snow, tree growth, MPPT low-voltage limits, temperature. Hourly steps average short shadows.
- Validated on one roof: timing matched an installer design app (r 0.82-0.85) but magnitude was about half; treat the result as a **lower bound** for the modelled obstacles and survey other sources of shade (`--hourly-csv` writes hourly loss for your own comparison). See `VALIDATION.md`.
- Convex hull assumes simple obstacles; model a complex shape as several obstacles.

## Output to give the user
Shading loss kWh/yr and %, optimiser count and which panels, payback, the assumption that moves the answer most (obstacle height, roof azimuth), what to measure next. State it is an estimate, not a quote or a BER/DEAP input.
