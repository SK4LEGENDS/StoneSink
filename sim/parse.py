"""PHREEQC selected output -> numpy blocks -> xarray Dataset."""
from __future__ import annotations

import numpy as np
import xarray as xr

from .templates import SPECIES, SPECIES_UNITS


def blocks(sel: list, n_cells: int, n_blocks: int) -> np.ndarray:
    """Last `n_blocks` full column snapshots, shape (n_blocks, n_cells, n_species).

    The selected output of one run_string call can carry leading rows (the
    boundary solution 0, the pre-transport state); the column snapshots we
    want are always the trailing n_blocks * n_cells rows.
    """
    rows = np.asarray(sel[1:], dtype=np.float64)
    need = n_blocks * n_cells
    if rows.shape[0] < need:
        raise RuntimeError(f"expected >= {need} rows of selected output, got {rows.shape[0]}")
    rows = rows[-need:].reshape(n_blocks, n_cells, -1)
    cells = rows[..., 0]
    if not np.all(cells == np.arange(1, n_cells + 1)):
        raise RuntimeError("selected output rows are not ordered cell 1..n")
    return rows[..., 1:]


def to_dataset(chem, export, shifts, forcing, cfg, attrs) -> xr.Dataset:
    n_weeks = chem.shape[0] - 1
    depth = (np.arange(cfg.n_cells) + 0.5) * cfg.dz
    ds = xr.Dataset(
        {
            "chemistry": (("week", "depth", "species"), chem.astype(np.float32)),
            "export": (("week_step", "species_sol"), export.astype(np.float32)),
            "shifts": (("week_step",), shifts.astype(np.int16)),
            **{k: (("day",), v) for k, v in forcing.items()},
        },
        coords={
            "week": np.arange(n_weeks + 1),
            "week_step": np.arange(1, n_weeks + 1),
            "depth": depth,
            "species": SPECIES,
            "species_sol": SOLUTES,
            "day": np.arange(len(next(iter(forcing.values())))),
        },
        attrs=attrs,
    )
    ds["chemistry"].attrs["units"] = ",".join(SPECIES_UNITS[s] for s in SPECIES)
    ds["export"].attrs["units"] = "mol/m2 per week leaving the column base"
    return ds


# dissolved totals that leave the column with drainage
SOLUTES = ["Ca", "Mg", "Na", "K", "Cl", "Si", "Al", "Alk", "DIC"]
SOLUTE_IDX = [SPECIES.index(s) for s in SOLUTES]
