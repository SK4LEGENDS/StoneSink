"""Phase 2 gate: the wrapper is deterministic, conserves mass, and is sensible."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sim.runner import cdr_dissolution, mass_balance, run_column  # noqa: E402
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
