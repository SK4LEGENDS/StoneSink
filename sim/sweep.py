"""Latin hypercube over the five inputs -> joblib -> zarr.

    python -m sim.sweep --n 5000 --jobs 22            # full dataset
    python -m sim.sweep --n 64 --out data/pilot.zarr  # pilot

Resumable: each 32-run batch is written as one chunk-aligned region and
flagged in `done`; rerunning skips finished batches.

Splits are assigned from the parameters BEFORE any simulation:
  monsoon  temp >= 22 C and rainfall >= 1400 mm  (held-out climate regime)
  test/val 10 % / 10 % of the remaining runs, at random
  train    the rest
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import pandas as pd
import zarr
from joblib import Parallel, delayed
from scipy.stats import qmc

from .parse import SOLUTES
from .runner import SIM_VERSION, SimulationError, param_hash, run_column
from .templates import SPECIES, ColumnConfig
from .weather import DAYS_PER_YEAR

ROOT = Path(__file__).resolve().parents[1]
BATCH = 32
YEARS = 10

# name: (low, high, log-scale)
RANGES = {
    "rainfall": (400.0, 2500.0, False),   # mm/yr
    "temp": (2.0, 30.0, False),           # C
    "soil_ph": (4.5, 7.5, False),
    "app_rate": (0.0, 100.0, False),      # t/ha
    "grain_size": (10.0, 500.0, True),    # um
}
FORCING = ["rain", "temp", "drainage"]


def monsoon_mask(df: pd.DataFrame) -> np.ndarray:
    return ((df.temp >= 22.0) & (df.rainfall >= 1400.0)).to_numpy()


def make_params(n: int, seed: int = 20261219) -> pd.DataFrame:
    u = qmc.LatinHypercube(d=len(RANGES), seed=seed).random(n)
    cols = {}
    for j, (k, (lo, hi, log)) in enumerate(RANGES.items()):
        cols[k] = np.exp(np.log(lo) + u[:, j] * (np.log(hi) - np.log(lo))) if log else lo + u[:, j] * (hi - lo)
    df = pd.DataFrame(cols).round(4)
    rng = np.random.default_rng(seed + 1)
    df["seed"] = rng.integers(0, 2**31 - 1, n)
    split = np.full(n, "train", dtype=object)
    mon = monsoon_mask(df)
    split[mon] = "monsoon"
    rest = np.flatnonzero(~mon)
    r = rng.random(len(rest))
    split[rest[r < 0.1]] = "test"
    split[rest[(r >= 0.1) & (r < 0.2)]] = "val"
    df["split"] = split
    df["years"] = YEARS
    df["sim_version"] = SIM_VERSION
    df["hash"] = [
        param_hash(dict(rainfall=a, temp=b, soil_ph=c, app_rate=d, grain_size=e, years=YEARS, seed=int(s), reapply=False))
        for a, b, c, d, e, s in df[["rainfall", "temp", "soil_ph", "app_rate", "grain_size", "seed"]].itertuples(index=False)
    ]
    df.index.name = "run"
    return df


def _one(row) -> tuple:
    t = time.time()
    try:
        ds = run_column(row.rainfall, row.temp, row.soil_ph, row.app_rate, row.grain_size,
                        years=YEARS, seed=int(row.seed))
        chem = ds["chemistry"].transpose("depth", "week", "species").values
        forc = np.stack([ds[k].values for k in FORCING], -1)
        return True, chem, forc, ds["export"].values, ds["shifts"].values, time.time() - t, ""
    except SimulationError as e:
        return False, None, None, None, None, time.time() - t, str(e)[:500]


def create_store(path: Path, n: int):
    cfg = ColumnConfig()
    nw = YEARS * DAYS_PER_YEAR // 7
    nd = YEARS * DAYS_PER_YEAR
    g = zarr.open_group(str(path), mode="a")
    spec = {
        "chemistry": ((n, cfg.n_cells, nw + 1, len(SPECIES)), (BATCH, cfg.n_cells, nw + 1, len(SPECIES)),
                      ["run", "depth", "week", "species"], "float32"),
        "forcing": ((n, nd, len(FORCING)), (BATCH, nd, len(FORCING)), ["run", "day", "forcing_var"], "float32"),
        "export": ((n, nw, len(SOLUTES)), (BATCH, nw, len(SOLUTES)), ["run", "week_step", "species_sol"], "float32"),
        "shifts": ((n, nw), (BATCH, nw), ["run", "week_step"], "int16"),
        "done": ((n,), (BATCH,), ["run"], "bool"),
        "ok": ((n,), (BATCH,), ["run"], "bool"),
        "runtime_s": ((n,), (BATCH,), ["run"], "float32"),
    }
    for name, (shape, chunks, dims, dt) in spec.items():
        if name not in g:
            fill = np.nan if dt == "float32" else 0
            g.create_array(name, shape=shape, chunks=chunks, dtype=dt, dimension_names=dims,
                           fill_value=fill, compressors=zarr.codecs.BloscCodec(cname="zstd", clevel=3))
    coords = {
        "run": np.arange(n), "depth": (np.arange(cfg.n_cells) + 0.5) * cfg.dz,
        "week": np.arange(nw + 1), "week_step": np.arange(1, nw + 1), "day": np.arange(nd),
        "species": np.array(SPECIES), "species_sol": np.array(SOLUTES), "forcing_var": np.array(FORCING),
    }
    for k, v in coords.items():
        if k not in g:
            a = g.create_array(k, shape=v.shape, dtype=v.dtype if v.dtype.kind != "U" else "<U16",
                               dimension_names=[k])
            a[:] = v
    g.attrs.update(sim_version=SIM_VERSION, years=YEARS, batch=BATCH,
                   note="chemistry week 0 = initial state; forcing daily (364-day years)")
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5000)
    ap.add_argument("--jobs", type=int, default=-2)
    ap.add_argument("--out", default=str(ROOT / "data" / "erw.zarr"))
    ap.add_argument("--params", default=None)
    args = ap.parse_args()

    out = Path(args.out)
    pq = Path(args.params) if args.params else out.with_name(
        "params.parquet" if out.name == "erw.zarr" else out.stem + "_params.parquet")
    if pq.exists():
        df = pd.read_parquet(pq)
        assert len(df) == args.n, f"{pq} has {len(df)} runs, asked for {args.n}"
    else:
        df = make_params(args.n)
        df["status"] = "pending"
        df["runtime_s"] = np.nan
        df.to_parquet(pq)
    print(df.split.value_counts().to_string())

    g = create_store(out, args.n)
    done = g["done"][:]
    batches = [b for b in range(0, args.n, BATCH) if not done[b:b + BATCH].all()]
    print(f"{len(batches)} batches to run")
    pool = Parallel(n_jobs=args.jobs, return_as="generator")
    t0 = time.time()
    all_rows = [r for b in batches for r in df.iloc[b:b + BATCH].itertuples()]
    stream = pool(delayed(_one)(r) for r in all_rows)  # ordered, keeps every worker busy
    for bi, b in enumerate(batches):
        rows = list(df.iloc[b:b + BATCH].itertuples())
        res = [next(stream) for _ in rows]
        sl = slice(b, b + len(rows))
        ok = np.array([r[0] for r in res])
        nan_c = np.full(g["chemistry"].shape[1:], np.nan, np.float32)
        g["chemistry"][sl] = np.stack([r[1] if r[0] else nan_c for r in res]).astype(np.float32)
        g["forcing"][sl] = np.stack([r[2] if r[0] else np.full(g["forcing"].shape[1:], np.nan) for r in res]).astype(np.float32)
        g["export"][sl] = np.stack([r[3] if r[0] else np.full(g["export"].shape[1:], np.nan) for r in res]).astype(np.float32)
        g["shifts"][sl] = np.stack([r[4] if r[0] else np.zeros(g["shifts"].shape[1:]) for r in res]).astype(np.int16)
        g["ok"][sl] = ok
        g["runtime_s"][sl] = np.array([r[5] for r in res], np.float32)
        g["done"][sl] = True
        df.loc[df.index[sl], "status"] = np.where(ok, "ok", [("failed: " + r[6]) for r in res])
        df.loc[df.index[sl], "runtime_s"] = [r[5] for r in res]
        df.to_parquet(pq)
        el = time.time() - t0
        print(f"batch {bi + 1}/{len(batches)} ok={ok.sum()}/{len(rows)} "
              f"elapsed {el / 60:.1f} min, eta {el / (bi + 1) * (len(batches) - bi - 1) / 60:.1f} min", flush=True)
    print("failed:", int((df.status != "ok").sum()))


if __name__ == "__main__":
    main()
