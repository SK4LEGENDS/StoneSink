"""Training for the stepped models.

    python -m train.loop --model fno --epochs 20
    python -m train.loop --model gru --epochs 20
    python -m train.loop --model xgb

Teacher-forced one-step training by default (`--unroll 1`). `--unroll k`
backpropagates through k autoregressive steps (pushforward-style), which is
a phase-5 knob; the phase-4 baseline uses 1.
"""
from __future__ import annotations

import argparse
import copy
import json
import time
from pathlib import Path

import numpy as np
import torch

from eval.metrics import evaluate
from models.baselines import GRUStep, XGBStep
from models.fno import StepFNO
from train.data import ColumnData, Normalizer, n_in_channels, splits
from train.losses import Phys, step_loss
from train.rollout import Z_CLAMP, rollout

ROOT = Path(__file__).resolve().parents[1]
CKPT = ROOT / "checkpoints"


def build(name, n_in, n_species, **kw):
    if name == "fno":
        return StepFNO(n_in, n_species, hidden=kw.get("hidden", 64), n_modes=kw.get("modes", 10))
    if name == "gru":
        return GRUStep(n_in, n_species, hidden=kw.get("hidden", 256))
    raise ValueError(name)


def train_torch(model, tr: ColumnData, va: ColumnData, epochs=20, steps=500, batch=512, lr=1e-3,
                unroll=1, w_charge=0.0, w_mass=0.0, seed=0, log=print, recurrent=False):
    gen = torch.Generator().manual_seed(seed)
    torch.manual_seed(seed)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-5)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=max(epochs * steps, 50), pct_start=0.1)
    dsd = torch.as_tensor(tr.norm.dsd, dtype=torch.float32)[None, :, None]
    phys = Phys(tr.species) if (w_charge or w_mass) else None
    L = max(unroll, 26 if recurrent else 1)
    best, best_state, hist = np.inf, None, []
    val_runs = np.arange(min(va.n_runs, 128))
    for ep in range(epochs):
        model.train()
        t0, run_loss = time.time(), 0.0
        for _ in range(steps):
            r = torch.randint(0, tr.n_runs, (batch,), generator=gen)
            t = torch.randint(0, tr.n_steps - L + 1, (batch,), generator=gen)
            if recurrent:
                model.begin(batch)
            z = tr.z[r, t]
            loss = 0.0
            for k in range(L):
                z_true_next = tr.z[r, t + k + 1]
                inc = model(tr.inputs(z, r, t + k))
                inc_true = (z_true_next - z) / dsd
                z_next = z + inc * dsd
                kw = {}
                if phys is not None:
                    x0 = tr.norm.inv(z.clamp(-Z_CLAMP, Z_CLAMP))
                    x1 = tr.norm.inv(z_next.clamp(-Z_CLAMP, Z_CLAMP))
                    kw = dict(x0=x0, x1_pred=x1, shifts=tr.shifts[r, t + k], phys=phys,
                              w_charge=w_charge, w_mass=w_mass)
                loss = loss + step_loss(inc, inc_true, **kw)["total"]
                # recurrent: teacher forcing on the state input; pushforward: feed prediction
                z = z_true_next if (recurrent or unroll == 1) else z_next
            loss = loss / L
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            run_loss += loss.item()
        model.eval()
        zp, nclamp = rollout(model, va, val_runs, 0, 52)
        m = evaluate(zp, va, val_runs, 0)
        rec = dict(epoch=ep + 1, train_loss=run_loss / steps, val_rollout52_nrmse=m["nrmse"],
                   val_clamped=nclamp, sec=round(time.time() - t0, 1))
        hist.append(rec)
        log(json.dumps(rec))
        if m["nrmse"] < best:
            best, best_state = m["nrmse"], copy.deepcopy(model.state_dict())
    model.load_state_dict(best_state)
    return model, hist


def xgb_arrays(d: ColumnData, n_pairs, seed):
    g = torch.Generator().manual_seed(seed)
    r, t, z0, z1 = d.sample(n_pairs, g)
    dsd = torch.as_tensor(d.norm.dsd, dtype=torch.float32)[None, :, None]
    return d.inputs(z0, r, t).numpy(), ((z1 - z0) / dsd).numpy()


def train_xgb(tr: ColumnData, va: ColumnData, n_pairs=40000, seed=0, **kw):
    m = XGBStep(len(tr.species), **kw)
    xi, dz = xgb_arrays(tr, n_pairs, seed)
    xv, dzv = xgb_arrays(va, n_pairs // 8, seed + 1)
    return m.fit(xi, dz, xv, dzv)


def load_splits(max_train=None, max_val=None):
    sp, df = splits()
    tr_idx = sp["train"] if max_train is None else sp["train"][:max_train]
    va_idx = sp["val"] if max_val is None else sp["val"][:max_val]
    tr = ColumnData(tr_idx, df=df)
    va = ColumnData(va_idx, norm=tr.norm, df=df)
    return tr, va, sp, df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=["fno", "gru", "xgb"])
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--steps", type=int, default=500)
    ap.add_argument("--batch", type=int, default=512)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--hidden", type=int, default=None)
    ap.add_argument("--unroll", type=int, default=1)
    ap.add_argument("--w-charge", type=float, default=0.0)
    ap.add_argument("--w-mass", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--max-train", type=int, default=None)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--threads", type=int, default=None)
    args = ap.parse_args()
    if args.threads:
        torch.set_num_threads(args.threads)

    CKPT.mkdir(exist_ok=True)
    tag = args.tag or f"{args.model}_s{args.seed}"
    tr, va, _, _ = load_splits(args.max_train)
    tr.norm.save(CKPT / "norm.json")
    n_in, S = n_in_channels(len(tr.species)), len(tr.species)
    if args.model == "xgb":
        m = train_xgb(tr, va, seed=args.seed)
        m.save(CKPT / f"{tag}.json")
        return
    kw = {"hidden": args.hidden} if args.hidden else {}
    model = build(args.model, n_in, S, **kw)
    model, hist = train_torch(model, tr, va, args.epochs, args.steps, args.batch, args.lr, args.unroll,
                              args.w_charge, args.w_mass, args.seed, recurrent=args.model == "gru")
    torch.save({"state": model.state_dict(), "args": vars(args), "n_in": n_in, "S": S,
                "hist": hist}, CKPT / f"{tag}.pt")


if __name__ == "__main__":
    main()
