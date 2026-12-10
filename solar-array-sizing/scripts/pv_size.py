#!/usr/bin/env python3
"""Load-driven PV array (+ optional battery) sizing.

Combines a real consumption profile with hourly PVGIS yield for 1 kWp and sweeps
array size, simulating hourly self-consumption, export, import and economics.

  pv_size.py --county Cork --tilt 35 --azimuth 0 --hdf HDF_kW.csv            # Ireland (default preset), ESB meter data
  pv_size.py --lat 53.3 --lon -6.3 --tilt 35 --azimuth 0 --annual-kwh 4200    # no meter data: synthetic shape
  pv_size.py ... --csv load.csv --csv-time ts --csv-kwh kwh --csv-minutes 60  # any other source
  pv_size.py ... --ha-csv ha_hourly.csv --battery 5 --max-kwp 9 --json
  pv_size.py ... --country none --day-rate 0.25 --export-rate 0.08            # other countries: supply everything

Azimuth follows PVGIS: 0 = south, -90 = east, +90 = west.
Split roofs: --orient "23:-12:0.6,23:168:0.4" is tilt:azimuth:share (share of kWp).
Requires: numpy, pandas, requests (no pvlib needed).
"""
import argparse, hashlib, json, os, sys
import numpy as np, pandas as pd, requests

TZ = "Europe/Dublin"
HERE = os.path.dirname(os.path.abspath(__file__))
# Regional presets. Values are ASSUMPTIONS to be overridden with a real bill/quote (see references/ireland.md for sources).
PRESETS = {
    "ie": dict(tz="Europe/Dublin", day_rate=0.35, export_rate=0.185, export_kw=6.0, grant="ie", loss=14),
    "none": dict(tz="UTC", day_rate=0.25, export_rate=0.05, export_kw=1e9, grant=0.0, loss=14),
}


def ie_grant(kwp):
    """SEAI Solar Electricity Grant (2026): 700/kWp first 2 kWp + 200/kWp for 2-4 kWp, max 1800. Check eligibility + current values."""
    return min(1800.0, 700 * min(kwp, 2) + 200 * max(0.0, min(kwp, 4) - 2))
CACHE = os.path.expanduser("~/.cache/solar-array-sizing")
PVGIS = "https://re.jrc.ec.europa.eu/api/v5_3/seriescalc"


# ---------------------------------------------------------------- load profiles
def _typical_year(s: pd.Series) -> pd.Series:
    """UTC-indexed kWh series -> 8760 values keyed by (month, day, hour), mean over years."""
    s = s[~((s.index.month == 2) & (s.index.day == 29))]
    g = s.groupby([s.index.month, s.index.day, s.index.hour]).mean()
    return g


def load_hdf(path):
    """ESB Networks HDF (Active Import Interval kW, 30 min, interval-END local time)."""
    df = pd.read_csv(path)
    df = df[df["Read Type"].str.contains("Import", case=False)]
    t = pd.to_datetime(df["Read Date and End Time"], format="%d-%m-%Y %H:%M") - pd.Timedelta(minutes=30)
    t = t.dt.tz_localize(TZ, ambiguous="NaT", nonexistent="shift_forward")
    s = pd.Series(df["Read Value"].values * 0.5, index=t).dropna()
    s = s[s.index.notna()].sort_index()
    s.index = s.index.tz_convert("UTC")
    s = s.resample("1h").sum(min_count=2)  # two half-hours per hour
    return s.dropna()


def load_generic(path, tcol, kcol, minutes, tz):
    """Any CSV: a timestamp column (local time unless tz-aware) and an energy-per-interval kWh column."""
    df = pd.read_csv(path)
    t = pd.to_datetime(df[tcol])
    t = t.dt.tz_localize(tz, ambiguous="NaT", nonexistent="shift_forward") if t.dt.tz is None else t
    s = pd.Series(pd.to_numeric(df[kcol], errors="coerce").values, index=t).dropna()
    s = s[s.index.notna()].sort_index(); s.index = s.index.tz_convert("UTC")
    return s.resample("1h").sum(min_count=max(1, 60 // minutes))


def load_ha_csv(path, col="load"):
    """Home Assistant hourly stats CSV: hour_utc + kWh columns."""
    df = pd.read_csv(path)
    t = pd.to_datetime(df["hour_utc"], utc=True)
    return pd.Series(df[col].values, index=t).dropna()


def synthetic(annual_kwh):
    """Domestic shape: base load + morning/evening peaks, mild winter weighting."""
    idx = pd.date_range("2021-01-01", periods=8760, freq="1h", tz="UTC")
    loc = idx.tz_convert(TZ)
    h = loc.hour.values
    shape = 0.35 + 0.5 * np.exp(-((h - 7.5) ** 2) / 4) + 1.0 * np.exp(-((h - 19) ** 2) / 8)
    season = 1 + 0.2 * np.cos(2 * np.pi * (loc.day_of_year.values - 15) / 365)
    v = shape * season
    return pd.Series(v / v.sum() * annual_kwh, index=idx)


# ---------------------------------------------------------------- PV yield
def pvgis_1kwp(lat, lon, tilt, az, year, loss):
    os.makedirs(CACHE, exist_ok=True)
    key = hashlib.md5(f"{lat:.3f}{lon:.3f}{tilt}{az}{year}{loss}".encode()).hexdigest()
    fp = os.path.join(CACHE, key + ".json")
    if os.path.exists(fp):
        data = json.load(open(fp))
    else:
        r = requests.get(PVGIS, params=dict(lat=lat, lon=lon, peakpower=1, loss=loss, angle=tilt,
                         aspect=az, startyear=year, endyear=year, pvcalculation=1, outputformat="json"), timeout=60)
        r.raise_for_status()
        data = r.json()["outputs"]["hourly"]
        json.dump(data, open(fp, "w"))
    t = pd.to_datetime([d["time"] for d in data], format="%Y%m%d:%H%M", utc=True).floor("1h")
    return pd.Series([d["P"] / 1000 for d in data], index=t)  # kWh per kWp per hour


# ---------------------------------------------------------------- simulation
def simulate(load, y1, kwp, ac_kw, export_kw, bat_kwh, bat_kw, rt_eff, min_soc):
    n = len(load)
    pv = np.minimum(y1 * kwp, ac_kw)
    imp = np.zeros(n); exp = np.zeros(n); soc = bat_kwh * min_soc
    eta = rt_eff ** 0.5; lo = bat_kwh * min_soc
    for i in range(n):
        net = pv[i] - load[i]
        if net >= 0:
            if bat_kwh:
                c = min(net, bat_kw, (bat_kwh - soc) / eta)
                soc += c * eta; net -= c
            exp[i] = min(net, export_kw)
        else:
            need = -net
            if bat_kwh:
                d = min(need, bat_kw, (soc - lo) * eta)
                soc -= d / eta; need -= d
            imp[i] = need
    return pv, imp, exp


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--country", default="ie", choices=list(PRESETS), help="regional defaults (tariffs, grant, tz); ie = Ireland")
    a.add_argument("--county", help="Irish county -> approximate lat/lon (county town)")
    a.add_argument("--lat", type=float); a.add_argument("--lon", type=float)
    a.add_argument("--tilt", type=float, default=35); a.add_argument("--azimuth", type=float, default=0)
    a.add_argument("--orient", help="tilt:az:share,... overrides --tilt/--azimuth")
    a.add_argument("--year", default="avg", help="PVGIS weather year (2005-2023) or 'avg' = mean of 2015-2022 (default; slower first run, then cached)")
    a.add_argument("--loss", type=float, help="PVGIS system loss %% (default 14)")
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument("--hdf", help="ESB Networks HDF kW export (Ireland)"); g.add_argument("--ha-csv"); g.add_argument("--annual-kwh", type=float)
    g.add_argument("--csv", help="generic CSV, needs --csv-time and --csv-kwh")
    a.add_argument("--csv-time"); a.add_argument("--csv-kwh"); a.add_argument("--csv-minutes", type=int, default=60)
    a.add_argument("--ha-col", default="load")
    a.add_argument("--min-kwp", type=float, default=1); a.add_argument("--max-kwp", type=float, default=12)
    a.add_argument("--step", type=float, default=0.5)
    a.add_argument("--panel-w", type=float, help="module watts: snap sweep to whole panels")
    a.add_argument("--inverter-kw", type=float, default=1e9, help="AC limit")
    a.add_argument("--export-kw", type=float, help="export limit kW (Irish single-phase microgen: 6 - confirm with ESB Networks)")
    a.add_argument("--battery", type=float, default=0, help="usable kWh"); a.add_argument("--battery-kw", type=float, default=3)
    a.add_argument("--rt-eff", type=float, default=0.9); a.add_argument("--min-soc", type=float, default=0.1)
    # economics (ASSUMPTIONS: override with real quotes/tariffs)
    a.add_argument("--day-rate", type=float, help="EUR/kWh incl. VAT"); a.add_argument("--night-rate", type=float)
    a.add_argument("--night-start", type=int, default=23); a.add_argument("--night-end", type=int, default=8)
    a.add_argument("--export-rate", type=float, help="EUR/kWh paid for export (Irish CEG)")
    a.add_argument("--fixed-cost", type=float, default=1500); a.add_argument("--cost-per-kwp", type=float, default=900)
    a.add_argument("--battery-cost-per-kwh", type=float, default=550)
    a.add_argument("--grant", help="EUR, or 'auto' (Ireland: SEAI formula by kWp); default per --country")
    a.add_argument("--battery-grant", type=float, default=0, help="EUR flat; unverified - check SEAI")
    a.add_argument("--target-payback", type=float, default=8, help="knee = last increment paying back within N years")
    a.add_argument("--years", type=int, default=25); a.add_argument("--degr", type=float, default=0.005)
    a.add_argument("--discount", type=float, default=0.04); a.add_argument("--price-growth", type=float, default=0.02)
    a.add_argument("--json", action="store_true")
    o = a.parse_args()
    global TZ
    pr = PRESETS[o.country]; TZ = pr["tz"]
    for k in ("day_rate", "export_rate", "export_kw", "loss"):
        if getattr(o, k) is None: setattr(o, k, pr[k])
    grant_mode = pr["grant"] if o.grant is None else o.grant
    if o.county:
        cs = json.load(open(os.path.join(HERE, "ie_counties.json")))
        c = cs.get(o.county.strip().lower().replace("co. ", "").replace("county ", ""))
        if not c: sys.exit(f"unknown county {o.county!r}; known: {', '.join(cs)}")
        o.lat, o.lon = c
    if o.lat is None or o.lon is None: sys.exit("give --county (Ireland) or --lat and --lon")
    if o.csv and not (o.csv_time and o.csv_kwh): sys.exit("--csv needs --csv-time and --csv-kwh")

    # load -> typical year keyed (month, day, hour UTC)
    raw = (load_hdf(o.hdf) if o.hdf else load_ha_csv(o.ha_csv, o.ha_col) if o.ha_csv else
           load_generic(o.csv, o.csv_time, o.csv_kwh, o.csv_minutes, TZ) if o.csv else synthetic(o.annual_kwh))
    ty = _typical_year(raw)
    days = len(raw) / 24
    if o.hdf or o.ha_csv or o.csv:
        print(f"# load data: {raw.index.min():%Y-%m-%d} -> {raw.index.max():%Y-%m-%d}, {days:.0f} days, "
              f"{raw.sum() / days * 365:.0f} kWh/yr annualised", file=sys.stderr)
        if days < 330: print("# WARNING: <1 year of data; seasonal gaps are filled with zeros/means", file=sys.stderr)

    # PV yield per kWp (blend orientations)
    ors = [tuple(map(float, s.split(":"))) for s in o.orient.split(",")] if o.orient else [(o.tilt, o.azimuth, 1.0)]
    years = list(range(2015, 2023)) if str(o.year) == "avg" else [int(o.year)]
    def blend(yr):
        return _typical_year(sum(sh * pvgis_1kwp(o.lat, o.lon, t, az, yr, o.loss) for t, az, sh in ors) / sum(s[2] for s in ors))
    yt = sum(blend(yr) for yr in years) / len(years)
    keys = ty.index.intersection(yt.index)
    miss = len(yt) - len(keys)
    L = ty.reindex(yt.index).interpolate().bfill().ffill().values  # fill hours absent from meter data
    Y = yt.values
    if miss: print(f"# note: {miss} hours had no meter data (interpolated)", file=sys.stderr)
    ref = pd.date_range("2021-01-01", periods=8760, freq="1h", tz="UTC").tz_convert(TZ)
    ref_h = pd.Series(ref.hour.values, index=pd.MultiIndex.from_arrays([ref.tz_convert("UTC").month, ref.tz_convert("UTC").day, ref.tz_convert("UTC").hour]))
    lh = ref_h.reindex(yt.index).values
    if o.night_rate is not None:
        night = (lh >= o.night_start) | (lh < o.night_end); rate = np.where(night, o.night_rate, o.day_rate)
    else:
        rate = np.full(len(L), o.day_rate)

    base_cost = float((L * rate).sum())
    annual_load = float(L.sum()); yield_kwh_kwp = float(Y.sum())
    sizes = np.arange(o.min_kwp, o.max_kwp + 1e-9, o.step)
    if o.panel_w:
        n = np.unique(np.round(sizes * 1000 / o.panel_w).astype(int)); sizes = n * o.panel_w / 1000
    rows = []
    for k in sizes:
        pv, imp, exp = simulate(L, Y, k, o.inverter_kw, o.export_kw, o.battery, o.battery_kw, o.rt_eff, o.min_soc)
        pvt = float(pv.sum()); ex = float(exp.sum()); im = float(imp.sum())
        direct_batt = annual_load - im                      # load served by PV (direct + battery)
        gr = ie_grant(k) if grant_mode == "ie" or str(grant_mode).lower() == "auto" else float(grant_mode)
        capex = o.fixed_cost + o.cost_per_kwp * k + o.battery_cost_per_kwh * o.battery - gr - (o.battery_grant if o.battery else 0)
        save1 = base_cost - float((imp * rate).sum()) + ex * o.export_rate
        npv = -capex; cum = -capex; pay = None
        for yr in range(1, o.years + 1):
            s = save1 * (1 - o.degr) ** (yr - 1) * (1 + o.price_growth) ** (yr - 1)
            npv += s / (1 + o.discount) ** yr; cum += s
            if pay is None and cum >= 0: pay = yr
        rows.append(dict(kwp=round(float(k), 2), pv_kwh=round(pvt), self_consumed_kwh=round(direct_batt), exported_kwh=round(ex),
                         imported_kwh=round(im), self_consumption_pct=round(100 * direct_batt / pvt, 1) if pvt else 0,
                         self_sufficiency_pct=round(100 * direct_batt / annual_load, 1), saving_eur_y1=round(save1),
                         capex_eur=round(capex), payback_yr=pay, npv_eur=round(npv),
                         marginal_eur_per_kwp_y1=None))
    for i in range(1, len(rows)):
        dk = rows[i]["kwp"] - rows[i - 1]["kwp"]
        rows[i]["marginal_eur_per_kwp_y1"] = round((rows[i]["saving_eur_y1"] - rows[i - 1]["saving_eur_y1"]) / dk)
    best_npv = max(rows, key=lambda r: r["npv_eur"])
    # knee: largest array whose last increment (EUR/kWp/yr) still pays back within the target
    thr = o.cost_per_kwp / o.target_payback
    knee = [r for r in rows if r["marginal_eur_per_kwp_y1"] is None or r["marginal_eur_per_kwp_y1"] >= thr][-1]
    out = dict(site=dict(lat=o.lat, lon=o.lon, orientations=ors, pvgis_year=o.year, yield_kwh_per_kwp=round(yield_kwh_kwp)),
               annual_load_kwh=round(annual_load), battery_kwh=o.battery, baseline_bill_eur=round(base_cost),
               recommended_max_npv_kwp=best_npv["kwp"], recommended_knee_kwp=knee["kwp"], sweep=rows,
               assumptions=dict(day_rate=o.day_rate, night_rate=o.night_rate, export_rate=o.export_rate, cost_per_kwp=o.cost_per_kwp,
                                fixed_cost=o.fixed_cost, battery_cost_per_kwh=o.battery_cost_per_kwh, grant=str(grant_mode), country=o.country, years=o.years,
                                degradation=o.degr, discount=o.discount, price_growth=o.price_growth))
    if o.json:
        print(json.dumps(out, indent=1, default=str)); return
    print(f"Load {annual_load:.0f} kWh/yr | PV yield {yield_kwh_kwp:.0f} kWh/kWp | baseline bill EUR {base_cost:.0f}/yr | battery {o.battery} kWh")
    print(f"{'kWp':>5} {'PV kWh':>7} {'SC%':>5} {'SS%':>5} {'export':>7} {'import':>7} {'save/y':>7} {'capex':>7} {'pay':>4} {'NPV':>7} {'marg/kWp':>8}")
    for r in rows:
        mark = " <- knee" if r is knee else (" <- max NPV" if r is best_npv else "")
        print(f"{r['kwp']:5.1f} {r['pv_kwh']:7d} {r['self_consumption_pct']:5.1f} {r['self_sufficiency_pct']:5.1f} {r['exported_kwh']:7d} "
              f"{r['imported_kwh']:7d} {r['saving_eur_y1']:7d} {r['capex_eur']:7d} {str(r['payback_yr']):>4} {r['npv_eur']:7d} "
              f"{str(r['marginal_eur_per_kwp_y1']):>8}{mark}")
    print("SC = share of PV used on site; SS = share of load met by PV. Economics use ASSUMED prices - override with quotes.")


if __name__ == "__main__":
    main()
