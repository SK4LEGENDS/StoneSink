"""Stochastic daily forcing from scalar climate parameters.

The simulator is driven by five scalars (rainfall, temp, soil_ph, app_rate,
grain_size). Rainfall and temperature are expanded here into daily series with
a seeded weather generator, then a single-bucket water balance turns them into
daily drainage, which is what moves water through the column.

Calendar: 364-day years (52 weeks exactly) so daily and weekly axes align.
"""
from __future__ import annotations

import numpy as np

DAYS_PER_YEAR = 364
DAYS_PER_WEEK = 7

# Bucket model constants
S_MAX_MM = 120.0  # plant-available storage of the root zone
MEAN_WET_DAY_MM = 8.0  # mean rain depth on a wet day
GAMMA_SHAPE = 0.75


def seasonality(temp_c: float) -> float:
    """Rainfall seasonality amplitude in [0, 0.9].

    Temperate climates (<15 C) rain year-round; warm climates get an
    increasingly monsoonal wet season. This is what makes the held-out
    monsoon regime structurally different, not just a corner of the box.
    """
    return float(np.clip((temp_c - 15.0) / 12.0, 0.0, 1.0) * 0.9)


def temp_amplitude(temp_c: float) -> float:
    """Seasonal temperature half-range: large in temperate, small in tropics."""
    return float(np.clip(12.0 - 0.35 * (temp_c - 10.0), 2.0, 12.0))


def generate_forcing(rainfall_mm: float, temp_c: float, years: int, seed: int) -> dict:
    """Daily rain, temperature, PET, AET and drainage, all in mm/day or C."""
    rng = np.random.default_rng(seed)
    n = years * DAYS_PER_YEAR
    doy = np.arange(n) % DAYS_PER_YEAR
    phase = 2 * np.pi * (doy - 105) / DAYS_PER_YEAR  # peak ~ mid-July

    # ---- rain: seasonally modulated Bernoulli occurrence x gamma amounts
    s = seasonality(temp_c)
    p_mean = rainfall_mm / (DAYS_PER_YEAR * MEAN_WET_DAY_MM)
    wet_amount = MEAN_WET_DAY_MM
    if p_mean > 0.6:  # very wet climates: more rain per wet day instead
        wet_amount = rainfall_mm / (DAYS_PER_YEAR * 0.6)
        p_mean = 0.6
    p = np.clip(p_mean * (1.0 + s * np.sin(phase)), 0.0, 1.0)
    p *= p_mean / p.mean()  # keep annual mean after clipping
    wet = rng.random(n) < p
    amounts = rng.gamma(GAMMA_SHAPE, wet_amount / GAMMA_SHAPE, n)
    rain = np.where(wet, amounts, 0.0)

    # ---- temperature: seasonal sinusoid + AR(1) anomalies
    noise = np.empty(n)
    noise[0] = rng.normal(0, 2.5)
    eps = rng.normal(0, 2.5 * np.sqrt(1 - 0.7**2), n)
    for i in range(1, n):
        noise[i] = 0.7 * noise[i - 1] + eps[i]
    temp = temp_c + temp_amplitude(temp_c) * np.sin(phase) + noise

    # ---- bucket water balance
    pet = np.maximum(0.0, 0.13 * temp + 0.5)
    aet = np.empty(n)
    drain = np.empty(n)
    S = 0.7 * S_MAX_MM
    for i in range(n):
        S += rain[i]
        a = min(pet[i] * min(1.0, S / (0.7 * S_MAX_MM)), S)
        S -= a
        d = max(0.0, S - S_MAX_MM)
        S -= d
        aet[i], drain[i] = a, d

    f32 = lambda x: x.astype(np.float32)  # noqa: E731
    return {
        "rain": f32(rain),
        "temp": f32(temp),
        "pet": f32(pet),
        "aet": f32(aet),
        "drainage": f32(drain),
    }


def weekly(x: np.ndarray, how: str = "sum") -> np.ndarray:
    w = x.reshape(-1, DAYS_PER_WEEK)
    return w.sum(1) if how == "sum" else w.mean(1)
