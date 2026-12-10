import copy, json, os, sys
import pytest
import project as wf

BASE = json.load(open(os.path.join(os.path.dirname(wf.__file__), "..", "templates", "intake.json")))


def test_template_passes_gate_with_warnings():
    b, w = wf.issues(BASE)
    assert b == [] and any("placeholder" in x for x in w) and any("synthetic" in x for x in w)


def test_gate_blocks_missing_inputs(tmp_path):
    p = copy.deepcopy(BASE); p["site"] = {"county": None, "lat": None, "lon": None}
    p["load"] = {"type": "hdf", "path": str(tmp_path / "nope.csv")}
    p["roof"]["faces"][0]["tilt"] = None
    b, _ = wf.issues(p)
    assert len(b) >= 3


def test_existing_pv_with_import_only_data_warns(tmp_path):
    f = tmp_path / "h.csv"; f.write_text("x")
    p = copy.deepcopy(BASE); p["load"] = {"type": "hdf", "path": str(f)}; p["has_existing_pv"] = True
    assert any("under-stated" in x for x in wf.issues(p)[1])


def test_size_cmd_converts_compass_to_pvgis_and_splits_share():
    p = copy.deepcopy(BASE)
    p["roof"]["faces"] = [{"name": "e", "tilt": 30, "azimuth": 90, "share": 1, "max_kwp": 3},
                          {"name": "w", "tilt": 30, "azimuth": 270, "share": 1, "max_kwp": 3}]
    c = wf.size_cmd(p, 5, "all")
    o = c[c.index("--orient") + 1]
    assert o == "30:-90:0.5000,30:90:0.5000"                  # compass 90/270 -> PVGIS -90/+90
    assert c[c.index("--max-kwp") + 1] == "6" and c[c.index("--battery") + 1] == "5"
    one = wf.size_cmd(p, 0, "e")
    assert one[one.index("--orient") + 1] == "30:-90:1.0000" and "--battery" not in one


def test_scale_changes_prices():
    p = copy.deepcopy(BASE)
    c = wf.size_cmd(p, 0, "south", {"rate": 1.2, "cost": 0.8})
    assert float(c[c.index("--day-rate") + 1]) == pytest.approx(0.35 * 1.2)
    assert float(c[c.index("--cost-per-kwp") + 1]) == pytest.approx(900 * 0.8)


def test_init_and_report_from_canned_results(tmp_path, capsys):
    d = tmp_path / "proj"
    class A: pass
    a = A(); a.dir = str(d); a.county = "Galway"
    wf.cmd_init(a)
    assert json.load(open(d / "project.json"))["site"]["county"] == "Galway"
    (d / "results").mkdir()
    row = dict(kwp=4.0, pv_kwh=3800, self_consumed_kwh=2000, exported_kwh=1800, imported_kwh=2200, self_consumption_pct=52.6,
               self_sufficiency_pct=47.6, saving_eur_y1=900, capex_eur=4000, payback_yr=5, npv_eur=12000, marginal_eur_per_kwp_y1=200)
    sc = {"scenario": {"faces": "all", "battery_kwh": 0}, "recommended_knee_kwp": 4.0, "recommended_max_npv_kwp": 4.0, "sweep": [row], "_log": "# load data: x"}
    json.dump({"shading_loss_pct_applied": 0, "scenarios": [sc], "best": sc["scenario"]}, open(d / "results" / "sizing.json", "w"))
    a2 = A(); a2.dir = str(d); wf.cmd_report(a2)
    md = (d / "report.md").read_text()
    assert "4.0 kWp" in md and "9 x 440 W" in md and "Before ordering" in md and "No shading survey" in md
