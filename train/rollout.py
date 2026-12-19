"""Autoregressive multi-week rollout, shared by every stepper."""
from __future__ import annotations

import torch

Z_CLAMP = 12.0  # |z| beyond this is far outside the data; clamp and count it


@torch.no_grad()
def rollout(step, data, runs, t0: int, horizon: int, batch: int = 256):
    """Advance `horizon` weeks from the true state at week t0.

    step(x_in) -> normalised increment; z_{t+1} = z_t + inc * dsd.
    Returns predicted z (R, horizon+1, S, D) and the number of clamped values.
    """
    dsd = torch.as_tensor(data.norm.dsd, dtype=torch.float32)[None, :, None]
    runs = torch.as_tensor(runs)
    outs, n_clamped = [], 0
    for b in range(0, len(runs), batch):
        r = runs[b:b + batch]
        z = data.z[r, t0].clone()
        if hasattr(step, "begin"):
            step.begin(len(r))
        traj = [z]
        for k in range(horizon):
            t = torch.full((len(r),), t0 + k, dtype=torch.long)
            z = z + step(data.inputs(z, r, t)) * dsd
            n_clamped += int((z.abs() > Z_CLAMP).sum())
            z = z.clamp(-Z_CLAMP, Z_CLAMP)
            traj.append(z)
        outs.append(torch.stack(traj, 1))
    return torch.cat(outs), n_clamped
