"""Phase 4 gate: FNO beats XGBoost on one-year (52-week) autoregressive
prediction from the application date, on the test split.

Trains FNO, GRU and XGBoost (or loads checkpoints with --reuse), evaluates
52-week rollouts on test (gate) and monsoon (preview only, not a gate here),
and writes figures/phase4_results.json and figures/phase4_rollout.png.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402

from eval.metrics import evaluate  # noqa: E402
from models.baselines import XGBStep  # noqa: E402
from train.data import ColumnData, n_in_channels  # noqa: E402
from train.loop import CKPT, build, load_splits, train_torch, train_xgb  # noqa: E402
from train.rollout import rollout  # noqa: E402

H = 52


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--steps", type=int, default=500)
    ap.add_argument("--max-train", type=int, default=None)
    ap.add_argument("--reuse", action="store_true")
    ap.add_argument("--threads", type=int, default=None)
    args = ap.parse_args()
    if args.threads:
        torch.set_num_threads(args.threads)
    CKPT.mkdir(exist_ok=True)
    out = ROOT / "figures"
    out.mkdir(exist_ok=True)

    tr, va, sp, df = load_splits(args.max_train)
    tr.norm.save(CKPT / "norm.json")
    n_in, S = n_in_channels(len(tr.species)), len(tr.species)

    models, hists = {}, {}
    for name in ("fno", "gru"):
        p = CKPT / f"{name}_phase4.pt"
        m = build(name, n_in, S)
        if args.reuse and p.exists():
            ck = torch.load(p)
            m.load_state_dict(ck["state"])
            hists[name] = ck["hist"]
        else:
            print(f"== training {name}")
            m, hists[name] = train_torch(m, tr, va, args.epochs, args.steps, recurrent=name == "gru")
            torch.save({"state": m.state_dict(), "hist": hists[name], "n_in": n_in, "S": S}, p)
        models[name] = m.eval()
    p = CKPT / "xgb_phase4.json"
    if args.reuse and p.exists():
        x = XGBStep(S)
        x.model.load_model(str(p))
    else:
        print("== training xgb")
        x = train_xgb(tr, va)
        x.save(p)
    models["xgb"] = x
    del tr

    results, curves = {}, {}
    for split in ("test", "monsoon"):
        d = ColumnData(sp[split], norm=va.norm, df=df)
        runs = np.arange(d.n_runs)
        results[split] = {}
        for name, m in models.items():
            zp, ncl = rollout(m, d, runs, 0, H)
            r = evaluate(zp, d, runs, 0)
            r["clamped_values"] = ncl
            results[split][name] = r
            curves[(split, name)] = r["nrmse_per_week"]
            print(split, name, {k: round(v, 4) for k, v in r.items() if isinstance(v, float)})

    gate = results["test"]["fno"]["nrmse"] < results["test"]["xgb"]["nrmse"]
    summary = {
        "gate_fno_beats_xgb_on_test_52wk": bool(gate),
        "horizon_weeks": H,
        "n_test_runs": len(sp["test"]),
        "n_train_runs": len(sp["train"]) if args.max_train is None else args.max_train,
        "results": results,
        "train_history": hists,
    }
    (out / "phase4_results.json").write_text(json.dumps(summary, indent=2))

    fig, ax = plt.subplots(1, 2, figsize=(11, 4), constrained_layout=True, sharey=True)
    for a, split in zip(ax, ("test", "monsoon")):
        for name, col in (("fno", "C0"), ("gru", "C1"), ("xgb", "C2")):
            a.plot(np.arange(1, H + 1), curves[(split, name)], color=col, label=name.upper())
        a.set(xlabel="weeks since application", title=f"{split} split", yscale="log")
    ax[0].set_ylabel("nRMSE (normalised units)")
    ax[0].legend(frameon=False)
    fig.savefig(out / "phase4_rollout.png", dpi=140)
    print("GATE (FNO < XGB on test, 52 wk):", gate)


if __name__ == "__main__":
    main()
