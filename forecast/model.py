"""Encoder + generator for long-term carbon-export forecasts.

    monitoring tokens --Encoder--> memory --+
                                            v
    noise x0 (40 quarters) ---- FlowGenerator ----> one plausible 10-year path

Encoder        TransformerEncoder (default) or GRU over a set of tokens:
               1 farm token, up to 65 drainage samples, up to 20 weather quarters.
FlowGenerator  conditional flow matching (rectified-flow path):
               x_t = (1 - t) x0 + t x1,  target velocity v = x1 - x0.
GaussianHead   non-generative neural baseline with the same encoder: a
               low-rank multivariate normal over the 40 quarters.
"""
from __future__ import annotations

import math

import torch
import torch.nn as nn
import torch.nn.functional as F

N_Q = 40        # quarters in ten years
N_CHEM = 16     # 8 analytes from the treated plot + the same 8 from an untreated plot
N_WEATHER = 3   # rain, temperature, drainage per quarter
N_FARM = 6      # rock dose, grain size, mean rain, mean temperature, lime, soil pH


def sinusoid(x: torch.Tensor, dim: int, max_period: float = 1000.0) -> torch.Tensor:
    half = dim // 2
    w = torch.exp(-math.log(max_period) * torch.arange(half, device=x.device) / half)
    a = x[..., None] * w
    return torch.cat([a.sin(), a.cos()], -1)


class Tokens(nn.Module):
    """Embed farm facts, drainage samples and weather quarters into one set."""

    def __init__(self, d: int):
        super().__init__()
        self.d = d
        self.farm = nn.Linear(N_FARM, d)
        self.chem = nn.Linear(2 * N_CHEM, d)  # values (0 if missing) + present flags
        self.weather = nn.Linear(N_WEATHER, d)
        self.kind = nn.Parameter(torch.randn(3, d) * 0.02)
        self.time = nn.Linear(d, d)

    def forward(self, b):
        def at(t):  # t in weeks
            return self.time(sinusoid(t, self.d))
        farm = self.farm(b["farm"])[:, None] + self.kind[0]
        chem = self.chem(torch.cat([b["chem"], b["chem_mask"]], -1)) + self.kind[1] + at(b["chem_t"])
        wx = self.weather(b["weather"]) + self.kind[2] + at(b["weather_t"])
        x = torch.cat([farm, chem, wx], 1)
        t = torch.cat([torch.full_like(b["chem_t"][:, :1], -1.0), b["chem_t"], b["weather_t"]], 1)
        pad = torch.cat([torch.zeros_like(b["chem_pad"][:, :1]), b["chem_pad"], b["weather_pad"]], 1)
        return x, t, pad  # pad is True where there is no token


class TransformerEnc(nn.Module):
    def __init__(self, d, layers, heads, drop):
        super().__init__()
        self.tok = Tokens(d)
        layer = nn.TransformerEncoderLayer(d, heads, 4 * d, drop, "gelu", batch_first=True, norm_first=True)
        self.net = nn.TransformerEncoder(layer, layers, norm=nn.LayerNorm(d), enable_nested_tensor=False)

    def forward(self, b):
        x, _, pad = self.tok(b)
        return self.net(x, src_key_padding_mask=pad), pad


class GRUEnc(nn.Module):
    def __init__(self, d, layers, heads, drop):
        super().__init__()
        self.tok = Tokens(d)
        self.net = nn.GRU(d, d, layers, batch_first=True, dropout=drop)
        self.norm = nn.LayerNorm(d)

    def forward(self, b):
        x, t, pad = self.tok(b)
        order = t.masked_fill(pad, float("inf")).argsort(dim=1, stable=True)  # time order, padding last
        x = x.gather(1, order[..., None].expand_as(x))
        pad = pad.gather(1, order)
        return self.norm(self.net(x)[0]), pad


ENCODERS = {"transformer": TransformerEnc, "gru": GRUEnc}


class Block(nn.Module):
    """Self-attention over quarters, cross-attention to memory, MLP; AdaLN on flow time."""

    def __init__(self, d, heads, drop):
        super().__init__()
        self.n1, self.n2, self.n3 = (nn.LayerNorm(d, elementwise_affine=False) for _ in range(3))
        self.sa = nn.MultiheadAttention(d, heads, drop, batch_first=True)
        self.ca = nn.MultiheadAttention(d, heads, drop, batch_first=True)
        self.ff = nn.Sequential(nn.Linear(d, 4 * d), nn.GELU(), nn.Dropout(drop), nn.Linear(4 * d, d))
        self.ada = nn.Linear(d, 9 * d)
        nn.init.zeros_(self.ada.weight)
        nn.init.zeros_(self.ada.bias)

    def forward(self, x, c, mem, pad):
        s1, k1, g1, s2, k2, g2, s3, k3, g3 = self.ada(F.silu(c))[:, None].chunk(9, -1)
        h = self.n1(x) * (1 + k1) + s1
        x = x + (1 + g1) * self.sa(h, h, h, need_weights=False)[0]
        h = self.n2(x) * (1 + k2) + s2
        x = x + (1 + g2) * self.ca(h, mem, mem, key_padding_mask=pad, need_weights=False)[0]
        h = self.n3(x) * (1 + k3) + s3
        return x + (1 + g3) * self.ff(h)


class Decoder(nn.Module):
    """40 quarter tokens -> `out` numbers per quarter."""

    def __init__(self, d, layers, heads, drop, out):
        super().__init__()
        self.d = d
        self.inp = nn.Linear(1, d)
        self.pos = nn.Parameter(torch.randn(N_Q, d) * 0.02)
        self.temb = nn.Sequential(nn.Linear(d, d), nn.SiLU(), nn.Linear(d, d))
        self.blocks = nn.ModuleList(Block(d, heads, drop) for _ in range(layers))
        self.out = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, out))

    def forward(self, x, t, mem, pad):
        h = self.inp(x[..., None]) + self.pos
        c = self.temb(sinusoid(1000.0 * t, self.d, 10000.0))
        for blk in self.blocks:
            h = blk(h, c, mem, pad)
        return self.out(h)


class FlowForecaster(nn.Module):
    kind = "flow"

    def __init__(self, encoder="transformer", d=96, enc_layers=2, dec_layers=3, heads=4, drop=0.1):
        super().__init__()
        self.enc = ENCODERS[encoder](d, enc_layers, heads, drop)
        self.dec = Decoder(d, dec_layers, heads, drop, 1)

    def loss(self, b, y):
        mem, pad = self.enc(b)
        x0 = torch.randn_like(y)
        t = torch.rand(y.shape[0], device=y.device)
        xt = (1 - t[:, None]) * x0 + t[:, None] * y
        v = self.dec(xt, t, mem, pad)[..., 0]
        return F.mse_loss(v, y - x0)

    @torch.no_grad()
    def sample(self, b, n=100, steps=10, gen=None):
        """(batch, n, 40) plausible paths; Heun integration of the learned flow."""
        mem, pad = self.enc(b)
        B = mem.shape[0]
        mem, pad = mem.repeat_interleave(n, 0), pad.repeat_interleave(n, 0)
        x = torch.randn(B * n, N_Q, device=mem.device, generator=gen)

        def vel(x, t):
            return self.dec(x, torch.full((x.shape[0],), t, device=x.device), mem, pad)[..., 0]
        h = 1.0 / steps
        for i in range(steps):
            v1 = vel(x, i * h)
            x = x + 0.5 * h * (v1 + vel(x + h * v1, (i + 1) * h))
        return x.view(B, n, N_Q)


class GaussianForecaster(nn.Module):
    kind = "gaussian"
    RANK = 6

    def __init__(self, encoder="transformer", d=96, enc_layers=2, dec_layers=3, heads=4, drop=0.1):
        super().__init__()
        self.enc = ENCODERS[encoder](d, enc_layers, heads, drop)
        self.dec = Decoder(d, dec_layers, heads, drop, 2 + self.RANK)

    def dist(self, b):
        mem, pad = self.enc(b)
        z = torch.zeros(mem.shape[0], N_Q, device=mem.device)
        o = self.dec(z, z[:, 0], mem, pad)
        return torch.distributions.LowRankMultivariateNormal(
            o[..., 0], 0.3 * o[..., 2:], F.softplus(o[..., 1]) ** 2 + 1e-4)

    def loss(self, b, y, m=16):
        """Energy score, a proper score like the likelihood. Trained by likelihood instead, the
        near-zero farms (tiny variance, huge density) dominated and the other farms stayed poor."""
        s = self.dist(b).rsample((m,))                                  # (m, B, Q)
        near = (s - y).square().sum(-1).add(1e-8).sqrt().mean(0)
        apart = (s[: m // 2] - s[m // 2:]).square().sum(-1).add(1e-8).sqrt().mean(0)
        return (near - 0.5 * apart).mean() / N_Q ** 0.5

    @torch.no_grad()
    def sample(self, b, n=100, steps=None, gen=None):
        d = self.dist(b)
        B = d.loc.shape[0]
        e1 = torch.randn(B, n, self.RANK, device=d.loc.device, generator=gen)
        e2 = torch.randn(B, n, N_Q, device=d.loc.device, generator=gen)
        return d.loc[:, None] + torch.einsum("bqr,bnr->bnq", d.cov_factor, e1) + e2 * d.cov_diag.sqrt()[:, None]


MODELS = {"flow": FlowForecaster, "gaussian": GaussianForecaster}


def n_params(m: nn.Module) -> int:
    return sum(p.numel() for p in m.parameters())
