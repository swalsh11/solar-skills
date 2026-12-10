#!/usr/bin/env python3
"""Validate the yield used by pv_size.py against PVGIS's own annual calculator (PVcalc, multi-year mean).

  validate_pvgis.py [--tol 4]
Compares mean(2015-2022) hourly-series yield with PVcalc E_y for several Irish sites/orientations; exits 1 if any case is off by > tol %.
Needs network. Results are in VALIDATION.md at the repo root.
"""
import argparse, os, sys
import requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pv_size

CASES = [("Cork", 35, 0), ("Dublin", 35, 0), ("Galway", 30, 0), ("Donegal", 40, 0), ("Dublin", 30, -90), ("Dublin", 30, 90), ("Kerry", 20, -45)]


def pvcalc(lat, lon, tilt, az, loss=14):
    r = requests.get("https://re.jrc.ec.europa.eu/api/v5_3/PVcalc", params=dict(lat=lat, lon=lon, peakpower=1, loss=loss, angle=tilt, aspect=az, outputformat="json"), timeout=60)
    r.raise_for_status(); return r.json()["outputs"]["totals"]["fixed"]["E_y"]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tol", type=float, default=4.0); a = ap.parse_args()
    counties = __import__("json").load(open(os.path.join(pv_size.HERE, "ie_counties.json")))
    worst = 0; print(f"{'site':8s} {'tilt':>4} {'az':>4} {'ours kWh/kWp':>13} {'PVcalc E_y':>11} {'diff %':>7}")
    for c, tilt, az in CASES:
        lat, lon = counties[c.lower()]
        ys = [pv_size.pvgis_1kwp(lat, lon, tilt, az, y, 14) for y in range(2015, 2023)]
        ours = sum(float(s[~((s.index.month == 2) & (s.index.day == 29))].sum()) for s in ys) / len(ys)
        ref = pvcalc(lat, lon, tilt, az); d = 100 * (ours - ref) / ref; worst = max(worst, abs(d))
        print(f"{c:8s} {tilt:4d} {az:4d} {ours:13.0f} {ref:11.0f} {d:7.1f}")
    print(f"worst |diff| = {worst:.1f}% (tolerance {a.tol}%)"); sys.exit(1 if worst > a.tol else 0)


if __name__ == "__main__":
    main()
