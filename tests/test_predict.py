"""User data must reach the model exactly as training data did, and bad data must be explained."""
import sys
from pathlib import Path

import numpy as np
import pytest
import torch
import torch.nn as nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from forecast import predict  # noqa: E402
from forecast.data import CHEM, Farms, Monitoring  # noqa: E402
from forecast.model import FlowForecaster  # noqa: E402
from test_forecast import table  # noqa: E402, F401

META = {"farm": predict.farm_fields(6), "control": True, "target": "net"}
CLEAN = Monitoring(p_missed=0, p_analyte=0, noise=0, noise_ph=0, noise_soil_ph=0)


def user_data(f, i, t):
    """Farm i of a table, written the way a user would type it (mmol/L, weeks from 1)."""
    raw = f.d["farm"][i].astype(float)
    farm = dict(zip(META["farm"], raw)) | {"grain_size": np.exp(raw[1])}
    rows = []
    for w in t:
        r = {"week": int(w) + 1}
        for pre, key in (("", "chem"), ("ctrl_", "chem_ctrl")):
            r |= {pre + k: float(v) * (1 if k == "pH" else 1000) for k, v in zip(CHEM, f.d[key][i, w])}
        rows.append(r)
    q = f.d["weather"][i, :260].reshape(20, 13, 3).astype(float)
    wx = [{"quarter": j + 1, "rain_mm": x[:, 0].sum(), "temp_c": x[:, 1].mean(), "drainage_mm": x[:, 2].sum()}
          for j, x in enumerate(q)]
    return farm, rows, wx


@pytest.fixture()
def farms(table):  # noqa: F811
    f = Farms("train", table=table)
    f.d["farm"][:] = [50, np.log(100), 1000, 12, 1, 6]           # plausible facts, so none are refused
    f.norm.farm_mu, f.norm.farm_sd = np.array([40, 4, 900, 10, 1, 6.5]), np.array([20, 1, 300, 5, 1, 0.5])
    return f


@pytest.mark.parametrize("years", [0, 2, 5])
def test_same_inputs_as_training(farms, years):
    b, _ = farms.batch([3], years, np.random.default_rng(0), CLEAN, control=True)
    seen = ~b["chem_pad"][0].numpy()
    t = b["chem_t"][0].numpy().astype(int)[seen]
    x, _ = predict.encode(*user_data(farms, 3, t), [years], farms.norm, META)
    assert torch.allclose(x["farm"], b["farm"], atol=1e-5)
    assert torch.allclose(x["weather"], b["weather"], atol=1e-4)
    assert torch.equal(x["weather_pad"], b["weather_pad"]) and torch.equal(x["weather_t"], b["weather_t"])
    mine = ~x["chem_pad"][0].numpy()
    assert mine.sum() == seen.sum()
    for k in ("chem", "chem_mask", "chem_t"):
        assert torch.allclose(x[k][0][mine], b[k][0][seen], atol=1e-4), k


def test_shorter_monitoring_ignores_later_data(farms):
    farm, rows, wx = user_data(farms, 0, range(0, 260, 4))
    a, _ = predict.encode(farm, rows, wx, [0, 1, 2], farms.norm, META)
    for r in rows[26:]:
        r["Ca"] = 999
    for r in wx[8:]:
        r["rain_mm"] = 9999
    b, _ = predict.encode(farm, rows, wx, [0, 1, 2], farms.norm, META)
    for k in a:
        assert torch.equal(a[k], b[k]), k


def test_units_agree(farms):
    farm, rows, wx = user_data(farms, 0, [0, 8])
    per = {"Alk": 50.04, "Ca": 40.078, "Mg": 24.305, "Na": 22.990, "K": 39.098, "Cl": 35.453, "Si": 28.086}
    mg = [{k: v * per.get(k.removeprefix("ctrl_"), 1) for k, v in r.items()} for r in rows]
    a, _ = predict.encode(farm, rows, wx, [1], farms.norm, META)
    b, _ = predict.encode(farm, mg, wx, [1], farms.norm, META, "mg/L")
    assert torch.allclose(a["chem"], b["chem"], atol=1e-4)


@pytest.mark.parametrize("change, message", [
    (lambda f, s, w: f.update(temp=""), "Average temperature is missing"),
    (lambda f, s, w: f.update(soil_ph=70), "Soil pH is 70"),
    (lambda f, s, w: s[0].update(Ca="lots"), "not a number"),
    (lambda f, s, w: s[0].update(week=0), "week must be"),
    (lambda f, s, w: s[0].update(pH=15), "between 0 and 14"),
    (lambda f, s, w: w.pop(2), "Missing or incomplete: 3"),
    (lambda f, s, w: w.append(dict(w[0])), "appears twice"),
])
def test_bad_data_is_explained(farms, change, message):
    d = user_data(farms, 0, [0, 4])
    change(*d)
    with pytest.raises(predict.InputError, match=message):
        predict.encode(*d, [1], farms.norm, META)


def test_unusual_data_is_flagged(farms):
    farm, rows, wx = user_data(farms, 0, [0, 4])
    farm.update(temp=28, rainfall=3000)
    rows[0]["Ca"] = 1e9
    _, warn = predict.encode(farm, rows, wx, [1], farms.norm, META)
    text = " ".join(warn)
    assert "Yearly rain (3000)" in text and "new to the model" in text and "Some values of Ca" in text


@pytest.mark.parametrize("n_farm, n_chem, target", [(5, 8, "export"), (6, 16, "net")])
def test_old_and_new_checkpoints_load(farms, tmp_path, monkeypatch, n_farm, n_chem, target):
    net = FlowForecaster("gru")
    net.enc.tok.farm, net.enc.tok.chem = nn.Linear(n_farm, 96), nn.Linear(2 * n_chem, 96)
    n = farms.norm
    if n_farm == 5:
        n.farm_mu, n.farm_sd = np.delete(n.farm_mu, 4), np.delete(n.farm_sd, 4)
    torch.save({"model": "flow", "encoder": "gru", "state": net.state_dict(), "norm": n.state(), "seed": 0,
                "epoch": 1, "val": 1.0, "n_train": 8}, tmp_path / "m.pt")
    monkeypatch.setattr(predict, "RUNS", tmp_path)
    assert [m["target"] for m in predict.list_models()] == [target]
    r = predict.forecast("m", *user_data(farms, 0, range(0, 260, 4)), 2, n=20)
    assert [y["years"] for y in r["years"]] == [0, 1, 2]
    y = r["years"][2]
    assert np.shape(y["paths"]) == (20, 40) and np.shape(y["cumulative"]) == (5, 40)
    assert np.isclose(y["total"][2], np.median(np.sum(y["paths"], 1)), atol=0.01)


@pytest.mark.parametrize("ex", sorted((Path(__file__).resolve().parents[1] / "app" / "examples").glob("*.json")),
                         ids=lambda p: p.stem)
def test_examples_are_clean_and_wrong_units_are_noticed(farms, ex):
    import json
    e = json.loads(ex.read_text(encoding="utf-8"))
    meta = META | {"control": e["target"] == "net"}
    _, warn = predict.encode(e["farm"], e["samples"], e["weather"], [5], farms.norm, meta)
    assert not warn
    _, warn = predict.encode(e["farm"], e["samples"], e["weather"], [5], farms.norm, meta, "mg/L")
    assert any("Check that the unit" in w for w in warn)
    mg = [{k: v if k in ("week", "pH") else v * 40 for k, v in s.items()} for s in e["samples"]]
    _, warn = predict.encode(e["farm"], mg, e["weather"], [5], farms.norm, meta)
    assert any("Check that the unit" in w for w in warn)
