#!/usr/bin/env python3
"""Validate the PV model and battery logic against MEASURED data from your own system.

  validate_measured.py --csv ha_hourly.csv --county Cork --faces "22.5:168:10,22.5:348:11" --panel-w 485 [--battery 5.1 --battery-kw 3]

CSV columns (hourly, kWh per hour, UTC start): hour_utc, pv, load, imp, exp, bch, bdis   (bch/bdis optional; see solar-array-sizing/scripts/ha_export_load.py)
--faces is tilt:compass_azimuth:panel_count,... (180 = south).
Part 1: same-weather PV check - fetches actual hourly radiation for the measured period from Open-Meteo (ERA5), models the array with pvlib, compares.
Part 2: energy-balance sanity of the measured data and a replay of the greedy self-consumption battery on measured load + PV.
Sends only the county-town lat/lon and the date range to Open-Meteo. Needs the pvlib/shapely venv (see pv-shading-optimiser/SKILL.md).
"""
import argparse, json, os, sys
import numpy as np, pandas as pd, pvlib, requests
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "solar-array-sizing", "scripts"))
import pv_size


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", required=True); ap.add_argument("--county"); ap.add_argument("--lat", type=float); ap.add_argument("--lon", type=float)
    ap.add_argument("--faces", required=True); ap.add_argument("--panel-w", type=float, required=True); ap.add_argument("--loss", type=float, default=14)
    ap.add_argument("--ac-kw", type=float, default=1e9); ap.add_argument("--battery", type=float, default=0); ap.add_argument("--battery-kw", type=float, default=3)
    ap.add_argument("--rt-eff", type=float, default=0.9); a = ap.parse_args()
    if a.county:
        a.lat, a.lon = json.load(open(os.path.join(pv_size.HERE, "ie_counties.json")))[a.county.lower()]
    ha = pd.read_csv(a.csv).dropna(); ha["t"] = pd.to_datetime(ha.hour_utc, utc=True); ha = ha.set_index("t")
    s, e = ha.index.min().date(), ha.index.max().date()
    r = requests.get("https://archive-api.open-meteo.com/v1/archive", params=dict(latitude=a.lat, longitude=a.lon, start_date=str(s), end_date=str(e),
        hourly="shortwave_radiation,direct_normal_irradiance,diffuse_radiation,temperature_2m,wind_speed_10m", timezone="UTC"), timeout=90).json()
    h = pd.DataFrame(r["hourly"]); h["time"] = pd.to_datetime(h.time, utc=True); h = h.set_index("time")
    h.index = h.index - pd.Timedelta(hours=1)                      # Open-Meteo = mean of preceding hour; HA hour starts at T
    mid = h.index + pd.Timedelta(minutes=30)
    sp = pvlib.solarposition.get_solarposition(mid, a.lat, a.lon); sp.index = h.index
    ext = pd.Series(np.asarray(pvlib.irradiance.get_extra_radiation(mid), dtype=float).ravel()[-len(mid):], index=h.index)
    tot = 0
    for f in a.faces.split(","):
        tilt, az, n = f.split(":"); tilt, az, n = float(tilt), float(az), int(n)
        poa = pvlib.irradiance.get_total_irradiance(tilt, az, sp.apparent_zenith, sp.azimuth, h.direct_normal_irradiance, h.shortwave_radiation,
                                                    h.diffuse_radiation, dni_extra=ext, model="perez", albedo=0.2)["poa_global"].fillna(0)
        tc = pvlib.temperature.sapm_cell(poa, h.temperature_2m, h.wind_speed_10m, -3.47, -0.0594, 3)
        tot = tot + pvlib.pvsystem.pvwatts_dc(poa, tc, n * a.panel_w / 1000, -0.0035).clip(lower=0) * (1 - a.loss / 100)
    d = pd.DataFrame({"meas": ha.pv, "model": tot}).dropna(); d["model"] = d.model.clip(upper=a.ac_kw)
    print(f"== Part 1: PV, same weather ({s} to {e}, {len(d)} h)\nmeasured {d.meas.sum():.0f} kWh | model {d.model.sum():.0f} kWh | measured/model {100*d.meas.sum()/d.model.sum():.1f}%")
    m = d.groupby(d.index.month).sum(); m["meas/model %"] = (100 * m.meas / m.model).round(1); print(m.round(0).to_string())
    dd = d.resample("D").sum(); hh = d[d.meas > 0.2]
    print(f"daily r {np.corrcoef(dd.meas, dd.model)[0,1]:.3f} | hourly r {np.corrcoef(hh.meas, hh.model)[0,1]:.3f} | hourly NMBE {100*(hh.model-hh.meas).sum()/hh.meas.sum():+.1f}% | NRMSE {100*np.sqrt(((hh.model-hh.meas)**2).mean())/hh.meas.mean():.0f}%")
    if {"load", "imp", "exp"} <= set(ha.columns):
        b = ha.reindex(columns=["pv", "load", "imp", "exp", "bch", "bdis"]).fillna(0)
        src = b.imp + b.pv + b.bdis; snk = b.exp + b.bch + b.load
        print(f"\n== Part 2: energy balance: sources {src.sum():.0f} kWh, sinks {snk.sum():.0f} kWh, unaccounted {src.sum()-snk.sum():.0f} kWh ({100*(src.sum()-snk.sum())/src.sum():.1f}% of sources = conversion losses)")
        if b.bch.sum() > 0: print(f"measured battery discharge/charge = {b.bdis.sum()/b.bch.sum():.3f} (DC-side round trip; the model default {a.rt_eff} also covers conversion losses)")
        print(f"measured: import {b.imp.sum():.0f}  export {b.exp.sum():.0f}")
        for bat, lab in ((0, "no battery"), (a.battery, "greedy battery")):
            if lab == "greedy battery" and not bat: continue
            _, imp, exp = pv_size.simulate(b.load.values, b.pv.values, 1.0, a.ac_kw, 1e9, bat, a.battery_kw, a.rt_eff, 0.1)
            print(f"replay {lab:15s}: import {imp.sum():.0f}  export {exp.sum():.0f}")
        print("A real controller that grid-charges (tariff arbitrage) will import MORE than the greedy replay; that gap is control strategy, not model error.")


if __name__ == "__main__":
    main()
