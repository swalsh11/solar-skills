import json, sys
import numpy as np, pandas as pd, pytest
import pv_size


def test_ie_grant_formula():
    assert pv_size.ie_grant(1) == 700
    assert pv_size.ie_grant(2) == 1400
    assert pv_size.ie_grant(3) == 1600
    assert pv_size.ie_grant(4) == 1800
    assert pv_size.ie_grant(10) == 1800          # capped


def test_county_table_inside_island_of_ireland():
    cs = json.load(open(pv_size.os.path.join(pv_size.HERE, "ie_counties.json")))
    assert len(cs) >= 32
    for name, (lat, lon) in cs.items():
        assert 51.3 < lat < 55.5 and -10.7 < lon < -5.3, name


def _flat_year():
    n = 8760
    y = np.zeros(n); load = np.full(n, 0.5)
    y[np.arange(n) % 24 == 12] = 1.0                # 1 kWh/kWp at noon only
    return load, y


@pytest.mark.parametrize("bat", [0, 5])
def test_energy_conservation(bat):
    load, y = _flat_year()
    pv, imp, exp = pv_size.simulate(load, y, 3, 1e9, 1e9, bat, 3, 0.9, 0.1)
    # PV + import = load + export + battery losses/stored energy  (never less than load + export)
    assert (pv.sum() + imp.sum() - load.sum() - exp.sum()) >= -1e-6
    assert (pv.sum() + imp.sum() - load.sum() - exp.sum()) <= bat + 1e-6 + 0.1 * pv.sum()   # slack = stored + losses
    assert (imp >= 0).all() and (exp >= 0).all()


def test_no_battery_hourly_balance():
    load, y = _flat_year()
    pv, imp, exp = pv_size.simulate(load, y, 2, 1e9, 1e9, 0, 3, 0.9, 0.1)
    np.testing.assert_allclose(load - imp, pv - exp, atol=1e-9)


def test_battery_raises_self_consumption_and_cuts_import():
    load, y = _flat_year()
    _, i0, e0 = pv_size.simulate(load, y, 4, 1e9, 1e9, 0, 3, 0.9, 0.1)
    _, i1, e1 = pv_size.simulate(load, y, 4, 1e9, 1e9, 5, 3, 0.9, 0.1)
    assert i1.sum() < i0.sum() and e1.sum() < e0.sum()


def test_export_and_inverter_limits():
    load, y = _flat_year()
    pv, imp, exp = pv_size.simulate(load, y, 10, 4.0, 2.0, 0, 3, 0.9, 0.1)
    assert pv.max() <= 4.0 + 1e-9 and exp.max() <= 2.0 + 1e-9


def test_hdf_loader_interval_end_and_units(tmp_path):
    f = tmp_path / "hdf.csv"
    f.write_text("MPRN,Meter Serial Number,Read Value,Read Type,Read Date and End Time\n"
                 "1,2,1.0,Active Import Interval (kW),01-06-2025 12:30\n"
                 "1,2,3.0,Active Import Interval (kW),01-06-2025 13:00\n"
                 "1,2,9.9,Active Export Interval (kW),01-06-2025 13:00\n")
    pv_size.TZ = "Europe/Dublin"
    s = pv_size.load_hdf(str(f))
    assert len(s) == 1
    assert s.iloc[0] == pytest.approx((1.0 + 3.0) * 0.5)          # kW x 0.5 h, export row ignored
    assert s.index[0] == pd.Timestamp("2025-06-01 11:00", tz="UTC")  # 12:00 Dublin (IST) = 11:00 UTC


def test_generic_loader_hourly(tmp_path):
    f = tmp_path / "l.csv"
    f.write_text("ts,kwh\n2025-01-01 00:00,0.4\n2025-01-01 01:00,0.6\n")
    s = pv_size.load_generic(str(f), "ts", "kwh", 60, "Europe/Dublin")
    assert list(s.round(3)) == [0.4, 0.6]


def test_synthetic_profile_sums_to_annual():
    s = pv_size.synthetic(4200)
    assert s.sum() == pytest.approx(4200) and len(s) == 8760


def test_end_to_end_offline(offline, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["pv_size", "--county", "Cork", "--tilt", "35", "--azimuth", "0", "--annual-kwh", "4200",
                                      "--year", "2020", "--max-kwp", "6", "--step", "1", "--json"])
    pv_size.main()
    out = json.loads(capsys.readouterr().out)
    assert 900 <= out["site"]["yield_kwh_per_kwp"] <= 1050          # Cork south 35 deg
    sw = out["sweep"]
    assert [r["kwp"] for r in sw] == [1, 2, 3, 4, 5, 6]
    assert all(a["self_consumption_pct"] >= b["self_consumption_pct"] - 1e-9 for a, b in zip(sw, sw[1:]))  # monotone down
    assert all(a["pv_kwh"] < b["pv_kwh"] for a, b in zip(sw, sw[1:]))
    assert out["assumptions"]["country"] == "ie"
    # grant applied: 3 kWp capex = 1500 + 900*3 - 1600
    assert next(r for r in sw if r["kwp"] == 3)["capex_eur"] == 1500 + 2700 - 1600


def test_unknown_county_exits(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["pv_size", "--county", "Atlantis", "--annual-kwh", "1000"])
    with pytest.raises(SystemExit):
        pv_size.main()


@pytest.mark.live
def test_yield_matches_pvgis_pvcalc_live():
    import subprocess, os
    r = subprocess.run([sys.executable, os.path.join(pv_size.HERE, "validate_pvgis.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
