"""Simulations -> compact table -> realistic sparse, noisy monitoring data.

    python -m forecast.data          # data/erw_soil.zarr -> data/forecast.npz

The table keeps only what a field project could measure at the base of the
column, plus the target: carbon export per quarter (13 weeks), t CO2/ha.

What the model sees: farm facts, drainage samples and weather from the
monitored years. What it never sees: the three hidden soil properties, any
weather after monitoring stops, or the noise-free chemistry.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import zarr

ROOT = Path(__file__).resolve().parents[1]
ZARR = ROOT / "data" / "erw_soil.zarr"
PARAMS = ROOT / "data" / "erw_soil_params.parquet"
TABLE = ROOT / "data" / "forecast.npz"

CHEM = ["Alk", "Ca", "Mg", "Na", "K", "Cl", "Si", "pH"]
FARM = ["app_rate", "log_grain", "rainfall", "temp", "soil_ph"]
HIDDEN = ["field_factor", "cec", "log_pco2"]
WEEKS, Q_WEEKS, N_Q = 520, 13, 40
MAX_YEARS = 5
T_CO2_PER_MOL = 0.44  # mol/m2 alkalinity -> t CO2/ha (44 g/mol, 1 mol CO2 per eq)


def build(zpath: Path = ZARR, params: Path = PARAMS, out: Path = TABLE) -> int:
    g = zarr.open_group(str(zpath), mode="r")
    df = pd.read_parquet(params)
    species = [str(s) for s in g["species"][:]]
    sol = [str(s) for s in g["species_sol"][:]]
    ci = [species.index(s) for s in CHEM]
    good = g["done"][:] & g["ok"][:]
    step = int(g.attrs["batch"])
    cols = {k: [] for k in ("run", "chem", "flow", "weather", "y", "soil_ph0")}
    for b in range(0, len(good), step):
        idx = b + np.flatnonzero(good[b:b + step])
        if not len(idx):
            continue
        sl, keep = slice(b, min(b + step, len(good))), idx - b
        c = g["chemistry"][sl][keep]                       # run, depth, week, species
        f = g["forcing"][sl][keep].reshape(len(idx), WEEKS, 7, 3)
        e = g["export"][sl][keep][..., sol.index("Alk")].astype(np.float64)
        cols["run"].append(idx)
        cols["chem"].append(c[:, -1, 1:, :][..., ci])      # base of column, end of each week
        cols["soil_ph0"].append(c[:, 0, 0, species.index("pH")])
        cols["flow"].append(g["shifts"][sl][keep] > 0)     # a sample needs draining water
        cols["weather"].append(np.stack([f[..., 0].sum(2), f[..., 1].mean(2), f[..., 2].sum(2)], -1))
        cols["y"].append((e * T_CO2_PER_MOL).reshape(len(idx), N_Q, Q_WEEKS).sum(2))
    d = {k: np.concatenate(v) for k, v in cols.items()}
    p = df.loc[d["run"]]
    farm = np.stack([p.app_rate, np.log(p.grain_size), p.rainfall, p.temp, d.pop("soil_ph0")], -1)
    np.savez_compressed(out, farm=farm.astype(np.float32), hidden=p.reindex(columns=HIDDEN).to_numpy(np.float32),
                        split=p.split.to_numpy(str), **{k: v if v.dtype == bool or k == "run" else v.astype(np.float32)
                                                       for k, v in d.items()})
    return len(d["run"])


@dataclass
class Norm:
    """Scaling fitted on training farms only."""
    chem_s: np.ndarray
    chem_mu: np.ndarray
    chem_sd: np.ndarray
    farm_mu: np.ndarray
    farm_sd: np.ndarray
    wx_mu: np.ndarray
    wx_sd: np.ndarray
    y_s: float
    y_mu: float
    y_sd: float

    @classmethod
    def fit(cls, d):
        c = d["chem"][d["flow"]].astype(np.float64)
        s = np.median(np.abs(c), 0) + 1e-12
        s[-1] = 0.0  # pH is already a logarithm
        tc = cls._t(c, s)
        wx = quarter_weather(d["weather"]).reshape(-1, 3)
        y = d["y"].astype(np.float64)
        ys = float(np.median(np.abs(y[np.abs(y) > 1e-4]))) * 0.2
        ty = np.arcsinh(y / ys)
        return cls(s, tc.mean(0), tc.std(0) + 1e-6, d["farm"].mean(0), d["farm"].std(0) + 1e-6,
                   wx.mean(0), wx.std(0) + 1e-6, ys, float(ty.mean()), float(ty.std()))

    @staticmethod
    def _t(c, s):
        return np.where(s == 0, c, np.arcsinh(c / np.where(s == 0, 1, s)))

    def chem(self, c):
        return (self._t(c, self.chem_s) - self.chem_mu) / self.chem_sd

    def y(self, y):
        return (np.arcsinh(y / self.y_s) - self.y_mu) / self.y_sd

    def y_inv(self, z):
        lib = torch if torch.is_tensor(z) else np
        # clip far outside the training range so a stray sample cannot overflow sinh
        return self.y_s * lib.sinh(lib.clip(z * self.y_sd + self.y_mu, -12.0, 12.0))

    def state(self):
        return {k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in self.__dict__.items()}

    @classmethod
    def from_state(cls, s):
        return cls(**{k: np.array(v) if isinstance(v, list) else v for k, v in s.items()})


def quarter_weather(w):
    """(run, week, 3) -> (run, quarter, 3): rain sum, mean temperature, drainage sum; log-ish water."""
    q = w.reshape(w.shape[0], -1, Q_WEEKS, 3)
    return np.stack([np.arcsinh(q[..., 0].sum(2) / 50), q[..., 1].mean(2), np.arcsinh(q[..., 2].sum(2) / 50)], -1)


@dataclass
class Monitoring:
    """How a field project measures. Defaults are assumptions, varied in the sensitivity test."""
    every_weeks: int = 4      # a visit every four weeks
    p_missed: float = 0.20    # visits that fail
    p_analyte: float = 0.05   # single lab values that are lost
    noise: float = 0.10       # relative error of a concentration
    noise_ph: float = 0.10    # pH units
    noise_soil_ph: float = 0.20


class Farms:
    """Farms of one split. `batch` draws a fresh, noisy monitoring record each call."""

    def __init__(self, split, norm: Norm | None = None, table: Path = TABLE, limit: int | None = None):
        with np.load(table) as z:
            sel = np.flatnonzero(np.isin(z["split"], [split] if isinstance(split, str) else split))[:limit]
            self.d = {k: z[k][sel] for k in z.files}
        self.norm = norm or Norm.fit(self.d)
        self.wx = ((quarter_weather(self.d["weather"]) - self.norm.wx_mu) / self.norm.wx_sd).astype(np.float32)
        self.y = self.d["y"]
        self.z = self.norm.y(self.y).astype(np.float32)

    def __len__(self):
        return len(self.y)

    def batch(self, idx, years, rng, mon: Monitoring = Monitoring()):
        """years: monitored years per farm (0..5). Returns (inputs, normalised target)."""
        idx = np.asarray(idx)
        B, n_q = len(idx), MAX_YEARS * 4
        end = np.broadcast_to(np.asarray(years) * 52, (B,))
        n_ev = MAX_YEARS * 52 // mon.every_weeks
        t = rng.integers(0, mon.every_weeks, (B, 1)) + mon.every_weeks * np.arange(n_ev)[None]
        r = idx[:, None]
        seen = (t < end[:, None]) & self.d["flow"][r, t] & (rng.random((B, n_ev)) >= mon.p_missed)
        c = self.d["chem"][r, t].astype(np.float64)
        c[..., :-1] *= np.exp(mon.noise * rng.standard_normal(c[..., :-1].shape))
        c[..., -1] += mon.noise_ph * rng.standard_normal((B, n_ev))
        have = seen[..., None] & (rng.random(c.shape) >= mon.p_analyte)
        farm = self.d["farm"][idx].copy()
        farm[:, -1] += mon.noise_soil_ph * rng.standard_normal(B)
        wq = np.broadcast_to(np.arange(n_q), (B, n_q))
        inp = {
            "farm": (farm - self.norm.farm_mu) / self.norm.farm_sd,
            "chem": np.where(have, self.norm.chem(c), 0.0), "chem_mask": have,
            "chem_t": t, "weather": np.where((wq * 13 < end[:, None])[..., None], self.wx[idx, :n_q], 0.0),
            "weather_t": wq * 13.0 + 6,
        }
        out = {k: torch.from_numpy(np.asarray(v, np.float32)) for k, v in inp.items()}
        out["chem_pad"] = torch.from_numpy(~seen)
        out["weather_pad"] = torch.from_numpy(np.array(wq * 13 >= end[:, None]))
        return out, torch.from_numpy(self.z[idx])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--zarr", type=Path, default=ZARR)
    ap.add_argument("--params", type=Path, default=PARAMS)
    ap.add_argument("--out", type=Path, default=TABLE)
    a = ap.parse_args()
    n = build(a.zarr, a.params, a.out)
    print(f"{n} farms -> {a.out} ({a.out.stat().st_size / 1e6:.1f} MB)")
