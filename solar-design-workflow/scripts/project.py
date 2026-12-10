#!/usr/bin/env python3
"""Solar design project runner: intake -> status gates -> sizing -> shading -> sensitivity -> report.

  project.py init DIR [--county Cork]      copy intake template into DIR/project.json
  project.py status DIR                    stage checklist + missing inputs (gate before running)
  project.py shading DIR                   run shade_model for each roof face with a shading_config
  project.py sizing DIR                    run pv_size for each battery option (+ split-face scenario), saves results/
  project.py sensitivity DIR               +/-20%% on tariffs, export and costs for the best scenario
  project.py report DIR                    write DIR/report.md from results/
  project.py all DIR                       shading -> sizing -> sensitivity -> report
Needs the sibling folders solar-array-sizing and pv-shading-optimiser (same parent as this skill).
"""
import argparse, copy, json, os, re, shutil, subprocess, sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SIZE = os.path.join(ROOT, "solar-array-sizing", "scripts", "pv_size.py")
SHADE = os.path.join(ROOT, "pv-shading-optimiser", "scripts", "shade_model.py")
TEMPLATE = os.path.join(HERE, "..", "templates", "intake.json")


def load(d): return json.load(open(os.path.join(d, "project.json")))
def res(d, n): return os.path.join(d, "results", n)
def rd(d, n):
    p = res(d, n); return json.load(open(p)) if os.path.exists(p) else None
def run(cmd, log):
    os.makedirs(os.path.dirname(log), exist_ok=True)
    r = subprocess.run(cmd, capture_output=True, text=True)
    open(log, "w").write(r.stderr + ("\n" + r.stdout if r.returncode else ""))
    if r.returncode: sys.exit(f"FAILED: {' '.join(cmd[:3])} ...\n{r.stderr[-800:]}{r.stdout[-400:]}")
    return r.stdout, r.stderr


def issues(p):
    """(blocking, warnings) for the intake gate."""
    b, w = [], []
    s = p["site"]
    if not (s.get("county") or (s.get("lat") and s.get("lon"))): b.append("site: give county or lat+lon")
    L = p["load"]
    if L["type"] == "annual":
        if not L.get("annual_kwh"): b.append("load: annual_kwh missing")
        else: w.append("load is a synthetic shape from annual kWh - get ESB HDF / interval data for a firm answer")
    elif not L.get("path") or not os.path.exists(os.path.expanduser(L["path"] or "")): b.append("load: path missing or not found")
    if L["type"] == "csv" and not (L.get("csv_time") and L.get("csv_kwh")): b.append("load: csv needs csv_time and csv_kwh")
    if p.get("has_existing_pv") and L["type"] in ("hdf",): w.append("existing PV + import-only data: load is under-stated; use gross consumption or pre-PV months")
    faces = p["roof"]["faces"]
    if not faces: b.append("roof: no faces")
    for f in faces:
        if f.get("tilt") is None or f.get("azimuth") is None: b.append(f"roof face {f.get('name')}: tilt/azimuth missing")
        if not f.get("max_kwp"): w.append(f"face {f.get('name')}: no max_kwp (roof capacity) - sweep default 12 kWp may exceed the roof")
        if f.get("shading_config") is None: w.append(f"face {f.get('name')}: no shading survey - shading ignored")
    if not p["module"].get("wp"): b.append("module.wp missing")
    t = p["tariff"]
    if t.get("day_rate") in (None, 0.35): w.append("tariff.day_rate is the placeholder 0.35 - read it from a bill")
    if p["costs"]["per_kwp"] == 900 and p["costs"]["fixed"] == 1500: w.append("costs are placeholders - use quotes")
    return b, w


def cmd_init(a):
    os.makedirs(a.dir, exist_ok=True); dst = os.path.join(a.dir, "project.json")
    if os.path.exists(dst): sys.exit("project.json exists; not overwriting")
    p = json.load(open(TEMPLATE))
    if a.county: p["site"]["county"] = a.county
    json.dump(p, open(dst, "w"), indent=2); print("created", dst, "- fill it in, then: project.py status", a.dir)


def cmd_status(a):
    p = load(a.dir); b, w = issues(p)
    rows = [("1 intake gate", not b), ("2 shading", rd(a.dir, "shading.json") is not None or all(f.get("shading_config") is None for f in p["roof"]["faces"])),
            ("3 sizing", rd(a.dir, "sizing.json") is not None), ("4 sensitivity", rd(a.dir, "sensitivity.json") is not None),
            ("5 report", os.path.exists(os.path.join(a.dir, "report.md")))]
    for n, ok in rows: print(f" [{'x' if ok else ' '}] {n}")
    for x in b: print("  BLOCKING:", x)
    for x in w: print("  warn:", x)
    if not b: print("next:", next((n for n, ok in rows[1:] if not ok), "done"))
    return b


def py_shade(p): return p.get("venv_python") or (os.path.expanduser("~/.venvs/pvshade/bin/python") if os.path.exists(os.path.expanduser("~/.venvs/pvshade/bin/python")) else sys.executable)


def cmd_shading(a):
    p = load(a.dir); out = {}
    for f in p["roof"]["faces"]:
        if not f.get("shading_config"): continue
        cfgp = os.path.join(a.dir, f["shading_config"]) if not os.path.isabs(f["shading_config"]) else f["shading_config"]
        cfg = json.load(open(cfgp))
        if "county" not in cfg["site"] and "lat" not in cfg["site"]:
            cfg["site"].update({k: v for k, v in p["site"].items() if v}); json.dump(cfg, open(cfgp, "w"), indent=1)
        o, _ = run([py_shade(p), SHADE, cfgp, "--json", "--target-payback", str(p["target_payback_years"])], res(a.dir, f"shading_{f['name']}.log"))
        d = json.loads(o); out[f["name"]] = d; json.dump(d, open(res(a.dir, f"shading_{f['name']}.json"), "w"), indent=1)
        print(f"{f['name']}: shading loss {d['shading_loss_pct']}% ({d['shading_loss_no_optimisers_kwh']} kWh/yr); recommended optimisers {d['recommended_optimisers']}")
    json.dump(out, open(res(a.dir, "shading.json"), "w"), indent=1)


def size_cmd(p, battery, faces_mode, scale=None, loss=None, year="avg"):
    s, L, t, c, sy = p["site"], p["load"], p["tariff"], p["costs"], p["system"]; sc = scale or {}
    cmd = [sys.executable, SIZE, "--json", "--year", str(year)]
    cmd += ["--county", s["county"]] if s.get("county") else ["--lat", str(s["lat"]), "--lon", str(s["lon"])]
    ld = {"hdf": ["--hdf", L.get("path")], "ha": ["--ha-csv", L.get("path")], "annual": ["--annual-kwh", str(L.get("annual_kwh"))],
          "csv": ["--csv", L.get("path"), "--csv-time", str(L.get("csv_time")), "--csv-kwh", str(L.get("csv_kwh")), "--csv-minutes", str(L.get("csv_minutes", 60))]}[L["type"]]
    cmd += [os.path.expanduser(x) if x and str(x).startswith("~") else x for x in ld]
    fs = p["roof"]["faces"]
    use = fs if faces_mode == "all" else [f for f in fs if f["name"] == faces_mode]
    tot = sum(f.get("share", 1) for f in use)
    cmd += ["--orient", ",".join(f"{f['tilt']}:{f['azimuth'] - 180}:{f.get('share', 1) / tot:.4f}" for f in use)]
    cap = sum(f["max_kwp"] for f in use if f.get("max_kwp"))
    if cap: cmd += ["--max-kwp", str(cap)]
    cmd += ["--panel-w", str(p["module"]["wp"]), "--step", "0.5", "--export-kw", str(sy.get("export_kw") or 6),
            "--day-rate", str(t["day_rate"] * sc.get("rate", 1)), "--export-rate", str(t["export_rate"] * sc.get("export", 1)),
            "--fixed-cost", str(c["fixed"] * sc.get("cost", 1)), "--cost-per-kwp", str(c["per_kwp"] * sc.get("cost", 1)),
            "--battery-cost-per-kwh", str(c["battery_per_kwh"] * sc.get("cost", 1)), "--target-payback", str(p["target_payback_years"])]
    if sy.get("inverter_kw"): cmd += ["--inverter-kw", str(sy["inverter_kw"])]
    if t.get("night_rate"): cmd += ["--night-rate", str(t["night_rate"] * sc.get("rate", 1)), "--night-start", str(t["night_start"]), "--night-end", str(t["night_end"])]
    if p.get("grant") not in (None, "auto"): cmd += ["--grant", str(p["grant"])]
    if battery: cmd += ["--battery", str(battery)]
    if loss: cmd += ["--loss", f"{loss:.2f}"]
    return cmd


def shade_loss_pct(a, p, mode="all"):
    sh = rd(a, "shading.json") or {}
    fs = [f for f in p["roof"]["faces"] if mode in ("all", f["name"])]; num = den = 0
    for f in fs:
        d = sh.get(f["name"])
        if d: num += d["shading_loss_pct"] * f.get("share", 1)
        den += f.get("share", 1)
    return num / den if den else 0.0


def pick(r):  # recommendation row = knee size
    return next(x for x in r["sweep"] if x["kwp"] == r["recommended_knee_kwp"])


def cmd_sizing(a):
    p = load(a.dir); b, _ = issues(p)
    if b: sys.exit("intake gate failed:\n  " + "\n  ".join(b))
    out = {"shading_loss_pct_applied": round(shade_loss_pct(a.dir, p), 2), "scenarios": []}
    modes = ["all"] + ([f["name"] for f in p["roof"]["faces"]] if len(p["roof"]["faces"]) > 1 else [])
    for mode in modes:
        sl = shade_loss_pct(a.dir, p, mode); loss = (1 - (1 - 0.14) * (1 - sl / 100)) * 100 if sl else None
        for bat in p["battery_options_kwh"]:
            o, e = run(size_cmd(p, bat, mode, loss=loss), res(a.dir, f"sizing_{mode}_{bat}.log"))
            r = json.loads(o); r["_log"] = e.strip(); r["scenario"] = {"faces": mode, "battery_kwh": bat}; out["scenarios"].append(r)
            k = pick(r); print(f"faces={mode:8s} battery={bat:>4}: knee {r['recommended_knee_kwp']} kWp  NPV {k['npv_eur']}  payback {k['payback_yr']}  SC {k['self_consumption_pct']}%  SS {k['self_sufficiency_pct']}%")
    best = max(out["scenarios"], key=lambda r: pick(r)["npv_eur"]); out["best"] = best["scenario"]
    json.dump(out, open(res(a.dir, "sizing.json"), "w"), indent=1); print("best scenario by NPV:", out["best"])


def cmd_sensitivity(a):
    p = load(a.dir); sz = rd(a.dir, "sizing.json") or sys.exit("run sizing first")
    best = sz["best"]; sl = shade_loss_pct(a.dir, p, best["faces"]); loss = (1 - 0.86 * (1 - sl / 100)) * 100 if sl else None
    cases = [("base", {}), ("import rate -20%", {"rate": .8}), ("import rate +20%", {"rate": 1.2}), ("export rate -50%", {"export": .5}),
             ("export rate +30%", {"export": 1.3}), ("costs +20%", {"cost": 1.2}), ("costs -20%", {"cost": .8})]
    out = []
    for n, sc in cases:
        o, _ = run(size_cmd(p, best["battery_kwh"], best["faces"], sc, loss), res(a.dir, "sens.log")); r = json.loads(o); k = pick(r)
        out.append({"case": n, "knee_kwp": r["recommended_knee_kwp"], "max_npv_kwp": r["recommended_max_npv_kwp"], "npv_eur": k["npv_eur"], "payback_yr": k["payback_yr"]})
        print(f"{n:18s} knee {r['recommended_knee_kwp']} kWp  NPV {k['npv_eur']}  payback {k['payback_yr']}")
    json.dump(out, open(res(a.dir, "sensitivity.json"), "w"), indent=1)


def cmd_report(a):
    p = load(a.dir); sz = rd(a.dir, "sizing.json") or sys.exit("run sizing first"); sh = rd(a.dir, "shading.json") or {}; se = rd(a.dir, "sensitivity.json")
    b, w = issues(p); best = next(r for r in sz["scenarios"] if r["scenario"] == sz["best"]); k = pick(best)
    n = round(k["kwp"] * 1000 / p["module"]["wp"])
    L = []; A = L.append
    A(f"# Solar design report - {p['name']}\n\n_Generated {date.today()} by solar-design-workflow. Estimate only: not a quote, not a BER/DEAP input._\n")
    A("## Recommendation\n")
    A(f"- **Array:** {k['kwp']} kWp ({n} x {p['module']['wp']} W), faces: {sz['best']['faces']}; **battery:** {sz['best']['battery_kwh']} kWh")
    A(f"- Annual PV {k['pv_kwh']} kWh; self-consumption {k['self_consumption_pct']}%; self-sufficiency {k['self_sufficiency_pct']}%; export {k['exported_kwh']} kWh")
    A(f"- Saving year 1: EUR {k['saving_eur_y1']}; capex after grant EUR {k['capex_eur']}; payback {k['payback_yr']} yr; 25-yr NPV EUR {k['npv_eur']}")
    A(f"- Size logic: knee = last increment paying back within {p['target_payback_years']} yr; max-NPV size is {best['recommended_max_npv_kwp']} kWp\n")
    A("## Options compared\n\n| Faces | Battery kWh | Knee kWp | SC % | SS % | Payback yr | NPV EUR |\n|---|---|---|---|---|---|---|")
    for r in sz["scenarios"]:
        x = pick(r); A(f"| {r['scenario']['faces']} | {r['scenario']['battery_kwh']} | {x['kwp']} | {x['self_consumption_pct']} | {x['self_sufficiency_pct']} | {x['payback_yr']} | {x['npv_eur']} |")
    A("\n## Shading\n")
    if sh:
        for nme, d in sh.items(): A(f"- {nme}: loss {d['shading_loss_pct']}% ({d['shading_loss_no_optimisers_kwh']} kWh/yr); optimisers recommended: {d['recommended_optimisers']} (panels {d['recommended_panels']})")
        A(f"- Applied to sizing as extra yield loss (weighted by face share; per-face for single-face scenarios): {sz['shading_loss_pct_applied']}% for the full array")
    else: A("- No shading survey supplied: shading ignored. If chimney/trees/neighbours are near the array, survey and rerun.")
    if se:
        A("\n## Sensitivity (best scenario)\n\n| Case | Knee kWp | NPV EUR | Payback yr |\n|---|---|---|---|")
        for x in se: A(f"| {x['case']} | {x['knee_kwp']} | {x['npv_eur']} | {x['payback_yr']} |")
        ks = {x["knee_kwp"] for x in se}; A(f"\n_Size is {'robust' if len(ks) <= 2 else 'sensitive'} to these assumptions (knee {min(ks)}-{max(ks)} kWp)._")
    A("\n## Inputs and assumptions\n")
    A(f"- Site: {p['site'].get('county') or (p['site']['lat'], p['site']['lon'])}; load source: {p['load']['type']}; PVGIS 2015-2022 mean")
    A(f"- Faces: " + "; ".join(f"{f['name']} {f['tilt']} deg / az {f['azimuth']} (max {f.get('max_kwp')} kWp)" for f in p["roof"]["faces"]))
    A(f"- Tariff: day {p['tariff']['day_rate']}, night {p['tariff'].get('night_rate')}, export {p['tariff']['export_rate']} EUR/kWh; costs: {p['costs']}")
    A("\n## Data quality and warnings\n")
    for x in w: A(f"- {x}")
    for r in sz["scenarios"][:1]:
        for ln in r["_log"].splitlines(): A(f"- {ln.lstrip('# ')}")
    A("\n## Before ordering (checklist)\n\n- [ ] Replace placeholder tariffs/costs with bill and 2-3 installer quotes (re-run `project.py all`)\n- [ ] Confirm SEAI grant eligibility and current rates; use an SEAI-registered installer\n- [ ] Confirm export limit / MIC and register with ESB Networks before export\n- [ ] Survey shading on site; check roof structure and planning exemptions (protected structure / ACA)\n- [ ] Compare quotes' kWp and yield with this report; ask for their hourly assumptions\n- [ ] Re-run with a future-load scenario if adding a heat pump or EV")
    open(os.path.join(a.dir, "report.md"), "w").write("\n".join(L) + "\n"); print("wrote", os.path.join(a.dir, "report.md"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["init", "status", "shading", "sizing", "sensitivity", "report", "all"]); ap.add_argument("dir"); ap.add_argument("--county")
    a = ap.parse_args()
    if a.cmd == "init": return cmd_init(a)
    if a.cmd == "status": return cmd_status(a)
    if a.cmd in ("shading", "all"): cmd_shading(a)
    if a.cmd in ("sizing", "all"): cmd_sizing(a)
    if a.cmd in ("sensitivity", "all"): cmd_sensitivity(a)
    if a.cmd in ("report", "all"): cmd_report(a)


if __name__ == "__main__":
    main()
