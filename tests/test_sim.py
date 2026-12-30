"""Phase 2 gate: the wrapper is deterministic, conserves mass, and is sensible."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sim import templates  # noqa: E402
from sim.runner import cdr_dissolution, mass_balance, run_column  # noqa: E402
from sim.sweep import SOIL_RANGES, make_params, soil_config  # noqa: E402
from sim.templates import ColumnConfig  # noqa: E402
from sim.weather import generate_forcing  # noqa: E402

ARGS = dict(rainfall=1000, temp=11, soil_ph=6.0, app_rate=50, grain_size=100, years=1, seed=3)


@pytest.fixture(scope="module")
def ds():
    return run_column(**ARGS)


def test_deterministic(ds):
    again = run_column(**ARGS)
    np.testing.assert_array_equal(ds.chemistry.values, again.chemistry.values)


def test_shapes(ds):
    assert ds.chemistry.shape == (53, 20, len(ds.species))
    assert ds.rain.shape == (364,)
    assert np.isfinite(ds.chemistry.values).all()


def test_mass_balance_closes(ds):
    mb = mass_balance(ds)
    # residual must be small vs. the fluxes (rain input ~1 % is not tracked)
    assert abs(mb["residual"][-1]) < 0.03 * mb["cum_export"][-1]


def test_basalt_dissolves_monotonically(ds):
    c = cdr_dissolution(ds)
    assert c[-1] > 0
    assert np.all(np.diff(c) >= -1e-9)


def test_control_has_no_minerals():
    c = run_column(**{**ARGS, "app_rate": 0})
    assert float(c.chemistry.sel(species="Labradorite").sum()) == 0.0


def test_water_balance():
    f = generate_forcing(1000, 11, 10, 0)
    rain, aet, drain = f["rain"].sum(), f["aet"].sum(), f["drainage"].sum()
    assert abs(rain - aet - drain) < 150  # bucket storage change only
    assert 0.1 < drain / rain < 0.6


def test_v1_params_unchanged():
    """The committed five-input table must stay reproducible, hashes included."""
    old = pd.read_parquet(Path(__file__).resolve().parents[1] / "data" / "params.parquet")
    new = make_params(len(old))
    pd.testing.assert_frame_equal(new, old[new.columns])


def test_soil_params_in_range_and_used():
    df = make_params(200, vary_soil=True)
    for k, (lo, hi, _) in SOIL_RANGES.items():
        assert df[k].between(lo - 1e-3, hi + 1e-3).all()
    assert df.hash.is_unique
    assert soil_config(df.iloc[0]).cec == df.cec.iloc[0]


@pytest.mark.parametrize("change", [dict(field_factor=1.0), dict(cec=0.03), dict(log_pco2=-1.4)])
def test_each_soil_property_changes_export(ds, change):
    other = run_column(**ARGS, config=ColumnConfig(**change))
    alk = [float(d.export.sel(species_sol="Alk").sum()) for d in (ds, other)]
    assert abs(alk[1] / alk[0] - 1) > 0.01
    assert other.attrs["param_hash"] != ds.attrs["param_hash"]


@pytest.mark.parametrize("cec,pco2", [(0.03, -1.4), (0.30, -1.4), (0.03, -2.4), (0.30, -2.4)])
def test_mass_balance_closes_at_soil_corners(cec, pco2, monkeypatch):
    """Exact closure needs the water mass: outputs are mol per kg water, and
    dissolution consumes ~0.05 % of the water, which matters at high CEC because
    the exchanger holds far more than is exported. Punch water in the Si slot
    (Si is not in the base-cation budget) and convert to moles."""
    monkeypatch.setattr(templates, "PUNCH", templates.PUNCH.replace('TOT("Si")', 'TOT("water")'))
    cfg = ColumnConfig(cec=cec, log_pco2=pco2, field_factor=16.0)
    d = run_column(**ARGS, config=cfg)
    chem = d.chemistry.astype(float)
    water = chem.sel(species="Si").values
    for s in ["Ca", "Mg", "Na", "K", "CaX2", "MgX2", "NaX", "KX"]:
        chem.loc[dict(species=s)] = chem.sel(species=s).values * water
    d["chemistry"] = chem
    mb = mass_balance(d)
    rain = 0.03e-3 * float(d.shifts.sum()) * cfg.pore_L  # Na + 2 Ca in rain, mol_c/L
    assert abs(mb["residual"][-1] - rain) < 1e-3 * mb["cum_export"][-1]


def test_lime_and_carbonate_feed_the_drainage_and_balance():
    """Natural carbonate raises alkalinity without rock; calcite lost = calcium and carbon gained."""
    kw = dict(rainfall=1500, temp=15, soil_ph=6.0, app_rate=0, grain_size=100, years=2, seed=3)
    base = ColumnConfig(integrator="-runge_kutta 3")
    carb = ColumnConfig(integrator="-runge_kutta 3", carb_depth=0.5, carb_pct=2.0, lime=2.0)
    a, b = run_column(config=base, **kw), run_column(config=carb, **kw)
    alk = [float(d["export"].sel(species_sol="Alk").sum()) for d in (a, b)]
    assert alk[1] > 3 * max(alk[0], 0.05)
    # lime: 2 t/ha CaCO3 = 2 mol/m2 in the plough layer
    top = sum(templates.initial_calcite(i, carb) for i in range(1, 5)) * carb.pore_L
    assert abs(top - 0.2 / 0.10009) < 1e-6
    r = mass_balance(b, carb)["residual"]
    assert np.abs(r).max() < 0.02 * 2 * templates.initial_calcite(20, carb) * carb.pore_L
