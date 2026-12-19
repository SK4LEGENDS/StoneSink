import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from models.baselines import GRUStep, stencil_features  # noqa: E402
from models.fno import StepFNO  # noqa: E402
from sim.templates import SPECIES  # noqa: E402
from train.data import fit_normalizer, n_in_channels  # noqa: E402
from train.losses import Phys  # noqa: E402

S, D = len(SPECIES), 20


def fake_chem(R=4, W=10, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.lognormal(-7, 1.5, (R, W, S, D))
    x[:, :, SPECIES.index("pH")] = rng.uniform(4.5, 8.5, (R, W, D))
    x[:, :, SPECIES.index("Alk")] *= rng.choice([-1, 1], (R, W, D))
    return x


def test_normalizer_roundtrip_numpy_and_torch():
    x = fake_chem()
    n = fit_normalizer(x, SPECIES, np.array([10.0, 50, 100, 400]))
    z = n.fwd(x)
    assert np.allclose(n.inv(z), x, rtol=1e-6, atol=1e-12)
    zt = n.fwd(torch.from_numpy(x))
    assert np.allclose(zt.numpy(), z)


def test_charge_residual_zero_when_balanced():
    x = torch.rand(3, S, D) * 1e-3
    p = Phys(SPECIES)
    i = p.i
    x[:, i["Alk"]] = 2 * x[:, i["Ca"]] + 2 * x[:, i["Mg"]] + x[:, i["Na"]] + x[:, i["K"]] - x[:, i["Cl"]]
    assert p.charge_residual(x).abs().max() < 1e-5


def test_model_shapes():
    C = n_in_channels(S)
    x = torch.randn(5, C, D)
    assert StepFNO(C, S, hidden=16).forward(x).shape == (5, S, D)
    g = GRUStep(C, S, hidden=32)
    g.begin(5)
    assert g(x).shape == (5, S, D)
    assert stencil_features(x.numpy(), S).shape == (5 * D, C + 2 * S + 1)
