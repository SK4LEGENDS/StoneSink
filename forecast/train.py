"""Train one forecaster.

    python -m forecast.train --model flow --encoder transformer --epochs 200
    python -m forecast.train --model gaussian

Uses a GPU when there is one. Writes runs/<name>.pt (EMA weights that did best
on validation farms, the scaling, and the settings).
"""
from __future__ import annotations

import argparse
import copy
import math
import time

import numpy as np
import torch

from .data import MAX_YEARS, ROOT, Farms, Norm
from .model import MODELS, n_params

RUNS = ROOT / "runs"


def to(b, dev):
    return {k: v.to(dev) for k, v in b.items()}


@torch.no_grad()
def val_loss(model, farms, dev, repeats=None):
    """Fixed noise, so epochs are comparable; every monitoring length is used."""
    model.eval()
    repeats = repeats or max(1, 400 // len(farms))        # fewer farms need more draws
    rng, tot = np.random.default_rng(123), []
    with torch.random.fork_rng(devices=[dev] if dev.type == "cuda" else []):
        torch.manual_seed(123)
        for _ in range(repeats):
            for years in range(MAX_YEARS + 1):
                b, z = farms.batch(np.arange(len(farms)), years, rng, control=np.arange(len(farms)) % 2 == 0)
                tot.append(model.loss(to(b, dev), z.to(dev)).item())
    return float(np.mean(tot))


def train(model="flow", encoder="transformer", epochs=200, batch=128, lr=5e-4, wd=0.01, seed=0,
          patience=40, limit=None, name=None, table=None, quiet=False):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    kw = {} if table is None else {"table": table}
    tr = Farms("train", limit=limit, **kw)
    va = Farms("val", norm=tr.norm, **kw)
    net = MODELS[model](encoder).to(dev)
    ema = copy.deepcopy(net)
    opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=wd)
    per = max(1, len(tr) // batch)
    total, warm = epochs * per, min(200, epochs * per // 10 + 1)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / warm) * 0.5 * (
        1 + math.cos(math.pi * min(1, s / total))))
    name = name or f"{model}_{encoder}_s{seed}"
    RUNS.mkdir(exist_ok=True)
    best, best_ep, step, t0, hist = math.inf, 0, 0, time.time(), []
    print(f"{name}: {len(tr)} train, {len(va)} val farms, {n_params(net):,} parameters, {dev}", flush=True)
    ck, first = RUNS / f"{name}.resume.pt", 1               # save point, removed when training ends
    cfg = [model, encoder, epochs, batch, lr, wd, seed, len(tr)]
    if ck.exists():
        c = torch.load(ck, map_location=dev, weights_only=False)
        if c["cfg"] == cfg:
            for o, k in ((net, "net"), (ema, "ema"), (opt, "opt"), (sched, "sched")):
                o.load_state_dict(c[k])
            rng.bit_generator.state = c["rng"]
            torch.set_rng_state(c["torch_rng"].cpu())
            best, best_ep, step, hist, first = c["best"], c["best_ep"], c["step"], c["hist"], c["ep"] + 1
            print(f"resuming after epoch {c['ep']}", flush=True)
    for ep in range(first, epochs + 1):
        net.train()
        run = 0.0
        order = rng.permutation(len(tr))
        for i in range(per):
            idx = order[i * batch:(i + 1) * batch]
            b, z = tr.batch(idx, rng.integers(0, MAX_YEARS + 1, len(idx)), rng,
                            control=rng.random(len(idx)) < 0.5)      # half the farms have an untreated plot
            loss = net.loss(to(b, dev), z.to(dev))
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            step += 1
            d = min(0.999, (1 + step) / (10 + step))
            with torch.no_grad():
                for p, q in zip(ema.parameters(), net.parameters()):
                    p.lerp_(q, 1 - d)
            run += loss.item() / per
        v = val_loss(ema, va, dev)
        hist.append((ep, run, v))
        if v < best:
            best, best_ep = v, ep
            torch.save({"model": model, "encoder": encoder, "state": ema.state_dict(), "norm": tr.norm.state(),
                        "seed": seed, "epoch": ep, "val": v, "n_train": len(tr)}, RUNS / f"{name}.pt")
        if not quiet and (ep % 10 == 0 or ep == 1):
            print(f"epoch {ep:3d}  train {run:.4f}  val {v:.4f}  best {best:.4f} (epoch {best_ep})  "
                  f"{(time.time() - t0) / 60:.1f} min", flush=True)
        if ep - best_ep >= patience:
            break
        if ep % 5 == 0:
            tmp = ck.with_suffix(".tmp")
            torch.save(dict(cfg=cfg, net=net.state_dict(), ema=ema.state_dict(), opt=opt.state_dict(),
                            sched=sched.state_dict(), rng=rng.bit_generator.state, torch_rng=torch.get_rng_state(),
                            best=best, best_ep=best_ep, step=step, hist=hist, ep=ep), tmp)
            tmp.replace(ck)
    ck.unlink(missing_ok=True)
    print(f"{name}: best val {best:.4f} at epoch {best_ep}, {(time.time() - t0) / 60:.1f} min", flush=True)
    return hist


def load(name, dev="cpu"):
    c = torch.load(RUNS / f"{name}.pt", map_location=dev, weights_only=True)
    net = MODELS[c["model"]](c["encoder"]).to(dev)
    net.load_state_dict(c["state"])
    return net.eval(), Norm.from_state(c["norm"]), c


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=list(MODELS), default="flow")
    ap.add_argument("--encoder", choices=["transformer", "gru"], default="transformer")
    ap.add_argument("--epochs", type=int, default=200)
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--limit", type=int, default=None, help="use only the first N training farms")
    ap.add_argument("--name", default=None)
    ap.add_argument("--threads", type=int, default=None)
    ap.add_argument("--table", default=None, help="data table, default data/forecast.npz")
    a = ap.parse_args()
    if a.threads:
        torch.set_num_threads(a.threads)
    train(a.model, a.encoder, a.epochs, a.batch, seed=a.seed, limit=a.limit, name=a.name, table=a.table)
