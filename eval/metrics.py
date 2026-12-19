"""Accuracy and physical-consistency metrics, reported separately."""
from __future__ import annotations

import numpy as np
import torch

from train.losses import MINERAL_EQ, PORE_L, Phys


def evaluate(z_pred, data, runs, t0: int, phys: Phys | None = None) -> dict:
    """z_pred (R, H+1, S, D) against data.z for the same runs and weeks."""
    H = z_pred.shape[1] - 1
    runs = torch.as_tensor(runs)
    z_true = data.z[runs, t0:t0 + H + 1]
    err = (z_pred[:, 1:] - z_true[:, 1:]) ** 2              # (R, H, S, D)
    per_species = err.mean((0, 1, 3)).sqrt().numpy()
    per_week = err.mean((0, 2, 3)).sqrt().numpy()           # error vs horizon
    out = {
        "nrmse": float(per_species.mean()),
        "nrmse_per_species": dict(zip(data.species, per_species.round(4).tolist())),
        "nrmse_per_week": per_week.tolist(),
    }

    x_pred = data.norm.inv(z_pred.double()).float()
    x_true = data.norm.inv(z_true.double()).float()
    sh = data.shifts[runs, t0:t0 + H]
    phys = phys or Phys(data.species)
    i = phys.i

    # verification quantities
    def alk_export(x):  # eq/m2 over the horizon, bottom-cell estimate
        return (sh * PORE_L * x[:, :-1, i["Alk"], -1]).sum(1)

    def cdr(x):  # t CO2/ha from mineral dissolution over the horizon
        eq = sum((x[:, 0, i[m]] - x[:, -1, i[m]]).sum(-1) * e for m, e in MINERAL_EQ.items()) * PORE_L
        return eq * 0.044 * 10

    for name, f in (("alk_export", alk_export), ("cdr_t_ha", cdr)):
        p, t = f(x_pred).numpy(), f(x_true).numpy()
        out[f"{name}_mae"] = float(np.abs(p - t).mean())
        out[f"{name}_rel_err"] = float(np.abs(p - t).sum() / (np.abs(t).sum() + 1e-12))

    # physical consistency (model vs simulator floor)
    def resid(x):
        R, T1, S, D = x.shape
        cb = phys.charge_residual(x.reshape(-1, S, D)).abs().mean().item()
        x0, x1 = x[:, :-1].reshape(-1, S, D), x[:, 1:].reshape(-1, S, D)
        mb = phys.mass_residual(x0, x1, sh.reshape(-1)).abs().mean().item()
        return cb, mb

    out["charge_resid"], out["mass_resid"] = resid(x_pred)
    out["charge_resid_sim"], out["mass_resid_sim"] = resid(x_true)
    return out
