"""Required baselines: XGBoost (local depth stencil) and a GRU stepper.

Both use the same one-step interface as the FNO, so rollout code is shared:
    step(x_in: (B, C, D)) -> normalised increment (B, S, D)
"""
from __future__ import annotations

import numpy as np
import torch
from torch import nn


def stencil_features(x_in: np.ndarray, n_species: int) -> np.ndarray:
    """(B, C, D) -> (B*D, F): own cell, cell above, cell below, depth index.

    Above the top cell we pad with zeros (rain enters there; the forcing
    channels already carry it). Below the base we repeat the bottom cell.
    """
    B, C, D = x_in.shape
    z = x_in[:, :n_species]
    up = np.concatenate([np.zeros_like(z[..., :1]), z[..., :-1]], -1)
    dn = np.concatenate([z[..., 1:], z[..., -1:]], -1)
    depth = np.broadcast_to(np.linspace(0, 1, D, dtype=x_in.dtype), (B, 1, D))
    feats = np.concatenate([x_in, up, dn, depth], 1)  # (B, F, D)
    return feats.transpose(0, 2, 1).reshape(B * D, -1)


class XGBStep:
    def __init__(self, n_species: int, **kw):
        import xgboost as xgb

        self.n_species = n_species
        params = dict(n_estimators=600, max_depth=8, learning_rate=0.08, subsample=0.8,
                      colsample_bytree=0.8, tree_method="hist", multi_strategy="multi_output_tree",
                      n_jobs=-1, early_stopping_rounds=30)
        params.update(kw)
        self.model = xgb.XGBRegressor(**params)

    def fit(self, x_in, dz, x_val, dz_val):
        X, Y = stencil_features(x_in, self.n_species), dz.transpose(0, 2, 1).reshape(-1, self.n_species)
        Xv, Yv = stencil_features(x_val, self.n_species), dz_val.transpose(0, 2, 1).reshape(-1, self.n_species)
        self.model.fit(X, Y, eval_set=[(Xv, Yv)], verbose=50)
        return self

    def __call__(self, x_in: torch.Tensor) -> torch.Tensor:
        B, _, D = x_in.shape
        X = stencil_features(x_in.detach().cpu().numpy(), self.n_species)
        y = self.model.predict(X).reshape(B, D, self.n_species).transpose(0, 2, 1)
        return torch.from_numpy(np.ascontiguousarray(y, dtype=np.float32))

    def save(self, path):
        self.model.save_model(str(path))


class GRUStep(nn.Module):
    """Recurrent stepper: flattened column state + forcing -> increment.

    Carries a hidden state across weeks, so it is called through
    `begin()` / `__call__` and the rollout resets it per trajectory.
    """

    def __init__(self, in_channels: int, n_species: int, depth: int = 20, hidden: int = 256):
        super().__init__()
        self.S, self.D = n_species, depth
        self.enc = nn.Sequential(nn.Linear(in_channels * depth, hidden), nn.GELU())
        self.cell = nn.GRUCell(hidden, hidden)
        self.dec = nn.Sequential(nn.Linear(hidden, hidden), nn.GELU(), nn.Linear(hidden, n_species * depth))
        self.h = None

    def begin(self, batch: int, device=None):
        self.h = torch.zeros(batch, self.cell.hidden_size, device=device)

    def forward(self, x_in: torch.Tensor) -> torch.Tensor:
        if self.h is None or self.h.shape[0] != x_in.shape[0]:
            self.begin(x_in.shape[0], x_in.device)
        self.h = self.cell(self.enc(x_in.flatten(1)), self.h)
        return self.dec(self.h).view(-1, self.S, self.D)
