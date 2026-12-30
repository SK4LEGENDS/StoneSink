"""Non-neural baselines for one fixed target: total export in years 6-10 (t CO2/ha).

current rate   the measured export rate simply continues
xgboost        quantile regression on hand-made features, with conformal widening
"""
from __future__ import annotations

import numpy as np

QUANTILES = np.linspace(0.05, 0.95, 19)


def features(b, years: int):
    """Flatten a monitoring batch (see Farms.batch) into yearly summaries."""
    g = {k: v.numpy() for k, v in b.items()}
    out = [g["farm"]]
    for y in range(years):
        w = ((g["chem_t"] >= 52 * y) & (g["chem_t"] < 52 * (y + 1)))[..., None] & (g["chem_mask"] > 0)
        n = w.sum(1)
        out.append(np.where(n > 0, (g["chem"] * w).sum(1) / np.maximum(n, 1), np.nan))
        out.append(n.max(1, keepdims=True))
        out.append(g["weather"][:, 4 * y:4 * y + 4].reshape(len(n), -1))
    return np.concatenate(out, 1)


def current_rate(farms, idx, years: int, rng, mon, control=False):
    """Alkalinity of the samples (minus the untreated plot, if sampled) x drainage, carried forward five years."""
    if years == 0:
        return None
    b, _ = farms.batch(idx, years, rng, mon, control)

    def mean_alk(j):                                                        # eq per litre
        alk = farms.norm.chem_s[0] * np.sinh(b["chem"][..., j].numpy() * farms.norm.chem_sd[0] + farms.norm.chem_mu[0])
        m = b["chem_mask"][..., j].numpy() > 0
        return (alk * m).sum(1) / np.maximum(m.sum(1), 1)

    conc = mean_alk(0) - (mean_alk(8) if control else 0.0)
    litres = farms.d["weather"][idx][:, :52 * years, 2].sum(1) / years      # mm = litres per m2 per year
    return conc * litres * 0.44 * 5


class XGBRange:
    """Quantiles of the (transformed) target; conformal shift fitted on held-back farms."""

    def __init__(self, seed=0, jobs=4):
        import xgboost as xgb
        self.m = xgb.XGBRegressor(objective="reg:quantileerror", quantile_alpha=QUANTILES, n_estimators=300,
                                  max_depth=4, learning_rate=0.05, subsample=0.8, colsample_bytree=0.6,
                                  min_child_weight=5, random_state=seed, n_jobs=jobs)

    def fit(self, x, y, x_cal, y_cal):
        self.scale = float(np.median(np.abs(y))) * 0.2 + 1e-6
        self.m.fit(x, np.arcsinh(y / self.scale))
        q, t = self._raw(x_cal), np.arcsinh(y_cal / self.scale)
        half = len(QUANTILES) // 2
        self.shift = np.zeros(len(QUANTILES))
        n = len(t)
        for i in range(half):  # widen each symmetric pair to its nominal coverage
            s = np.maximum(q[:, i] - t, t - q[:, -1 - i])
            lev = min(1.0, (1 - 2 * QUANTILES[i]) * (n + 1) / n)
            self.shift[i] = -np.quantile(s, lev)
            self.shift[-1 - i] = -self.shift[i]
        return self

    def _raw(self, x):
        return np.sort(self.m.predict(x), 1)

    def predict(self, x):
        """(farms, 19) quantiles in t CO2/ha."""
        return self.scale * np.sinh(np.sort(self._raw(x) + self.shift, 1))
