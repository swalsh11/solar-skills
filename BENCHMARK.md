# Benchmark: similar solar skills and tools (checked 2026-12-10)

Method: each repo's README and SKILL.md/main script were read (marked below); anything not visible is "not stated". Counts and stars change.

## Skills / agent tools

| Project | Type | Load data | Irradiance | Battery | Tariffs / region | Shading | Workflow | Scripts + tests |
|---|---|---|---|---|---|---|---|---|
| **this repo** (3 skills) | agent skills | interval (ESB HDF, CSV, HA) or annual | PVGIS hourly, 2015-22 mean | hourly dispatch | IE: SEAI grant, CEG export, day/night; `--country none` generic | hourly geometric + bypass-diode + optimiser value | gated 5 stages, `project.json`, re-run, report | scripts yes; 26 tests + evals |
| [felixkarevo/solarenergy-photovoltaic-agent-skills](https://github.com/felixkarevo/solarenergy-photovoltaic-agent-skills) | agent skill + 10 references | appliance W x hours (rule of thumb) | peak-sun-hour / specific-yield anchors, monthly | formula (autonomy / DoD) | German/EU | word rating only | gated 8-step decision sequence; no state/report | none; `evals.json` prompts |
| [marfillaster/solar-skills](https://github.com/marfillaster/solar-skills) | Claude plugin, 3 skills | **real** hourly from SolisCloud/Deye export | none (analyses existing system) | empirical from measured data | flat/tiered/TOU, user region | none | export -> analyse, 9-question intake, md report | stdlib scripts, 180 tests |
| [emconsulting-ai/solar-pv-proposal-skill](https://github.com/emconsulting-ai/solar-pv-proposal-skill) | agent skill | monthly kWh | company productivity constant | not modelled | Brazil, commercial | none | gated: questions -> calc.json -> deck -> verification pass | `calc_solar.py`; no tests stated |
| [ampworth/mcp](https://github.com/ampworth/mcp) | hosted MCP, 15 tools | annual kWh | not stated (MCS methods) | in output; model not stated | UK (MCS, G98/G99) | sunpath table factor (MGD 005) | stateless tools | source not public; inputs sent to a remote server |
| [muliroZ/CSolar](https://github.com/muliroZ/CSolar) | Python CLI (built with Claude Code) | spreadsheet or measured curve | PVGIS + pvlib | not stated | Brazil | none | `validar` (all problems at once) -> `analisar` -> HTML/PDF | pytest vs recorded PVGIS fixtures |
| [AntoG00/PVLab](https://github.com/AntoG00/PVLab) | local web app | real 15-min/hourly CSV | PVGIS 6 + Open-Meteo, hourly | AC/DC dispatch + degradation | Italy (ARERA, deductions) | fraction per roof plane (manual) | interactive views, SQLite profiles | pytest + UI tests; PolyForm Noncommercial licence |
| [BREOS](https://pypi.org/project/breos/) | Python lib + CLI | annual kWh / custom profile | PVGIS TMY, Open-Meteo, pvlib | aging models, NSGA-II sizing | flat/TOU, PT presets | not stated | config sweeps, Monte Carlo | CLI + CI |

Not read: `pv-sizing` (PyPI served a bot-challenge page), the omer-metin renewable-energy skill (404 in the first pass), and the afrexai, skills.sh and agensi entries (first pass: summaries only; agensi page read: interview-only, PSH rule of thumb, no scripts). The spacecraft array-sizing skill is not terrestrial.

## Where this repo is ahead
1. Only agent-skill set found that sizes from **real interval load + hourly PVGIS** and shows marginal value per kWp (felixkarevo/emconsulting use rules of thumb; ampworth annual kWh).
2. Only one with **geometric hourly shading and optimiser payback** (others: none, word ratings, sunpath tables or manual fractions).
3. Only one covering **Irish** grant, export and meter-data format (ESB HDF); none of the others target Ireland.
4. Gated project with state file, re-run loop and sensitivity table in one skill (closest: emconsulting's gated proposal, felixkarevo's decision sequence).
5. Runs locally; no data leaves except the PVGIS request (ampworth sends inputs to a hosted server).

## Where others are ahead (gaps to close)
| Gap | Seen in | Action |
|---|---|---|
| ~~No automated tests~~ done | marfillaster (180), CSolar (fixtures), PVLab | 27 pytest tests on a recorded PVGIS year; mutation-checked (see VALIDATION.md) |
| ~~No skill evals~~ done | felixkarevo `evals.json` | `evals/evals.json`, 11 prompts with must/should checks |
| No battery ageing / cost of cycling | BREOS, PVLab, marfillaster | optional degradation + replacement cost in NPV |
| Hourly resolution only | PVLab (15-min) | optional 30-min dispatch for ESB HDF |
| Report is markdown only | CSolar (HTML/PDF), emconsulting (deck) | optional HTML/docx export; verification pass that recomputes headline numbers from results/ |
| No pull from live inverter data | marfillaster (SolisCloud/Deye export) | HA exporter exists; add local-inverter path for gross consumption |
| Single-objective (knee/NPV) | BREOS NSGA-II | optional Pareto of NPV vs self-sufficiency vs capex |
| Safety/electrical design (strings, voltage, protection) | felixkarevo | out of scope; point to installer + RECI/ESB rules in the report |

## Take-aways
- Keep the niche: **data-driven + Irish + shading + workflow**. Do not chase off-grid/camper design (felixkarevo) or commercial decks (emconsulting).
- Credibility work done: tests, evals, yield validated against PVGIS PVcalc (worst 2.3%, CSolar tolerates +/-4%). Validated once against a measured system and an installer design-app report (see VALIDATION.md). Next: a second site and a commercial tool, battery ageing, grid-charging dispatch.
- Licensing note: PVLab is PolyForm Noncommercial - do not copy code; ideas only.
