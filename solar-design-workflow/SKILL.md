---
name: solar-design-workflow
description: End-to-end home solar design workflow, Ireland-first. Runs a gated, repeatable project - intake interview, data-quality gate, shading survey, array and battery sizing across roof-face and battery options, sensitivity on tariffs and costs, and a written report with a pre-order checklist. Orchestrates the solar-array-sizing and pv-shading-optimiser skills from one project.json. Use when someone wants a full solar design/appraisal ("should I get solar", "design a PV system for my house", "compare these quotes", "what size array and battery"), not just one calculation.
---

# Solar design workflow

One project folder, one `project.json`, five gated stages. Each stage writes to `results/`, so you can stop, correct an input and re-run without redoing everything.
Scripts: `scripts/project.py` (this skill) calls `../solar-array-sizing` and `../pv-shading-optimiser` (install all three folders together).

```
 1 Intake  ->  2 Shading  ->  3 Sizing  ->  4 Sensitivity  ->  5 Report  ->  (quotes in, re-run)
   gate         optional       scenarios      robustness        handover
```

## Stage 0 - Start
`python3 scripts/project.py init ~/solar/<name> --county <County>` then fill `project.json` from the interview below.
Template and field meanings: `templates/intake.json` (azimuth is **compass**: 180 = south, 90 = east, 270 = west).

## Stage 1 - Intake (interview + gate)
Follow `references/intake-interview.md`. Then **run `project.py status DIR`**.
- BLOCKING items must be fixed before anything else runs.
- Warnings are allowed but must be carried into the report (placeholder tariff, synthetic load, no shading survey, existing PV with import-only data).
- Best load data: ESB Networks HDF (`load.type = hdf`). If only annual kWh exists, say the result is indicative and offer to redo with HDF.
- Existing PV? Import-only data under-states usage; use gross consumption (Home Assistant) or pre-PV months.

## Stage 2 - Shading (skip only with a stated reason)
For every face with something nearby (chimney, dormer, tree, taller neighbour): measure positions/heights, write a config per face from
`pv-shading-optimiser/examples/`, set `shading_config` on that face, run `project.py shading DIR`.
Output: shading loss % per face and how many optimisers pay back. Loss feeds stage 3 automatically.
Decision: loss < ~3% and no optimiser pays back -> standard string design; larger -> consider moving panels, other face, or optimisers on the named panels.

## Stage 3 - Sizing
`project.py sizing DIR` runs every combination of: all faces together, each face alone (multi-face roofs) x each `battery_options_kwh`, over the
full year of hourly data, with the SEAI grant and export rules. It prints knee size, NPV, payback, self-consumption and self-sufficiency per scenario and picks the best NPV.
Decisions to make with the user:
- Which faces to use (a second face costs more but lifts self-consumption).
- Battery: only if the NPV column beats the no-battery row after their real battery quote.
- Size: take the **knee** unless export pays well or the roof is the limit; show the max-NPV size alongside.

## Stage 4 - Sensitivity
`project.py sensitivity DIR` reruns the best scenario with import rate +/-20%, export rate -50%/+30%, costs +/-20%.
If the knee size barely moves, state the recommendation as robust; if it jumps, say which input to pin down first (usually export rate or battery price).

## Stage 5 - Report and handover
`project.py report DIR` writes `report.md`: recommendation, options table, shading, sensitivity, assumptions, data warnings, pre-order checklist.
Give the user the headline in chat (kWp, panels, battery verdict, payback, the one assumption that matters) and the file path. Offer to convert/format it for sharing.
`project.py all DIR` does stages 2-5 in one go once the intake is clean.

## Re-run loop (the point of a workflow)
New bill, new quote, load growth (heat pump/EV: raise `annual_kwh` or add the load), shading survey done -> edit `project.json` -> `project.py all DIR`. Keep reports dated.
When quotes arrive: compare their kWp, yield (kWh/kWp ~850-1,000 in Ireland), and price per kWp against the options table; ask installers for hourly assumptions.

## Rules
- Never present placeholder tariffs/costs as findings; say what is assumed.
- Quote only Ireland facts that are sourced in `solar-array-sizing/references/ireland.md`; flag **[verify]** items.
- Not a quote, not a BER/DEAP input, not a structural/planning/grid-connection sign-off.
