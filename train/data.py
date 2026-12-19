"""Load the zarr dataset, normalise, and serve one-step / rollout samples.

Tensor convention: chemistry (run, week, species, depth); model input
(batch, channels, depth). Week t -> t+1 is driven by days 7t..7t+6 and by
shifts[t] (number of pore-volume flushes, a deterministic function of the
drainage history, i.e. of forcing only).

Normalisation (fit on train runs only):
    pH:          z = (x - mu) / sd
    otherwise:   z = (asinh(x / s) - mu) / sd,  s = median |x| over x != 0
Targets are one-step increments in z, scaled by their own std (dsd).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import zarr

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "erw.zarr"
PARAMS = ROOT / "data" / "params.parquet"
MINERALS = ["Labradorite", "Diopside", "Forsterite"]
N_FORCING = 7 * 3 + 1  # 7 days x (rain, temp, drainage) + weekly shifts


@dataclass
class Normalizer:
    species: list
    scale: np.ndarray  # (S,)
    mu: np.ndarray
    sd: np.ndarray
    dsd: np.ndarray    # std of one-step increments of z
    grain_mu: float
    grain_sd: float

    @property
    def is_ph(self):
        return np.array([s == "pH" for s in self.species])

    # numpy or torch, species on axis -2, depth on axis -1
    def fwd(self, x):
        lib = torch if torch.is_tensor(x) else np
        sc, mu, sd, ph = (self._b(a, x) for a in (self.scale, self.mu, self.sd, self.is_ph))
        t = lib.where(ph, x, lib.arcsinh(x / sc))
        return (t - mu) / sd

    def inv(self, z):
        lib = torch if torch.is_tensor(z) else np
        sc, mu, sd, ph = (self._b(a, z) for a in (self.scale, self.mu, self.sd, self.is_ph))
        t = z * sd + mu
        return lib.where(ph, t, sc * lib.sinh(t))

    def _b(self, a, like):
        a = np.asarray(a)[:, None]
        if torch.is_tensor(like):
            return torch.as_tensor(a, dtype=like.dtype if a.dtype != bool else torch.bool, device=like.device)
        return a

    def save(self, path):
        d = {k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in self.__dict__.items()}
        Path(path).write_text(json.dumps(d))

    @classmethod
    def load(cls, path):
        d = json.loads(Path(path).read_text())
        return cls(**{k: (np.array(v) if isinstance(v, list) and k != "species" else v) for k, v in d.items()})


def splits(params: Path = PARAMS) -> dict:
    df = pd.read_parquet(params)
    df = df[df.status == "ok"]
    return {s: df.index[df.split == s].to_numpy() for s in df.split.unique()}, df


def _read(arr, idx):
    return arr.get_orthogonal_selection((np.asarray(idx),) + (slice(None),) * (arr.ndim - 1))


def load_raw(idx, path: Path = DATA):
    g = zarr.open_group(str(path), mode="r")
    idx = np.sort(np.asarray(idx))
    chem = _read(g["chemistry"], idx).transpose(0, 2, 3, 1)  # run, week, species, depth
    forc = _read(g["forcing"], idx)                           # run, day, var
    shifts = _read(g["shifts"], idx).astype(np.float32)       # run, week_step
    export = _read(g["export"], idx)
    species = [str(s) for s in g["species"][:]]
    return idx, chem, forc, shifts, export, species


def fit_normalizer(chem, species, grain) -> Normalizer:
    S = len(species)
    flat = chem.transpose(2, 0, 1, 3).reshape(S, -1).astype(np.float64)
    scale = np.ones(S)
    for k in range(S):
        nz = np.abs(flat[k][flat[k] != 0])
        scale[k] = np.median(nz) if nz.size else 1.0
    ph = np.array([s == "pH" for s in species])
    t = np.where(ph[:, None], flat, np.arcsinh(flat / scale[:, None]))
    mu, sd = t.mean(1), t.std(1) + 1e-8
    z = (np.where(ph[None, None, :, None], chem, np.arcsinh(chem / scale[None, None, :, None]))
         - mu[None, None, :, None]) / sd[None, None, :, None]
    dz = np.diff(z, axis=1).transpose(2, 0, 1, 3).reshape(S, -1)
    dsd = dz.std(1) + 1e-6
    lg = np.log(grain)
    return Normalizer(species, scale, mu, sd, dsd, float(lg.mean()), float(lg.std() + 1e-8))


def forcing_features(forc, shifts):
    """(run, week, 22) weekly forcing vector."""
    R, nd, _ = forc.shape
    rain = np.arcsinh(forc[..., 0] / 5.0)
    temp = (forc[..., 1] - 15.0) / 10.0
    drain = np.arcsinh(forc[..., 2] / 5.0)
    daily = np.stack([rain, temp, drain], -1).reshape(R, nd // 7, 7 * 3)
    return np.concatenate([daily, shifts[..., None] / 5.0], -1).astype(np.float32)


class ColumnData:
    """All tensors for a set of runs, already normalised, in memory."""

    def __init__(self, idx, norm: Normalizer | None = None, df=None, path: Path = DATA):
        idx, chem, forc, shifts, export, species = load_raw(idx, path)
        if df is None:
            _, df = splits()
        grain = df.loc[idx, "grain_size"].to_numpy()
        self.norm = norm or fit_normalizer(chem, species, grain)
        self.idx, self.species = idx, species
        self.raw_chem = chem  # physical units, kept for metrics
        self.export = export
        self.shifts = torch.from_numpy(shifts)
        self.z = torch.from_numpy(self.norm.fwd(chem.astype(np.float64)).astype(np.float32))
        self.f = torch.from_numpy(forcing_features(forc, shifts))
        g = (np.log(grain) - self.norm.grain_mu) / self.norm.grain_sd
        mi = [species.index(m) for m in MINERALS]
        m0 = self.z[:, 0, mi, :]                                   # (R, 3, D) initial inventory
        self.static = torch.cat([torch.from_numpy(g.astype(np.float32))[:, None, None].expand(-1, 1, m0.shape[-1]), m0], 1)
        self.params = df.loc[idx]

    @property
    def n_runs(self):
        return self.z.shape[0]

    @property
    def n_steps(self):
        return self.z.shape[1] - 1

    def inputs(self, z_t, r, t):
        """Model input (B, C, D) from current state z_t (B,S,D), run ids r, weeks t."""
        D = z_t.shape[-1]
        f = self.f[r, t][:, :, None].expand(-1, -1, D)
        return torch.cat([z_t, f, self.static[r]], 1)

    def sample(self, n, gen=None):
        r = torch.randint(0, self.n_runs, (n,), generator=gen)
        t = torch.randint(0, self.n_steps, (n,), generator=gen)
        z0, z1 = self.z[r, t], self.z[r, t + 1]
        return r, t, z0, z1


def n_in_channels(n_species: int) -> int:
    return n_species + N_FORCING + 1 + len(MINERALS)
