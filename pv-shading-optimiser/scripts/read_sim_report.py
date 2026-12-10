#!/usr/bin/env python3
"""Summarise a design-app hourly "Simulation Report" CSV (header row + units row + 8760 data rows) and sanity-check it.

  read_sim_report.py REPORT.csv [REPORT2.csv ...]

Columns are read BY NAME. Notes when data rows are wider than the header (extra trailing columns are ignored)
and when annual GTI is implausible (< 600 or > 1600 kWh/m2 for temperate Europe). Use to reconcile app reports with shade_model.py.
"""
import csv, sys
import pandas as pd

KEYS = ["GTI", "Nominal Energy", "Irradiance Shading Loss", "Shading Electrical Loss", "Optimizer Max Input Current Loss",
        "Optimizer Max Input Power Loss", "Optimizer Loss", "Array Energy", "Clipping Loss", "Export Limitation Loss",
        "Consumption", "Self-consumption", "Imported", "Exported"]

for path in sys.argv[1:]:
    rows = list(csv.reader(open(path)))
    head, units, data = rows[0], rows[1], rows[2:]
    widths = {len(r) for r in data if r}
    print(f"\n== {path}\n header cols {len(head)}, units cols {len(units)}, data widths {sorted(widths)}, rows {len(data)}")
    if widths != {len(head)}:
        print(" note: data rows have extra trailing column(s) (usually a 2nd price column) - ignored; by-name totals unaffected")
    df = pd.DataFrame([r[:len(head)] for r in data], columns=head).drop(columns=[head[0]]).apply(pd.to_numeric, errors="coerce")
    u = dict(zip(head, units))
    for k in KEYS:
        if k in df:
            s = df[k].replace([float("inf")], float("nan")).sum(); un = u.get(k, "")
            print(f" {k:34s} {s:14.1f} {un}" + (f"  = {s/1000:.1f} k{un.split('/')[0] if un.startswith('W') else un}" if un else ""))
    gti = df["GTI"].sum() / 1000 if "GTI" in df else None
    if gti is not None:
        print(f" annual GTI = {gti:.0f} kWh/m2" + ("  <-- IMPLAUSIBLE, check export/units" if not 600 <= gti <= 1600 else ""))
    if "Nominal Energy" in df and "Array Energy" in df and df["Nominal Energy"].sum() > 0:
        print(f" Array/Nominal = {df['Array Energy'].sum()/df['Nominal Energy'].sum():.3f}")
