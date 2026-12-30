"""Simulate every farm twice, with and without rock, and keep only what the forecaster needs.

    python -m sim.pairs --n 5000 --out data/pairs --hours 11        # stops cleanly, resumable
    python -m sim.pairs --n 5000 --out data/pairs --part 0/3        # one of three parallel machines
    python -m forecast.data --pairs data/pairs                      # merge into data/forecast.npz

Natural alkalinity: some farms have carbonate below a hidden depth and some
were limed, so drainage carries alkalinity that has nothing to do with the rock.

Target: net CO2 removal = treated - untreated twin (same soil, same weather), with
    CO2 removed = alkalinity exported - calcite dissolved   (mol, 1 CO2 per eq)
since calcite brings its own carbon. Calcite that forms counts as storage.
"""
from __future__ import annotations

import argparse
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from scipy.stats import qmc

from .runner import SimulationError, run_column
from .sweep import RANGES, SOIL_RANGES, YEARS, monsoon_mask
from .templates import ColumnConfig

SHARD = 16          # farms per file
CHEM = ["Alk", "Ca", "Mg", "Na", "K", "Cl", "Si", "pH"]
T_CO2_PER_MOL = 0.44
# ASSUMPTIONS, to be varied in the sensitivity test
EXTRA = {
    "carb_depth": (0.2, 1.6, False),   # m; deeper than the 1 m column = no carbonate (~43 % of farms)
    "carb_pct": (0.5, 10.0, True),     # % CaCO3 by weight below that depth
    "lime": (-4.0, 4.0, False),        # t/ha CaCO3 at the start; below 0 = not limed
}


def make_params(n: int, seed: int = 20261227) -> pd.DataFrame:
    ranges = {**RANGES, "app_rate": (5.0, 100.0, False), **SOIL_RANGES, **EXTRA}
    u = qmc.LatinHypercube(d=len(ranges), seed=seed).random(n)
    df = pd.DataFrame({k: np.exp(np.log(lo) + u[:, j] * np.log(hi / lo)) if log else lo + u[:, j] * (hi - lo)
                       for j, (k, (lo, hi, log)) in enumerate(ranges.items())}).round(4)
    df.loc[df.carb_depth >= 1.0, ["carb_depth", "carb_pct"]] = [1.0, 0.0]
    df.loc[(df.lime < 0) | (df.soil_ph > 6.5), "lime"] = 0.0      # nobody limes a neutral soil
    rng = np.random.default_rng(seed + 1)
    df["seed"] = rng.integers(0, 2**31 - 1, n)
    r, mon = rng.random(n), monsoon_mask(df)
    df["split"] = np.select([mon, r < 0.1, r < 0.2], ["monsoon", "test", "val"], "train")
    df.index.name = "run"
    return df


def config(row) -> ColumnConfig:
    return ColumnConfig(integrator="-runge_kutta 3", carb_depth=float(row.carb_depth), carb_pct=float(row.carb_pct),
                        lime=float(row.lime), **{k: float(getattr(row, k)) for k in SOIL_RANGES})


def weekly_co2(ds, cfg) -> np.ndarray:
    """mol CO2/m2 removed per week."""
    calcite = ds["chemistry"].sel(species="Calcite").values.astype(np.float64).sum(1) * cfg.pore_L
    return ds["export"].sel(species_sol="Alk").values.astype(np.float64) + np.diff(calcite)


def run_pair(row) -> dict:
    t0, cfg, out = time.time(), config(row), {}
    q = lambda x: (x * T_CO2_PER_MOL).reshape(YEARS * 4, 13).sum(1).astype(np.float32)
    nan = dict(ok=False, runtime=0.0)
    for tag, rate in (("", row.app_rate), ("_ctrl", 0.0)):
        try:
            ds = run_column(row.rainfall, row.temp, row.soil_ph, rate, row.grain_size, years=YEARS,
                            seed=int(row.seed), config=cfg)
        except (SimulationError, RuntimeError) as e:
            return {**nan, "error": str(e)[:300]}
        c = ds["chemistry"]
        out["chem" + tag] = c.isel(depth=-1, week=slice(1, None)).sel(species=CHEM).values.astype(np.float32)
        out["co2" + tag] = q(weekly_co2(ds, cfg))
        out["alk" + tag] = q(ds["export"].sel(species_sol="Alk").values.astype(np.float64))
        if not tag:
            f = {k: ds[k].values.reshape(-1, 7) for k in ("rain", "temp", "drainage")}
            out.update(flow=ds["shifts"].values > 0, soil_ph0=np.float32(c.sel(species="pH").values[0, 0]),
                       weather=np.stack([f["rain"].sum(1), f["temp"].mean(1), f["drainage"].sum(1)], -1).astype(np.float32))
        out["seconds" + tag] = np.float32(time.time() - t0)
    return {**out, "ok": True}


def _shard(df, runs, path: Path):
    res = [run_pair(df.loc[r]) for r in runs]
    good = [i for i, r in enumerate(res) if r["ok"]]
    keys = [k for k in res[good[0]] if k != "ok"] if good else []
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, run=np.asarray(runs)[good], failed=np.asarray([r for i, r in enumerate(runs) if i not in good], int),
                        **{k: np.stack([res[i][k] for i in good]) for k in keys})
    os.replace(tmp, path)                                    # a half-written file never counts as done
    return path.name, len(good), [r["error"] for r in res if not r["ok"]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5000, help="farms in the full design; keep it fixed")
    ap.add_argument("--first", type=int, default=None, help="only the first FIRST farms")
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--part", default="0/1", help="i/k: this machine's share")
    ap.add_argument("--hours", type=float, default=None, help="start no new work after this long")
    ap.add_argument("--done", nargs="*", default=[], help="folders with shards from earlier sessions")
    ap.add_argument("--out", type=Path, default=Path("data/pairs"))
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    df = make_params(a.n)
    df.to_parquet(a.out / "params.parquet")
    have = {p.name for d in [a.out, *map(Path, a.done)] for p in Path(d).rglob("shard_*.npz") if ".tmp" not in p.name}
    i, k = map(int, a.part.split("/"))
    starts = list(range(0, a.first or a.n, SHARD))[i::k]
    todo = [(s, f"shard_{s:05d}.npz") for s in starts]
    todo = [(s, f) for s, f in todo if f not in have]
    print(f"part {a.part}: {len(todo)} of {len(starts)} shards to run, {a.jobs} jobs", flush=True)
    t0 = time.time()

    def work():
        for s, f in todo:                                    # evaluated lazily, one task ahead per worker
            if a.hours and time.time() - t0 > a.hours * 3600:
                return
            yield delayed(_shard)(df, range(s, min(s + SHARD, a.first or a.n)), a.out / f)

    n = 0
    for name, ok, errors in Parallel(a.jobs, return_as="generator_unordered", pre_dispatch="n_jobs", batch_size=1)(work()):
        n += 1
        el = (time.time() - t0) / 3600
        print(f"{name} ok={ok}  {n}/{len(todo)}  {el:.2f} h, about {el / n * (len(todo) - n):.1f} h left "
              + " | ".join(errors), flush=True)
    print("finished this part" if n == len(todo) else f"time is up: {len(todo) - n} shards remain", flush=True)


if __name__ == "__main__":
    main()
