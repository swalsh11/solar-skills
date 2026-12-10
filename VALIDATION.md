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
`pytest -q` runs 26 tests against a recorded PVGIS year (`tests/fixtures`): grant formula, county coordinates, ESB HDF parsing (interval-end, kW to kWh, DST), energy conservation and limits in the dispatch, shadow direction and roof-frame geometry, bypass-diode MPP, loss monotonicity with obstacle height, workflow gate/compass conversion/report. The tests were mutation-checked: breaking the grant formula or the roof geometry makes them fail. `pytest -m live` also runs the PVGIS comparison above.

## Not validated
- Shading model vs a commercial tool (PVsyst, design apps): only order-of-magnitude agreement with one design-app report was checked, by hand.
- Battery dispatch vs measured inverter data; battery ageing is not modelled.
- Irish tariff/grant/export values: see `solar-array-sizing/references/ireland.md` [verify] items.
