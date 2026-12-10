import gzip, json, os, sys
import numpy as np, pandas as pd, pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for d in ("solar-array-sizing", "pv-shading-optimiser", "solar-design-workflow"):
    sys.path.insert(0, os.path.join(ROOT, d, "scripts"))
FIX = os.path.join(os.path.dirname(__file__), "fixtures", "pvgis_cork_35_south_2020.json.gz")


@pytest.fixture(scope="session")
def pvgis():
    d = json.load(gzip.open(FIX, "rt"))
    idx = pd.to_datetime(d["time"], format="%Y%m%d:%H%M", utc=True)
    return dict(idx=idx, P=np.array(d["P"]), Gb=np.array(d["Gb"]), Gd=np.array(d["Gd"]), Gr=np.array(d["Gr"]), meta=d["meta"])


@pytest.fixture
def offline(monkeypatch, pvgis):
    """Patch both PVGIS fetchers to return the recorded Cork 35-deg-south year (no network)."""
    import pv_size, shade_model
    idx = pvgis["idx"]
    monkeypatch.setattr(pv_size, "pvgis_1kwp",
                        lambda lat, lon, tilt, az, year, loss: pd.Series(pvgis["P"] / 1000, index=idx.floor("1h")))
    monkeypatch.setattr(shade_model, "pvgis_hourly",
                        lambda lat, lon, kwp, tilt, az, year, loss: (pd.Series(pvgis["P"] / 1000 * kwp, index=idx),
                                                                      pd.Series(pvgis["Gb"], index=idx),
                                                                      pd.Series(pvgis["Gb"] + pvgis["Gd"] + pvgis["Gr"], index=idx)))
    return pvgis
