"""Simulations -> compact table -> realistic sparse, noisy monitoring data.

    python -m forecast.data --pairs data/pairs      # -> data/forecast.npz

The table keeps only what a field project could measure at the base of the
column, plus the target: NET CO2 removal per quarter (13 weeks), t CO2/ha,
treated farm minus its untreated twin (see sim/pairs.py).

What the model sees: farm facts, drainage samples and weather from the
monitored years. What it never sees: the hidden soil properties, any
weather after monitoring stops, or the noise-free chemistry.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import torch

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "data" / "forecast.npz"

CHEM = ["Alk", "Ca", "Mg", "Na", "K", "Cl", "Si", "pH"]
FARM = ["app_rate", "log_grain", "rainfall", "temp", "lime", "soil_ph"]
HIDDEN = ["field_factor", "cec", "log_pco2", "carb_depth", "carb_pct"]
WEEKS, Q_WEEKS, N_Q = 520, 13, 40
MAX_YEARS = 5


def build(folders, out: Path = TABLE) -> int:
    """Merge the shards of sim.pairs (from one or several folders) into one table."""
    files = {p.name: p for d in folders for p in sorted(Path(d).rglob("shard_*.npz")) if ".tmp" not in p.name}
    params = next(p for d in folders for p in sorted(Path(d).rglob("params.parquet")))
    parts = []
    for f in sorted(files):
        with np.load(files[f]) as z:
            if len(z["run"]):
                parts.append({k: z[k] for k in z.files if k != "failed"})
    d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    p = pd.read_parquet(params).loc[d["run"]]
    farm = np.stack([p.app_rate, np.log(p.grain_size), p.rainfall, p.temp, p.lime, d["soil_ph0"]], -1)
    keep = ("run", "chem", "chem_ctrl", "flow", "weather", "alk", "alk_ctrl")
    np.savez_compressed(out, y=d["co2"] - d["co2_ctrl"], farm=farm.astype(np.float32),
                        hidden=p[HIDDEN].to_numpy(np.float32), split=p.split.to_numpy(str), **{k: d[k] for k in keep})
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

    def batch(self, idx, years, rng, mon: Monitoring = Monitoring(), control=False):
        """years: monitored years per farm (0..5). control: is an untreated plot sampled too
        (one flag or one per farm)? Returns (inputs, normalised target)."""
        idx = np.asarray(idx)
        B, n_q = len(idx), MAX_YEARS * 4
        end = np.broadcast_to(np.asarray(years) * 52, (B,))
        n_ev = MAX_YEARS * 52 // mon.every_weeks
        t = rng.integers(0, mon.every_weeks, (B, 1)) + mon.every_weeks * np.arange(n_ev)[None]
        r = idx[:, None]
        seen = (t < end[:, None]) & self.d["flow"][r, t] & (rng.random((B, n_ev)) >= mon.p_missed)
        ctrl = np.broadcast_to(np.asarray(control, bool), (B,))[:, None, None]
        vals, masks = [], []
        for key, on in (("chem", True), ("chem_ctrl", ctrl)):
            c = self.d[key][r, t].astype(np.float64)
            c[..., :-1] *= np.exp(mon.noise * rng.standard_normal(c[..., :-1].shape))
            c[..., -1] += mon.noise_ph * rng.standard_normal((B, n_ev))
            m = seen[..., None] & on & (rng.random(c.shape) >= mon.p_analyte)
            vals.append(np.where(m, self.norm.chem(c), 0.0))
            masks.append(m)
        farm = self.d["farm"][idx].copy()
        farm[:, -1] += mon.noise_soil_ph * rng.standard_normal(B)
        wq = np.broadcast_to(np.arange(n_q), (B, n_q))
        inp = {
            "farm": (farm - self.norm.farm_mu) / self.norm.farm_sd,
            "chem": np.concatenate(vals, -1), "chem_mask": np.concatenate(masks, -1),
            "chem_t": t, "weather": np.where((wq * 13 < end[:, None])[..., None], self.wx[idx, :n_q], 0.0),
            "weather_t": wq * 13.0 + 6,
        }
        out = {k: torch.from_numpy(np.asarray(v, np.float32)) for k, v in inp.items()}
        out["chem_pad"] = torch.from_numpy(~seen)
        out["weather_pad"] = torch.from_numpy(np.array(wq * 13 >= end[:, None]))
        return out, torch.from_numpy(self.z[idx])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=Path, nargs="+", default=[ROOT / "data" / "pairs"])
    ap.add_argument("--out", type=Path, default=TABLE)
    a = ap.parse_args()
    n = build(a.pairs, a.out)
    print(f"{n} farms -> {a.out} ({a.out.stat().st_size / 1e6:.1f} MB)")
