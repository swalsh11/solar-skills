# Benchmark: existing solar sizing skills (checked 2026-12-10)

| Skill | Load data | Irradiance | Battery | Export/tariff | Shading | Scripts |
|---|---|---|---|---|---|---|
| [ashfordeOU solar-array-sizing](https://www.skillsdirectory.com/skills/ashfordeou-solar-array-sizing) | none (single power figure) | fixed solar constant | no | no | no | yes - but **spacecraft** EPS, not terrestrial |
| [Solar Panel Home System Buying Consultant](https://www.agensi.io/skills/solar-panel-home-system-buying-consultant) | daily kWh + critical loads | peak-sun-hours rule of thumb | yes (Ah, DoD, inverter VA) | no | no | none (interview only) |
| [afrexai solar-installer](https://openskillindex.com/skills/openclaw-skills-afrexai-solar-installer) | annual kWh | PSH, 0.78 efficiency factor | no | no | no | business guidance, not design |
| [solar-photovoltaic-installer](https://www.skills.sh/wonsukchoi/domain-experts/solar-photovoltaic-installer) | n/a | n/a | n/a | n/a | n/a | code compliance (NEC), not sizing |
| renewable-energy (omer-metin) | listing only; page 404'd, not verified | | | | | |

Not read in full: afrexai, skills.sh and omer-metin entries are judged from search summaries.

## Gap this skill fills
No skill found uses a **real interval load profile** with **hourly irradiance** and simulates
self-consumption, so existing ones size to annual kWh, which overstates the benefit of big arrays
(export is worth far less than avoided import).

## Tool landscape (what the skill builds on)
- PVGIS (EU JRC): hourly PV series, free API, terrain horizon - used here.
- PVWatts (NREL): fine for yield, monthly weather, tends high; not used.
- pvlib: flexible library, best for shading geometry (see optional shading section in SKILL.md).
- OpenSolar / PVsyst: full design tools; PVsyst is the validation reference.

## Design choices taken from the benchmark
1. Size from interval data, not annual kWh. 2. Hourly simulation with battery, inverter and export limits.
3. Show the marginal EUR per added kWp so the knee is visible. 4. All prices are flagged assumptions.
