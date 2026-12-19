"""Data loss + physical residuals (charge balance, base-cation mass balance).

All residuals are evaluated in physical units on de-normalised states, so the
same functions serve as training penalties and as reported metrics.
"""
from __future__ import annotations

import torch

PORE_L = 15.0            # litres pore water per cell per m^2 (dz 0.05 m x theta 0.3)
RAIN_BC_EQ_L = 0.03e-3   # base-cation eq per litre of rain (Ca 0.005 mM, Na 0.02 mM)
MINERAL_EQ = {"Labradorite": 1.5, "Diopside": 4.0, "Forsterite": 4.0}


class Phys:
    def __init__(self, species):
        self.i = {s: k for k, s in enumerate(species)}

    def g(self, x, s):
        return x[:, self.i[s], :]

    def charge_residual(self, x):
        """(B, D) relative electroneutrality error of the pore water."""
        g = lambda s: self.g(x, s)  # noqa: E731
        cat = 2 * g("Ca") + 2 * g("Mg") + g("Na") + g("K")
        r = cat - g("Cl") - g("Alk")
        return r / (cat + g("Cl") + g("Alk").abs() + 1e-6)

    def bc_storage(self, x):
        """(B,) base cations held in the column, mol_c / m^2."""
        g = lambda s: self.g(x, s)  # noqa: E731
        per = (2 * g("Ca") + 2 * g("Mg") + g("Na") + g("K")
               + 2 * g("CaX2") + 2 * g("MgX2") + g("NaX") + g("KX")
               + 2 * g("Calcite") + 4 * g("Sepiolite"))
        return per.sum(-1) * PORE_L

    def release(self, x0, x1):
        return sum((self.g(x0, m) - self.g(x1, m)).sum(-1) * e for m, e in MINERAL_EQ.items()) * PORE_L

    def mass_residual(self, x0, x1, shifts):
        """(B,) one-step base-cation budget error, mol_c / m^2.

        Export is estimated from the bottom cell at the start of the week, the
        same approximation for model and simulator, so the simulator's own
        residual under this formula is the floor to compare against."""
        g = lambda s: self.g(x0, s)[:, -1]  # noqa: E731
        bottom = 2 * g("Ca") + 2 * g("Mg") + g("Na") + g("K")
        export = shifts * PORE_L * bottom
        rain_in = shifts * PORE_L * RAIN_BC_EQ_L
        return self.bc_storage(x1) - self.bc_storage(x0) + export - rain_in - self.release(x0, x1)


def step_loss(dz_pred, dz_true, x0=None, x1_pred=None, shifts=None, phys: Phys | None = None,
              w_charge=0.0, w_mass=0.0):
    data = torch.mean((dz_pred - dz_true) ** 2)
    out = {"data": data}
    total = data
    if phys is not None and w_charge > 0:
        c = torch.mean(phys.charge_residual(x1_pred) ** 2)
        out["charge"] = c
        total = total + w_charge * c
    if phys is not None and w_mass > 0:
        m = torch.mean(phys.mass_residual(x0, x1_pred, shifts) ** 2)
        out["mass"] = m
        total = total + w_mass * m
    out["total"] = total
    return out
