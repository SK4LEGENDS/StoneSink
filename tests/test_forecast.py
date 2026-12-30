"""The forecaster must not peek, must mask gaps, and must learn a known distribution."""
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from forecast.data import Farms, Monitoring, Norm  # noqa: E402
from forecast.evaluate import crps_samples  # noqa: E402
from forecast.model import ENCODERS, MODELS  # noqa: E402

R = 12


@pytest.fixture()
def table(tmp_path):
    rng = np.random.default_rng(0)
    d = dict(run=np.arange(R), chem=rng.lognormal(-7, 1, (R, 520, 8)).astype("f4"),
             flow=rng.random((R, 520)) < 0.6, weather=rng.gamma(2, 10, (R, 520, 3)).astype("f4"),
             y=rng.gamma(1, 0.2, (R, 40)).astype("f4"), farm=rng.normal(size=(R, 6)).astype("f4"),
             hidden=rng.normal(size=(R, 5)).astype("f4"), split=np.array(["train"] * 8 + ["val"] * 4))
    d["chem"][..., -1] = rng.uniform(4.5, 8, (R, 520))
    d["chem_ctrl"] = d["chem"][::-1].copy()
    p = tmp_path / "t.npz"
    np.savez(p, **d)
    return p


def test_norm_roundtrip(table):
    f = Farms("train", table=table)
    assert np.allclose(f.norm.y_inv(f.norm.y(f.y)), f.y, atol=1e-5)
    n = Norm.from_state(f.norm.state())
    assert np.allclose(n.y(f.y), f.norm.y(f.y))


@pytest.mark.parametrize("years", [0, 1, 3, 5])
def test_no_information_after_monitoring_stops(table, years):
    """Scramble everything after the last monitored week: the inputs must not move."""
    f = Farms("train", table=table)
    a, _ = f.batch(np.arange(8), years, np.random.default_rng(1), control=True)
    f.d["chem"][:, 52 * years:] = 9.9
    f.d["chem_ctrl"][:, 52 * years:] = 9.9
    f.d["weather"][:, 52 * years:] = 1e4
    f.wx[:, 4 * years:] = 55.0
    f.y[:], f.d["hidden"][:] = -1, 77.0
    b, _ = f.batch(np.arange(8), years, np.random.default_rng(1), control=True)
    for k in a:
        assert torch.equal(a[k], b[k]), k


def test_samples_only_when_water_drains(table):
    f = Farms("train", table=table)
    b, _ = f.batch(np.arange(8), 5, np.random.default_rng(2), Monitoring(p_missed=0.0))
    t = b["chem_t"].long().numpy()
    seen = ~b["chem_pad"].numpy()
    assert seen.any() and f.d["flow"][np.arange(8)[:, None], t][seen].all()


@pytest.mark.parametrize("enc", list(ENCODERS))
@pytest.mark.parametrize("kind", list(MODELS))
def test_masked_tokens_have_no_effect(table, kind, enc):
    f = Farms("train", table=table)
    b, z = f.batch(np.arange(4), 2, np.random.default_rng(3))
    net = MODELS[kind](enc).eval()

    def out(x):
        s = net.sample(x, 3, steps=2, gen=torch.Generator().manual_seed(0))
        assert s.shape == (4, 3, 40)
        return s
    first = out(b)
    b = {k: v.clone() for k, v in b.items()}
    b["chem"][b["chem_pad"]] = 50.0
    b["weather"][b["weather_pad"]] = -50.0
    assert torch.allclose(first, out(b), atol=1e-4)
    net.train().loss(b, z).backward()
    assert all(torch.isfinite(p.grad).all() for p in net.parameters() if p.grad is not None)


def test_crps_matches_gaussian_formula():
    s = np.random.default_rng(0).normal(size=(1, 200_000))
    assert abs(crps_samples(s, np.array([0.0]))[0] - (np.sqrt(2) - 1) / np.sqrt(np.pi)) < 5e-3


def test_flow_learns_a_two_humped_distribution(table):
    """A bell curve cannot do this: futures are all -1 or all +1, with nothing between."""
    torch.manual_seed(0)
    f = Farms("train", table=table)
    b, _ = f.batch(np.zeros(64, int), 0, np.random.default_rng(0))
    net = MODELS["flow"](d=32, enc_layers=1, dec_layers=1, drop=0.0)
    opt = torch.optim.Adam(net.parameters(), 3e-3)
    for _ in range(400):
        y = (torch.randint(0, 2, (64, 1)) * 2.0 - 1).expand(64, 40) + 0.05 * torch.randn(64, 40)
        opt.zero_grad()
        net.loss(b, y).backward()
        opt.step()
    m = net.eval().sample({k: v[:1] for k, v in b.items()}, 300, steps=20)[0].mean(1)
    assert 0.3 < (m > 0).float().mean() < 0.7
    assert (m.abs() > 0.6).float().mean() > 0.8


def test_untreated_plot_is_hidden_unless_sampled(table):
    f = Farms("train", table=table)
    b, _ = f.batch(np.arange(8), 5, np.random.default_rng(4), control=np.arange(8) < 4)
    assert b["chem_mask"][:4, :, 8:].any() and not b["chem_mask"][4:, :, 8:].any()
    assert not b["chem"][4:, :, 8:].any()
