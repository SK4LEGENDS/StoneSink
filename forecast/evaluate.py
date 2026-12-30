"""Score every forecaster on net CO2 removal in years 6-10, which no monitoring has seen.

    python -m forecast.evaluate --runs flow_transformer_s0 gaussian_transformer_s0

Default split is `val`. `test` and `monsoon` need --final: look at them once,
after every choice is fixed.
"""
from __future__ import annotations

import argparse
import json

import numpy as np
import torch

from .baselines import QUANTILES, XGBRange, current_rate, features
from .data import TABLE, Farms, Monitoring
from .train import RUNS, load, to

YEARS = [0, 1, 2, 3, 5]
FUT = slice(20, 40)  # quarters of years 6-10


def crps_samples(s, y):
    """Fair CRPS from samples (farms, n)."""
    n = s.shape[1]
    srt = np.sort(s, 1)
    spread = (srt * (2 * np.arange(1, n + 1) - n - 1)).sum(1) / (n * (n - 1))
    return np.abs(s - y[:, None]).mean(1) - spread


def crps_quantiles(q, y):
    """Twice the mean pinball loss: the quantile approximation of CRPS."""
    e = y[:, None] - q
    return 2 * np.maximum(QUANTILES * e, (QUANTILES - 1) * e).mean(1)


def score(y, med, lo=None, hi=None, crps=None):
    d = {"error": float(np.abs(med - y).sum() / np.abs(y).sum())}
    if lo is not None:
        d.update(cover90=float(((y >= lo) & (y <= hi)).mean()), width90=float((hi - lo).mean()),
                 crps=float(crps.mean()))
    return d


def energy_score(p, y):
    """Whole-path score (farms, n, 40): lower is better, punishes wrong links between quarters."""
    a = np.linalg.norm(p - y[:, None], axis=-1).mean(1)
    k = p.shape[1] // 2
    return float((a - 0.5 * np.linalg.norm(p[:, :k] - p[:, k:2 * k], axis=-1).mean(1)).mean())


def sample_paths(net, norm, farms, years, dev, n=100, seed=0, mon=Monitoring(), control=False, chunk=32):
    rng = np.random.default_rng(1000 + years)          # the same monitoring data for every model
    b, _ = farms.batch(np.arange(len(farms)), years, rng, mon, control)
    gen = torch.Generator(dev).manual_seed(seed)
    out = []
    for i in range(0, len(farms), chunk):
        out.append(net.sample(to({k: v[i:i + chunk] for k, v in b.items()}, dev), n, gen=gen).cpu().numpy())
    return norm.y_inv(np.concatenate(out).astype(np.float64))


def settings():
    """(years, control plot sampled?, label). With no monitoring there is no control plot either."""
    return [(y, c, f"{y}{'+control' if c else ''}") for c in (False, True) for y in YEARS if y or not c]


def evaluate(runs, split="val", n=100, mon=Monitoring(), table=TABLE):
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    res = {}
    tr = Farms("train", table=table)
    ev = Farms(split, norm=tr.norm, table=table)
    y = ev.y[:, FUT].sum(1).astype(np.float64)
    ytr = tr.y[:, FUT].sum(1).astype(np.float64)
    cut, every = int(0.8 * len(tr)), np.arange(len(ev))  # last 20 % of training farms calibrate XGBoost
    for years, ctrl, lab in settings():
        r = current_rate(ev, every, years, np.random.default_rng(1000 + years), mon, ctrl)
        if r is not None:
            res[f"current rate|{lab}"] = score(y, r)
        rng = np.random.default_rng(years)
        xt = np.concatenate([features(tr.batch(np.arange(cut), years, rng, mon, ctrl)[0], years) for _ in range(4)])
        xc = features(tr.batch(np.arange(cut, len(tr)), years, rng, mon, ctrl)[0], years)
        m = XGBRange().fit(xt, np.tile(ytr[:cut], 4), xc, ytr[cut:])
        q = m.predict(features(ev.batch(every, years, np.random.default_rng(1000 + years), mon, ctrl)[0], years))
        res[f"xgboost|{lab}"] = score(y, q[:, 9], q[:, 0], q[:, -1], crps_quantiles(q, y))
    for name in runs:
        net, norm, _ = load(name, dev)
        e = Farms(split, norm=norm, table=table)
        for years, ctrl, lab in settings():
            p = sample_paths(net, norm, e, years, dev, n, mon=mon, control=ctrl)
            s = p[..., FUT].sum(-1)
            lo, med, hi = np.quantile(s, [0.05, 0.5, 0.95], axis=1)
            d = score(y, med, lo, hi, crps_samples(s, y))
            d["energy"] = energy_score(p[..., FUT], e.y[:, FUT])
            res[f"{name}|{lab}"] = d
    return res, len(tr), len(ev)


def show(res):
    print(f"{'model':28s} {'years':>9s}  error  cover90  width90   CRPS  energy")
    for k, d in res.items():
        m, yr = k.split("|")
        print(f"{m:28s} {yr:>9s} {d['error']:6.2f} " + (
            f"{d['cover90']:8.2f} {d['width90']:8.2f} {d['crps']:6.3f} " if "crps" in d else " " * 25) + (
            f"{d['energy']:7.3f}" if "energy" in d else ""))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="*", default=[])
    ap.add_argument("--split", choices=["val", "test", "monsoon"], default="val")
    ap.add_argument("--final", action="store_true", help="required for the test and monsoon farms")
    ap.add_argument("--samples", type=int, default=100)
    ap.add_argument("--table", default=TABLE)
    ap.add_argument("--out", default=None, help="name of the scores file in runs/")
    a = ap.parse_args()
    if a.split != "val" and not a.final:
        ap.error(f"{a.split} is held out: pass --final once every choice is fixed")
    res, ntr, nev = evaluate(a.runs, a.split, a.samples, table=a.table)
    print(f"{ntr} training farms, scored on {nev} {a.split} farms, target: net CO2 removal in years 6-10")
    show(res)
    RUNS.mkdir(exist_ok=True)
    (RUNS / f"{a.out or 'scores_' + a.split}.json").write_text(json.dumps(dict(n_train=ntr, n_eval=nev, scores=res), indent=1))
