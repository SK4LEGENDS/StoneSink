"""Baseline stepped Fourier neural operator over depth.

One call advances the column one week: input (B, C, D) -> normalised
increment (B, S, D). Autoregressive by construction (CLAUDE.md constraint);
there is no time axis inside the operator.

n_modes: 20 depth cells support at most 11 real-FFT modes, so the CLAUDE.md
example's 16 is capped at 10 here. Domain padding avoids imposing
periodicity between the soil surface and the column base.
"""
from __future__ import annotations

import torch
from neuralop.models import FNO
from torch import nn


class StepFNO(nn.Module):
    def __init__(self, in_channels: int, n_species: int, hidden: int = 64, n_modes: int = 10,
                 n_layers: int = 4, padding: float = 0.25):
        super().__init__()
        self.net = FNO(
            n_modes=(n_modes,),
            hidden_channels=hidden,
            in_channels=in_channels,
            out_channels=n_species,
            n_layers=n_layers,
            domain_padding=padding,
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)

    def state_dict(self, *args, **kwargs):
        # neuralop inserts a "_metadata" entry that its own load_state_dict rejects
        sd = super().state_dict(*args, **kwargs)
        for k in [k for k in sd if k.endswith("_metadata")]:
            sd.pop(k)
        return sd
