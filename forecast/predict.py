"""Forecast one farm from its own measurements. Used by the web app (app/server.py) and from the shell:

    python -m forecast.predict --farm farm.json --samples samples.csv --weather weather.csv --out forecast.csv

farm      app_rate (t/ha), grain_size (um), rainfall (mm/yr), temp (C), soil_ph, optional lime (t/ha)
samples   one row per drainage sample: week (1 = first week), Alk, Ca, Mg, Na, K, Cl, Si, pH. Blank = not measured.
          Models trained with an untreated plot also read ctrl_Alk ... ctrl_pH.
weather   one row per quarter (13 weeks): quarter (1, 2, ...), rain_mm, temp_c, drainage_mm

The input layout is read from the checkpoint, so models trained before and after
lime and the untreated plot were added both work.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

from .data import CHEM, MAX_YEARS, Norm, quarter_weather
from .model import MODELS
from .train import RUNS

N_Q_IN = MAX_YEARS * 4
MAX_SAMPLES = MAX_YEARS * 52
TRAINED_SAMPLES = 65                 # the most samples a farm had in training
WEATHER = ["rain_mm", "temp_c", "drainage_mm"]
QUANTS = [0.05, 0.25, 0.5, 0.75, 0.95]
UNITS = {
    "mmol/L": {k: 1e-3 for k in CHEM[:-1]},            # alkalinity: meq/L
    # alkalinity as CaCO3 (50.04 mg per meq), silicon as Si
    "mg/L": {"Alk": 1 / 50040, "Ca": 1 / 40078, "Mg": 1 / 24305, "Na": 1 / 22990,
             "K": 1 / 39098, "Cl": 1 / 35453, "Si": 1 / 28086},
}
# About the 99.9th percentile of simulated drainage plus room for lab error (mol/L; pH as is). Chloride
# has a floor because rain always brings 0.03 mmol/L, which also exposes values given in the wrong unit.
CHEM_RANGE = {"Alk": (-1e-4, 16e-3), "Ca": (0, 5e-3), "Mg": (0, 6e-3), "Na": (0, 10e-3), "K": (0, 0.8e-3),
              "Cl": (0.02e-3, 5.5e-3), "Si": (0, 0.5e-3), "pH": (4.0, 8.3)}
# name: (lowest, highest in the training simulations, hard minimum, hard maximum)
FARM_RANGE = {
    "app_rate": (0, 100, 0, 1000), "grain_size": (10, 500, 0.1, 10000), "rainfall": (400, 2500, 0, 15000),
    "temp": (2, 30, -20, 50), "lime": (0, 4, 0, 100), "soil_ph": (4.5, 7.5, 2, 12),
}
LABEL = {"app_rate": "Rock dose", "grain_size": "Grain size", "rainfall": "Yearly rain",
         "temp": "Average temperature", "lime": "Lime", "soil_ph": "Soil pH"}


class InputError(ValueError):
    """The user's data cannot be used; the message says what to fix."""


def farm_fields(n: int) -> list[str]:
    fields = ["app_rate", "grain_size", "rainfall", "temp", "lime", "soil_ph"]
    if n == 5:
        fields.remove("lime")
    elif n != 6:
        raise ValueError(f"unknown farm layout with {n} facts")
    return fields


@lru_cache(maxsize=4)
def _load(path: str, mtime: float):
    c = torch.load(path, map_location="cpu", weights_only=True)
    w = c["state"]
    net = MODELS[c["model"]](c["encoder"])
    tok = net.enc.tok
    tok.farm = nn.Linear(w["enc.tok.farm.weight"].shape[1], tok.d)      # sizes of the checkpoint,
    tok.chem = nn.Linear(w["enc.tok.chem.weight"].shape[1], tok.d)      # not of today's model.py
    net.load_state_dict(w)
    return net.eval(), Norm.from_state(c["norm"]), info(c)


def info(c) -> dict:
    n_farm = c["state"]["enc.tok.farm.weight"].shape[1]
    control = c["state"]["enc.tok.chem.weight"].shape[1] == 4 * len(CHEM)
    return {"model": c["model"], "encoder": c["encoder"], "epoch": c["epoch"], "val": c["val"],
            "n_train": c["n_train"], "farm": farm_fields(n_farm), "control": control,
            # the change that added lime also changed what is predicted
            "target": "net" if n_farm == 6 else "export"}


def load(name: str):
    p = RUNS / f"{name}.pt"
    return _load(str(p), p.stat().st_mtime)


def list_models() -> list[dict]:
    """Usable checkpoints, best default first."""
    out = []
    for p in sorted(RUNS.rglob("*.pt")):
        if p.name.endswith(".resume.pt"):
            continue
        name = p.relative_to(RUNS).with_suffix("").as_posix()
        try:
            out.append({"name": name, **load(name)[2]})
        except Exception as e:                                          # e.g. still being written
            print(f"skipping {name}: {type(e).__name__}: {e}")
    # validation losses compare only within one kind of model and one target
    return sorted(out, key=lambda m: (m["target"] != "net", m["model"] != "flow", -m["n_train"], m["val"]))


def _num(v, what: str) -> float:
    """A number, or NaN when blank."""
    if v is None or (isinstance(v, str) and v.strip().lower() in ("", "na", "nan", "-")):
        return math.nan
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise InputError(f"{what}: “{v}” is not a number.") from None
    if not math.isfinite(x):
        raise InputError(f"{what}: “{v}” is not a usable number.")
    return x


def encode(farm: dict, samples: list[dict], weather: list[dict], years: list[int], norm: Norm, meta: dict,
           units: str = "mmol/L"):
    """User data -> (model inputs with one row per entry of `years`, warnings)."""
    warn = []
    if units not in UNITS:
        raise InputError(f"Unknown unit “{units}”. Use {' or '.join(UNITS)}.")
    x = {}
    for k in meta["farm"]:
        v = _num(farm.get(k), LABEL[k])
        if math.isnan(v):
            if k != "lime":
                raise InputError(f"{LABEL[k]} is missing.")
            v = 0.0
        lo, hi, a, b = FARM_RANGE[k]
        if k == "app_rate" and meta["target"] == "net":
            lo = 5                                                     # sim/pairs.py has no undosed farms
        if not a <= v <= b:
            raise InputError(f"{LABEL[k]} is {v:g}; it must be between {a:g} and {b:g}.")
        if not lo <= v <= hi:
            warn.append(f"{LABEL[k]} ({v:g}) is outside the range the model learned from ({lo:g} to {hi:g}).")
        x[k] = v
    if x["temp"] >= 22 and x["rainfall"] >= 1400:
        warn.append("Hot and very wet farms were kept out of training, so this climate is new to the model.")
    f = np.array([math.log(x[k]) if k == "grain_size" else x[k] for k in meta["farm"]])

    wx = np.full((N_Q_IN, 3), np.nan)
    for i, r in enumerate(weather, 1):
        q = _num(r.get("quarter"), f"Weather row {i}, quarter")
        if q != q or q != int(q) or not 1 <= q <= N_Q_IN:
            raise InputError(f"Weather row {i}: quarter must be a whole number from 1 to {N_Q_IN}.")
        if not np.isnan(wx[int(q) - 1]).all():
            raise InputError(f"Weather quarter {int(q)} appears twice.")
        wx[int(q) - 1] = [_num(r.get(k), f"Weather quarter {int(q)}, {k}") for k in WEATHER]
        if (wx[int(q) - 1, [0, 2]] < 0).any():
            raise InputError(f"Weather quarter {int(q)}: rain and drainage cannot be negative.")
    need = 4 * max(years)
    gaps = [str(q + 1) for q in range(need) if np.isnan(wx[q]).any()]
    if gaps:
        raise InputError(f"{max(years)} years of data need complete weather for quarters 1 to {need}. "
                         f"Missing or incomplete: {', '.join(gaps)}.")

    names = CHEM + ([f"ctrl_{k}" for k in CHEM] if meta["control"] else [])
    if len(samples) > MAX_SAMPLES:
        raise InputError(f"{len(samples)} samples is too many; the limit is {MAX_SAMPLES} (one a week for five years).")
    n = max(len(samples), 1)
    t, c = np.zeros(n), np.full((n, len(names)), np.nan)
    for i, r in enumerate(samples):
        w = _num(r.get("week"), f"Sample row {i + 1}, week")
        if w != w or w != int(w) or not 1 <= w <= MAX_SAMPLES:
            raise InputError(f"Sample row {i + 1}: week must be a whole number from 1 to {MAX_SAMPLES}.")
        t[i] = w - 1                                                   # the model counts weeks from 0
        for j, k in enumerate(names):
            base, shown = k.removeprefix("ctrl_"), k.replace("ctrl_", "untreated ")
            v = _num(r.get(k), f"Week {int(w)}, {shown}")
            if base == "pH":
                if v < 0 or v > 14:
                    raise InputError(f"Week {int(w)}: {shown} is {v:g}; it must be between 0 and 14.")
                c[i, j] = v
            else:
                if v < 0 and base != "Alk":                            # acid water has negative alkalinity
                    raise InputError(f"Week {int(w)}: {shown} cannot be negative.")
                c[i, j] = v * UNITS[units][base]
    have = ~np.isnan(c)
    z = np.concatenate([norm.chem(np.where(np.isnan(p), 0.0, p)) for p in np.split(c, len(names) // len(CHEM), 1)], 1)
    lo, hi = np.array([CHEM_RANGE[k.removeprefix("ctrl_")] for k in names]).T
    odd = [k.replace("ctrl_", "untreated ") for k, bad in zip(names, (have & ((c < lo) | (c > hi))).any(0)) if bad]
    if odd:
        warn.append(f"Some values of {', '.join(odd)} are outside the range the model learned from. "
                    f"Check that the unit is really {units}.")
    if len(samples) > TRAINED_SAMPLES:
        warn.append(f"Training farms had at most {TRAINED_SAMPLES} samples in five years; this one has {len(samples)}.")

    B, yrs = len(years), np.array(years)[:, None]
    seen = have.any(1)[None] & (t[None] < 52 * yrs)
    for y, s in zip(years, seen):
        if y and not s.any():
            warn.append(f"No water samples in the first {y} year{'s' if y > 1 else ''}: that forecast uses weather only.")
    m = have[None] & seen[..., None]
    weekly = np.repeat(np.nan_to_num(wx), 13, 0) / np.array([13.0, 1.0, 13.0])
    wz = (quarter_weather(weekly[None])[0] - norm.wx_mu) / norm.wx_sd
    q = np.arange(N_Q_IN)
    past = q[None] < 4 * yrs
    inp = {"farm": np.repeat(((f - norm.farm_mu) / norm.farm_sd)[None], B, 0),
           "chem": np.where(m, z[None], 0.0), "chem_mask": m, "chem_t": np.repeat(t[None], B, 0),
           "weather": np.where(past[..., None], wz[None], 0.0), "weather_t": np.repeat(q[None] * 13.0 + 6, B, 0)}
    out = {k: torch.from_numpy(np.asarray(v, np.float32)) for k, v in inp.items()}
    out["chem_pad"], out["weather_pad"] = torch.from_numpy(~seen), torch.from_numpy(~past)
    return out, warn


def summarise(p: np.ndarray) -> dict:
    """(futures, 40) t CO2/ha per quarter -> 5/25/50/75/95 % bands and totals."""
    def band(x):
        return np.quantile(x, QUANTS, axis=0).round(4).tolist()
    return {"quarter": band(p), "cumulative": band(p.cumsum(1)), "total": band(p.sum(1)), "late": band(p[:, 20:].sum(1))}


def forecast(name: str, farm: dict, samples: list[dict], weather: list[dict], years: int, units: str = "mmol/L",
             n: int = 200, seed: int = 0) -> dict:
    """One forecast for every monitoring length from 0 to `years`, so they can be compared."""
    if years not in range(MAX_YEARS + 1):
        raise InputError(f"Years of monitoring must be 0 to {MAX_YEARS}.")
    net, norm, meta = load(name)
    b, warn = encode(farm, samples, weather, list(range(years + 1)), norm, meta, units)
    z = net.sample(b, n, gen=torch.Generator().manual_seed(seed)).numpy().astype(np.float64)
    paths = norm.y_inv(z)
    return {"model": {"name": name, **meta}, "warnings": warn, "quantiles": QUANTS,
            "years": [{"years": y, **summarise(p), "paths": p.round(4).tolist()} for y, p in enumerate(paths)]}


def read_csv(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [{(k or "").strip(): v for k, v in r.items()} for r in csv.DictReader(f)
                if any((v or "").strip() for v in r.values() if isinstance(v, str))]


def main():
    ap = argparse.ArgumentParser(description="Forecast ten years of carbon removal for one farm")
    ap.add_argument("--farm", type=Path, required=True)
    ap.add_argument("--samples", type=Path, default=None)
    ap.add_argument("--weather", type=Path, default=None)
    ap.add_argument("--years", type=int, default=None, help="years monitored; default: full years in --weather")
    ap.add_argument("--units", choices=list(UNITS), default="mmol/L")
    ap.add_argument("--model", default=None, help="checkpoint in runs/ without .pt; default: the best one")
    ap.add_argument("--futures", type=int, default=200)
    ap.add_argument("--out", type=Path, default=Path("forecast.csv"))
    a = ap.parse_args()
    wx = read_csv(a.weather) if a.weather else []
    models = [a.model] if a.model else [m["name"] for m in list_models()]
    if not models:
        ap.error("no trained model in runs/")
    try:
        r = forecast(models[0], json.loads(a.farm.read_text(encoding="utf-8")), read_csv(a.samples) if a.samples else [],
                     wx, min(len(wx) // 4, MAX_YEARS) if a.years is None else a.years, a.units, a.futures)
    except InputError as e:
        ap.error(str(e))
    last = r["years"][-1]
    for w in r["warnings"]:
        print("note:", w)
    print(f"model {models[0]}, {last['years']} years of measurements, t CO2/ha")
    for k, label in (("total", "ten years"), ("late", "years 6-10")):
        q = last[k]
        print(f"  {label:10s}  middle {q[2]:.2f}   90% range {q[0]:.2f} to {q[4]:.2f}")
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["quarter"] + [f"cumulative_p{round(q * 100)}" for q in QUANTS])
        w.writerows([i + 1, *row] for i, row in enumerate(zip(*last["cumulative"])))
    print("saved", a.out)


if __name__ == "__main__":
    main()
