#!/usr/bin/env python3
"""Roof shading + module-level optimiser (MLPE) value model.

Geometry (any roof azimuth) -> hourly shadow polygons from obstacles (chimney, dormer, gable, tree block)
-> per-bypass-group shading of each module -> string MPP with/without optimisers -> kWh/yr recovered
per optimiser fitted, using REAL hourly beam irradiance and 1-array yield from PVGIS (no beam-share guess).

  shade_model.py config.json [--json] [--target-payback 8]

Roof frame: a = across-slope (to the viewer's right looking at the roof from outside), b = up-slope from eave, metres.
Compass azimuth: 180 = south-facing roof. Needs: pvlib, shapely, numpy, pandas, requests (see SKILL.md venv).
"""
import argparse, hashlib, json, os, sys
import numpy as np, pandas as pd, pvlib, requests
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

CACHE = os.path.expanduser("~/.cache/pv-shading-optimiser")
PVGIS = "https://re.jrc.ec.europa.eu/api/v5_3/seriescalc"


def pvgis_hourly(lat, lon, kwp, tilt, compass_az, year, loss):
    os.makedirs(CACHE, exist_ok=True)
    k = hashlib.md5(f"{lat:.3f}{lon:.3f}{kwp:.3f}{tilt}{compass_az}{year}{loss}".encode()).hexdigest()
    fp = os.path.join(CACHE, k + ".json")
    if os.path.exists(fp):
        d = json.load(open(fp))
    else:
        r = requests.get(PVGIS, params=dict(lat=lat, lon=lon, peakpower=kwp, loss=loss, angle=tilt, aspect=compass_az - 180,
                         startyear=year, endyear=year, pvcalculation=1, components=1, outputformat="json"), timeout=90)
        r.raise_for_status(); d = r.json()["outputs"]["hourly"]; json.dump(d, open(fp, "w"))
    df = pd.DataFrame(d)
    df.index = pd.to_datetime(df["time"], format="%Y%m%d:%H%M", utc=True)
    gi = df["Gb(i)"] + df["Gd(i)"] + df.get("Gr(i)", 0)   # components=1 returns beam/diffuse/reflected, not G(i)
    return df["P"] / 1000.0, df["Gb(i)"], gi          # kW, W/m2, W/m2


def build_panels(cfg):
    m = cfg["module"]; W, H = m["w"], m["h"]; out = []
    for p in cfg.get("panels", []):
        out.append((p["a"], p["b"], p.get("string", 1)))
    for blk in cfg.get("blocks", []):                  # {a0,b0,cols,rows,gap,string}
        g = blk.get("gap", 0.02)
        for c in range(blk["cols"]):
            for r in range(blk["rows"]):
                out.append((blk["a0"] + c * (W + g), blk["b0"] + r * (H + g), blk.get("string", 1)))
    return out


def roof_frame(tilt_deg, azimuth_deg):
    """Unit vectors (E,N,Up): across-slope `ah`, up-slope `uh`, outward normal `nrm` for a roof facing compass `azimuth_deg`."""
    B, Az = np.radians(tilt_deg), np.radians(azimuth_deg)
    hd = np.array([np.sin(Az), np.cos(Az)])                       # horizontal down-slope (E,N)
    ah = np.array([-np.cos(Az), np.sin(Az), 0.0])
    uh = np.array([-hd[0] * np.cos(B), -hd[1] * np.cos(B), np.sin(B)])
    nrm = np.array([hd[0] * np.sin(B), hd[1] * np.sin(B), np.cos(B)])
    return ah, uh, nrm


def sun_ray(elevation_deg, azimuth_deg):
    """Direction light travels (E,N,Up) for a sun at compass azimuth / elevation."""
    e, A = np.radians(elevation_deg), np.radians(azimuth_deg)
    return np.array([-np.cos(e) * np.sin(A), -np.cos(e) * np.cos(A), -np.sin(e)])


def project_to_roof(point, ray, ah, uh, nrm):
    """Project a world point along the sun ray onto the roof plane -> (a, b) or None if behind/parallel."""
    nd = nrm.dot(ray)
    if nd >= -1e-6: return None
    t = -nrm.dot(point) / nd
    if t <= 0: return None
    S = point + t * ray
    return float(S.dot(ah)), float(S.dot(uh))


def mpp(groups):
    """Global MPP of series groups with ideal current 1: bypass diodes let strong groups run at the weak group's expense."""
    return max((I * sum(1 for c in groups if c >= I - 1e-9) for I in groups), default=0.0)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("config"); ap.add_argument("--json", action="store_true")
    ap.add_argument("--target-payback", type=float, default=8)
    ap.add_argument("--hourly-csv", help="write per-hour beam shading loss (no optimisers) for validation"); o = ap.parse_args()
    cfg = json.load(open(o.config)); S = cfg["site"]
    if "county" in S:                                   # Ireland: county -> approx lat/lon
        cs = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ie_counties.json")))
        S["lat"], S["lon"] = cs[S["county"].strip().lower()]
    R = cfg["roof"]; M = cfg["module"]
    opt = cfg.get("optimiser", {"eff": 0.996, "cost_eur": 50}); eco = cfg.get("economics", {"price_eur_kwh": 0.27, "life_years": 20})
    G = M.get("groups", 3); W, H = M["w"], M["h"]
    panels = build_panels(cfg); N = len(panels)
    kwp = N * M["wp"] / 1000
    # --- frames
    ah, uh, nrm = roof_frame(R["tilt"], R["azimuth"])
    surf = lambda a, b, h=0.0: a * ah + b * uh + h * np.array([0, 0, 1.0])
    to_ab = lambda P: (float(P.dot(ah)), float(P.dot(uh)))
    obstacles = []
    for ob in cfg.get("obstacles", []):
        base = [surf(a, b) for a, b in ob["base"]]
        tops = [surf(a, b, h) for (a, b), h in zip(ob["base"], ob["heights"])]
        obstacles.append((ob.get("name", "obstacle"), base, tops))
    # --- hourly yield + sun
    P, Gb, Gi = pvgis_hourly(S["lat"], S["lon"], kwp, R["tilt"], R["azimuth"], cfg.get("pvgis", {}).get("year", 2020),
                             cfg.get("pvgis", {}).get("loss", 14))
    sp = pvlib.solarposition.get_solarposition(P.index, S["lat"], S["lon"], S.get("alt", 0))
    el, az = sp["apparent_elevation"].values, sp["azimuth"].values
    pbeam = (P.values * np.where(Gi.values > 1, Gb.values / Gi.values.clip(min=1), 0)).clip(min=0)   # kWh beam-driven per hour
    steps = []; step_i = []                                        # (beam kWh, [N][G] group capacity) only for shaded hours
    pan_poly = [box(a, b, a + W, b + H) for a, b, _ in panels]
    for i in range(len(P)):
        if el[i] <= 1 or pbeam[i] <= 1e-6:
            continue
        d = sun_ray(el[i], az[i])
        if nrm.dot(d) >= -1e-6:                                    # sun behind the roof plane
            continue
        polys = []
        for _, base, tops in obstacles:
            pts = [to_ab(p) for p in base]
            for T in tops:
                q = project_to_roof(T, d, ah, uh, nrm)
                if q: pts.append(q)
            try:
                sh = Polygon(pts).convex_hull
                if sh.area > 1e-4: polys.append(sh)
            except Exception:
                pass
        if not polys: continue
        shadow = unary_union(polys); caps = []; any_sh = False
        for pl in pan_poly:
            x0, y0, x1, y1 = pl.bounds; cs = []
            for g in range(G):
                gb = box(x0, y0 + g * (y1 - y0) / G, x1, y0 + (g + 1) * (y1 - y0) / G) if M.get("group_split", "slope") == "slope" \
                    else box(x0 + g * (x1 - x0) / G, y0, x0 + (g + 1) * (x1 - x0) / G, y1)
                inter = gb.intersection(shadow); f = inter.area / gb.area if not inter.is_empty else 0.0
                cs.append(1 - f); any_sh |= f > 0
            caps.append(cs)
        if any_sh: steps.append((pbeam[i], caps)); step_i.append(i)
    strings = sorted({s for _, _, s in panels}); sidx = {s: [i for i, p in enumerate(panels) if p[2] == s] for s in strings}

    def power(caps, optset):                                       # in "ideal module" units; ideal = N
        tot = 0.0
        for s in strings:
            rest = []
            for i in sidx[s]:
                if i in optset: tot += mpp(caps[i]) / G * opt["eff"]
                else: rest += caps[i]
            tot += mpp(rest) / G
        return tot
    base_total = float(P.sum())
    if o.hourly_csv:
        hl = pd.Series(0.0, index=P.index, name="shading_loss_kwh"); hp = pd.Series(P.values, index=P.index, name="array_kwh")
        for (w, cm), i in zip(steps, step_i): hl.iloc[i] = w * (1 - power(cm, set()) / N)
        pd.concat([hp, hl], axis=1).to_csv(o.hourly_csv)
    score = np.zeros(N)
    for w, cm in steps:
        for i in range(N): score[i] += w * sum(1 - c for c in cm[i])
    rank = [int(i) for i in np.argsort(-score)]
    def loss(optset):                                              # kWh/yr lost to shading (beam only) incl. optimiser efficiency
        return sum(w * (1 - power(cm, optset) / N) for w, cm in steps)
    # optimiser efficiency also applies in unshaded hours: charge it explicitly
    unsh_beam_all = float(pbeam.sum())
    L = [loss(set(rank[:k])) for k in range(N + 1)]
    eff_pen = lambda k: (1 - opt["eff"]) * (k / N) * base_total    # fixed conversion loss of k optimisers over a year
    rows = []
    for k in range(N + 1):
        rec = L[0] - L[k] - eff_pen(k) if k else 0.0
        val = rec * eco["price_eur_kwh"]; cost = k * opt["cost_eur"]
        rows.append(dict(optimisers=k, recovered_kwh=round(rec), marginal_kwh=round((L[k - 1] - L[k]) - (eff_pen(k) - eff_pen(k - 1))) if k else 0,
                         value_eur_y=round(val), cost_eur=cost, payback_yr=round(cost / val, 1) if val > 0 else None,
                         panel_added=rank[k - 1] if k else None))
    # recommendation: add optimisers while the marginal one pays back within target
    rec_k = 0
    for r in rows[1:]:
        if r["marginal_kwh"] * eco["price_eur_kwh"] * o.target_payback >= opt["cost_eur"]: rec_k = r["optimisers"]
        else: break
    out = dict(panels=N, kwp=round(kwp, 3), array_yield_kwh=round(base_total), shaded_hours=len(steps),
               shading_loss_no_optimisers_kwh=round(L[0]), shading_loss_pct=round(100 * L[0] / base_total, 2),
               shading_loss_all_optimised_kwh=round(L[N] + eff_pen(N)), ranking_most_shaded_first=rank,
               recommended_optimisers=rec_k, recommended_panels=rank[:rec_k], table=rows,
               caveats=["beam shading only; diffuse treated as unshaded", "bypass groups modelled as ideal current-limited segments",
                        "no soiling/snow/tree growth", "hourly sun position; short shadows crossing within an hour are averaged"])
    if o.json: print(json.dumps(out, indent=1)); return
    print(f"{N} panels, {kwp:.2f} kWp, PVGIS yield {base_total:.0f} kWh/yr, shaded hours {len(steps)}")
    print(f"Shading loss with no optimisers: {L[0]:.0f} kWh/yr ({out['shading_loss_pct']}%)  | all optimised: {out['shading_loss_all_optimised_kwh']} kWh/yr")
    print("Most-shaded first (panel index):", rank)
    print(f"{'opt':>4} {'recov kWh':>9} {'marg kWh':>8} {'EUR/yr':>7} {'cost':>6} {'payback':>8}")
    for r in rows:
        if r["optimisers"] <= max(4, rec_k + 1) or r["optimisers"] == N:
            print(f"{r['optimisers']:4d} {r['recovered_kwh']:9d} {r['marginal_kwh']:8d} {r['value_eur_y']:7d} {r['cost_eur']:6d} "
                  f"{(str(r['payback_yr']) + ' yr') if r['payback_yr'] else '--':>8}" + ("  <- recommended" if r["optimisers"] == rec_k and rec_k else ""))
    print(f"Recommended: {rec_k} optimiser(s) on panels {rank[:rec_k]} (marginal payback <= {o.target_payback:g} yr)")


if __name__ == "__main__":
    main()
