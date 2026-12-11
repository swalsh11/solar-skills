# solar-skills

Three [Claude](https://claude.com/claude-code) skills for home solar design, built for Ireland and usable anywhere.

| Skill | What it answers |
|---|---|
| [`solar-design-workflow`](solar-design-workflow/SKILL.md) | **Start here.** Gated end-to-end project: intake -> shading -> sizing scenarios -> sensitivity -> report with pre-order checklist, driven by one `project.json`; re-run when bills or quotes change. |
| [`solar-array-sizing`](solar-array-sizing/SKILL.md) | How many kWp (and is a battery worth it) for **my actual usage**? Hourly PVGIS yield x real smart-meter data (ESB Networks HDF, any CSV, Home Assistant) -> self-consumption, export, payback, NPV, marginal value per extra kWp. |
| [`pv-shading-optimiser`](pv-shading-optimiser/SKILL.md) | How much does a chimney/tree/gable cost me, and do module-level optimisers pay back? 3D shadow geometry + real beam irradiance + bypass-diode string model. |

Most solar-sizing skills use annual kWh and peak-sun-hours rules of thumb; these simulate every hour against a real load profile
(see [BENCHMARK.md](BENCHMARK.md)).

## Install
```bash
git clone https://github.com/swalsh11/solar-skills.git
cp -r solar-skills/solar-design-workflow solar-skills/solar-array-sizing solar-skills/pv-shading-optimiser ~/.claude/skills/
pip install numpy pandas requests                       # sizing
python3 -m venv ~/.venvs/pvshade && ~/.venvs/pvshade/bin/pip install pvlib shapely pandas numpy requests   # shading
```
Run the workflow: `python3 solar-design-workflow/scripts/project.py init ~/solar/home --county Cork`, edit `project.json`, then `project.py status|all ~/solar/home`.
Or just ask Claude things like "size a solar array for my ESB data" or "will my chimney shade these panels?". The scripts also run standalone:
```bash
python3 solar-array-sizing/scripts/pv_size.py --county Cork --tilt 35 --azimuth 0 --annual-kwh 4200
~/.venvs/pvshade/bin/python pv-shading-optimiser/scripts/shade_model.py pv-shading-optimiser/examples/ie_semi_chimney_south.json
```

## Ireland
County coordinates, SEAI grant formula, Clean Export Guarantee default, ESB HDF import and a sourced rules/assumptions sheet
([`references/ireland.md`](solar-array-sizing/references/ireland.md)). Other countries: `--country none` and supply your own rates.

## Quality
27 offline tests (`pip install pytest && pytest -q`), 11 skill evals in [`evals/evals.json`](evals/evals.json), and a live check that yields match PVGIS within 2.3%, and a validation against a measured system and an installer report ([VALIDATION.md](VALIDATION.md); reproduce with `validation/validate_measured.py`). Benchmark against similar tools: [BENCHMARK.md](BENCHMARK.md).

## Disclaimer
Design estimates only - not a quote, not a BER/DEAP input, not a grid-connection or structural assessment.
Tariffs, costs and grants in the defaults are placeholders; items marked **[verify]** in the Ireland reference were not confirmed from official sources.
Yield data comes from the EU [PVGIS](https://re.jrc.ec.europa.eu/pvg_tools/en/) service (subject to its terms of use); no data is sent anywhere else.

## License
MIT
