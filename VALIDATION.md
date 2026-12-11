# Validation

## Yield vs PVGIS (live, 2026-12-10)
`solar-array-sizing/scripts/validate_pvgis.py` compares the mean hourly-series yield used by `pv_size.py` (2015-2022, 14% loss) with PVGIS's own annual calculator `PVcalc` (multi-year mean).

| Site | Tilt | Azimuth (PVGIS) | This repo kWh/kWp | PVcalc kWh/kWp | Diff |
|---|---|---|---|---|---|
| Cork | 35 | 0 (S) | 955 | 972 | -1.7% |
| Dublin | 35 | 0 | 976 | 982 | -0.6% |
| Galway | 30 | 0 | 906 | 919 | -1.4% |
| Donegal | 40 | 0 | 769 | 782 | -1.7% |
| Dublin | 30 | -90 (E) | 779 | 783 | -0.4% |
| Dublin | 30 | +90 (W) | 761 | 767 | -0.8% |
| Kerry | 20 | -45 (SE) | 825 | 845 | -2.3% |

Worst difference 2.3% (tolerance 4%). The small negative bias is consistent with the shorter, more recent averaging window. Note the spread across Ireland: ~770 (Donegal) to ~980 (Dublin) kWh/kWp for similar south roofs, so use the real county.

## Automated tests (offline, no network)
`pytest -q` runs 27 tests against a recorded PVGIS year (`tests/fixtures`): grant formula, county coordinates, ESB HDF parsing (interval-end, kW to kWh, DST), energy conservation and limits in the dispatch, shadow direction and roof-frame geometry, bypass-diode MPP, loss monotonicity with obstacle height, workflow gate/compass conversion/report. The tests were mutation-checked: breaking the grant formula or the roof geometry makes them fail. `pytest -m live` also runs the PVGIS comparison above.

## Against a real system (2026-12-11)
One measured two-face roof in southern Ireland: 21 x 485 W (10 on a south-south-east slope, 11 on the opposite slope, both 22.5 deg), 5 kW AC inverter,
5.1 kWh battery, hourly Home Assistant statistics 9 Aug - 10 Dec 2026 (2,959 h). Reproduce with `validation/validate_measured.py`.

**1. PV output, same weather.** Actual hourly radiation for the period (Open-Meteo/ERA5) -> pvlib -> same 14% system loss.
| | Measured | Model | Measured / model |
|---|---|---|---|
| Total kWh | 2,159 | 2,337 | **92.4%** |
| Aug / Sep / Oct | 764 / 695 / 444 | 813 / 733 / 468 | 94% / 95% / 95% |
| Nov / Dec | 208 / 49 | 270 / 54 | **77%** / 91% |

Daily correlation 0.95, hourly 0.89. The model is **optimistic by ~5-8% in autumn and ~20% in November**. Soiling, ERA5 radiation bias and low-sun
shading beyond the chimney are not separable with one site. Treat model yield as an upper estimate; for tight roofs apply `--loss 18-20`.

**2. Shading vs an installer design-app report (same roof, south face only, chimney geometry from a survey).**
- Timing agrees: morning peak 06-09h, near-zero 10-12h, afternoon peak 14-17h in both. Hour-of-day correlation **0.82-0.85**, monthly correlation **0.88**.
- Magnitude: model 121 kWh/yr vs the app's 226 kWh/yr electrical shading loss (**model about half**), and the app lists a further 28.8 kWh/m2 of irradiance shading loss.
  The app likely includes other obstacles/horizon; its winter electrical loss rises to 3-5% (Nov-Dec) where the chimney model falls to ~1.5%, which also fits the
  measured November shortfall. **Use the model as a lower bound for the chimney alone**; add survey of trees, neighbours and roof-edge obstructions.

**3. Battery logic on measured load + PV.**
- Measured energy balance leaves 5.0% of sources (243 kWh) unaccounted = conversion losses. Measured battery discharge/charge is 0.95 (DC side), so the model default
  round-trip efficiency 0.90 (battery 0.95 x conversion ~0.95) is consistent.
- Import over the period: **measured 1,900 kWh**; replay with no battery 1,845; replay with a greedy self-consumption battery 1,472. The real controller grid-charges on a
  tariff schedule, so it imports as much as a system with no battery. The greedy dispatch used in `pv_size.py` is therefore the **best case for self-consumption** and
  overstates savings for a system run on arbitrage rules; say so when comparing to a real installation.

## Not validated
- Shading model vs PVsyst or a second design app, or on a roof with several obstacles (one chimney only, one report, one site).
- Battery ageing (not modelled) and grid-charging/tariff-arbitrage dispatch (not modelled).
- Yield on a second, unshaded roof; the 92% result is one site and four months.
- Irish tariff/grant/export values: see `solar-array-sizing/references/ireland.md` [verify] items.
