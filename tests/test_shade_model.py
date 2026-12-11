import json, sys
import numpy as np, pytest
import shade_model as sm


def test_mpp_bypass_logic():
    assert sm.mpp([1, 1, 1]) == 3
    assert sm.mpp([1, 1, 0.5]) == 2          # run at full current, bypass weak group... best of 2*1 vs 3*0.5
    assert sm.mpp([1, 1, 0]) == 2            # fully shaded group is bypassed
    assert sm.mpp([0, 0, 0]) == 0


def test_south_roof_noon_shadow_goes_up_slope():
    ah, uh, nrm = sm.roof_frame(22.5, 180)
    top = 4.8 * ah + 2.5 * uh + 1.5 * np.array([0, 0, 1.0])
    a, b = sm.project_to_roof(top, sm.sun_ray(35, 180), ah, uh, nrm)
    assert a == pytest.approx(4.8, abs=1e-6)            # same across-slope position at solar noon
    assert b > 2.5                                       # shadow falls toward the ridge (north)


def test_sun_in_east_shadow_falls_west():
    ah, uh, nrm = sm.roof_frame(22.5, 180)
    top = 4.8 * ah + 2.5 * uh + 1.5 * np.array([0, 0, 1.0])
    a, _ = sm.project_to_roof(top, sm.sun_ray(35, 90), ah, uh, nrm)
    assert a < 4.8                                        # west = lower `a` on a south roof (a increases east)


def test_rotated_roof_frame_is_orthonormal_and_faces_out():
    for az in (0, 90, 180, 270, 123):
        ah, uh, nrm = sm.roof_frame(30, az)
        assert np.allclose([ah @ ah, uh @ uh, nrm @ nrm], 1) and abs(ah @ uh) < 1e-9 and abs(ah @ nrm) < 1e-9 and abs(uh @ nrm) < 1e-9
        assert nrm[2] > 0
        h = np.array([np.sin(np.radians(az)), np.cos(np.radians(az))])    # roof faces compass az
        assert nrm[:2] @ h > 0


def test_sun_behind_roof_gives_no_projection():
    ah, uh, nrm = sm.roof_frame(30, 180)                  # north sun at low elevation hits a south roof from behind
    assert sm.project_to_roof(np.array([0, 0, 1.0]), sm.sun_ray(10, 0), ah, uh, nrm) is None


def _cfg(obstacles, tmp_path):
    cfg = {"site": {"lat": 51.9, "lon": -8.47, "alt": 50}, "roof": {"tilt": 35, "azimuth": 180},
           "module": {"w": 1.134, "h": 1.762, "wp": 440, "groups": 3},
           "blocks": [{"a0": 0.5, "b0": 0.4, "cols": 4, "rows": 2, "gap": 0.02, "string": 1}],
           "obstacles": obstacles, "optimiser": {"eff": 0.996, "cost_eur": 50}, "economics": {"price_eur_kwh": 0.25}}
    p = tmp_path / "c.json"; p.write_text(json.dumps(cfg)); return str(p)


def _run(cfg, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["shade_model", cfg, "--json"]); sm.main()
    return json.loads(capsys.readouterr().out)


def _chimney(h):
    return [{"name": "c", "base": [[3.0, 1.5], [3.8, 1.5], [3.8, 2.3], [3.0, 2.3]], "heights": [h] * 4}]


def test_no_obstacle_no_loss(offline, tmp_path, monkeypatch, capsys):
    o = _run(_cfg([], tmp_path), monkeypatch, capsys)
    assert o["shading_loss_no_optimisers_kwh"] == 0 and o["recommended_optimisers"] == 0


def test_taller_obstacle_loses_more_and_optimisers_recover(offline, tmp_path, monkeypatch, capsys):
    lo = _run(_cfg(_chimney(0.3), tmp_path), monkeypatch, capsys)
    hi = _run(_cfg(_chimney(2.5), tmp_path), monkeypatch, capsys)
    assert 0 < lo["shading_loss_no_optimisers_kwh"] < hi["shading_loss_no_optimisers_kwh"]
    assert hi["shading_loss_pct"] < 25                                   # sanity bound for a single stack
    assert hi["table"][1]["recovered_kwh"] > 0                           # worst panel optimised recovers energy
    assert hi["table"][1]["marginal_kwh"] >= hi["table"][-1]["marginal_kwh"]
    assert sorted(hi["ranking_most_shaded_first"]) == list(range(8))


def test_optimiser_count_never_beats_all_optimised_loss(offline, tmp_path, monkeypatch, capsys):
    o = _run(_cfg(_chimney(2.0), tmp_path), monkeypatch, capsys)
    assert o["shading_loss_all_optimised_kwh"] <= o["shading_loss_no_optimisers_kwh"]


def test_hourly_csv_sums_to_reported_loss(offline, tmp_path, monkeypatch, capsys):
    import pandas as pd
    out_csv = tmp_path / "h.csv"
    monkeypatch.setattr(sys, "argv", ["shade_model", _cfg(_chimney(1.5), tmp_path), "--json", "--hourly-csv", str(out_csv)])
    sm.main(); o = json.loads(capsys.readouterr().out)
    h = pd.read_csv(out_csv, index_col=0)
    assert h.shading_loss_kwh.sum() == pytest.approx(o["shading_loss_no_optimisers_kwh"], abs=1.0)
    assert (h.shading_loss_kwh >= 0).all() and (h.shading_loss_kwh <= h.array_kwh + 1e-9).all()
