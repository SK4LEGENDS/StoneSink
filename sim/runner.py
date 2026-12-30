"""run_column(): build PHREEQC input, step it week by week, parse to xarray.

Unsaturated flow is approximated (see CLAUDE.md decision): water content is
fixed, and each week's bucket-model drainage is converted into an integer
number of PHREEQC TRANSPORT shifts (one shift = one cell pore volume). The
fractional remainder carries over to the next week, so long-run water flux
is exact. Weeks without a full shift run reaction only (RUN_CELLS).
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, replace

import numpy as np

from . import templates as T
from .parse import SOLUTE_IDX, blocks, to_dataset
from .weather import DAYS_PER_YEAR, generate_forcing, weekly

SIM_VERSION = "erw-sim 0.1.0 / phreeqc.dat (phreeqpython bundled IPhreeqc)"
SECONDS_PER_WEEK = 7 * 86400.0


def _iphreeqc():
    import phreeqpython
    from phreeqpython.viphreeqc import VIPhreeqc

    d = os.path.dirname(phreeqpython.__file__)
    ip = VIPhreeqc(os.path.join(d, "lib", "viphreeqc.dll" if os.name == "nt" else "viphreeqc.so"))
    ip.load_database(os.path.join(d, "database", "phreeqc.dat"))
    return ip


def param_hash(params: dict) -> str:
    return hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:16]


def config_overrides(cfg: T.ColumnConfig) -> dict:
    """Scalar column settings that differ from the defaults (empty for the v1
    dataset, so its hashes are unchanged)."""
    base = asdict(T.ColumnConfig())
    return {k: v for k, v in asdict(cfg).items() if k != "minerals" and v != base[k]}


class SimulationError(RuntimeError):
    pass


def run_column(
    rainfall: float,
    temp: float,
    soil_ph: float,
    app_rate: float,
    grain_size: float,
    years: int = 10,
    seed: int = 0,
    reapply: bool = False,
    config: T.ColumnConfig | None = None,
    forcing: dict | None = None,
):
    """Simulate one soil column.

    rainfall   mean annual precipitation, mm/yr
    temp       mean annual air temperature, C
    soil_ph    initial soil-water pH
    app_rate   basalt application, t/ha
    grain_size basalt grain diameter, um
    reapply    apply `app_rate` again at the start of every year (field-trial mode)

    Returns an xarray.Dataset with weekly chemistry (week 0 = initial state)
    and daily forcing.
    """
    cfg = config or T.ColumnConfig()
    params = dict(rainfall=rainfall, temp=temp, soil_ph=soil_ph, app_rate=app_rate,
                  grain_size=grain_size, years=years, seed=seed, reapply=reapply)
    if forcing is None:
        forcing = generate_forcing(rainfall, temp, years, seed)
    n_weeks = years * DAYS_PER_YEAR // 7
    temp_w = weekly(forcing["temp"].astype(np.float64), "mean")
    drain_w = weekly(forcing["drainage"].astype(np.float64), "sum")  # mm = L/m2

    ip = _iphreeqc()

    def run(s):
        try:
            ip.run_string(s)
        except Exception as e:  # IPhreeqc raises on input/convergence errors
            raise SimulationError(f"{e}\n{ip.get_error_string()}") from None
        return ip.get_selected_output_array()

    inv = T.mineral_inventory(app_rate, grain_size, cfg)
    run(T.setup_input(soil_ph, float(temp_w[0]), inv, cfg))
    state = blocks(run(T.equilibrate_input(cfg)), cfg.n_cells, 1)[0]

    nc, ns = cfg.n_cells, len(T.SPECIES)
    chem = np.empty((n_weeks + 1, nc, ns))
    chem[0] = state
    export = np.zeros((n_weeks, len(SOLUTE_IDX)))
    shifts = np.zeros(n_weeks, dtype=int)
    carry = 0.0

    for w in range(n_weeks):
        if reapply and w > 0 and w % 52 == 0 and app_rate > 0:
            run(_reapply_input(state, inv, cfg))
        carry += drain_w[w] / cfg.pore_L
        n = int(carry)
        carry -= n
        out = run(T.week_input(float(temp_w[w]), n, SECONDS_PER_WEEK, cfg))
        if n == 0:
            new = blocks(out, nc, 1)[0]
        else:
            snaps = blocks(out, nc, n)  # state after each shift
            # water leaving the base on shift k is the bottom cell before shift k
            leaving = np.concatenate([state[None, -1], snaps[:-1, -1]], axis=0)
            export[w] = leaving[:, SOLUTE_IDX].sum(0) * cfg.pore_L
            new = snaps[-1]
        chem[w + 1] = new
        state = new
        shifts[w] = n

    attrs = dict(params)
    attrs.update(
        reapply=int(reapply),
        sim_version=SIM_VERSION,
        param_hash=param_hash({**params, **config_overrides(cfg)}),
        config=json.dumps({k: v for k, v in asdict(cfg).items() if k != "minerals"}),
        minerals=json.dumps(cfg.minerals),
    )
    return to_dataset(chem, export, shifts, forcing, cfg, attrs)


def _reapply_input(state: np.ndarray, inv0: dict, cfg: T.ColumnConfig) -> str:
    """Add a fresh dose to every plough-layer cell.

    Surface area of the new grains adds to the remaining area of the old ones;
    m0 is reset to the new inventory so the shrinking-core term starts at 1.
    """
    out = []
    for cell in range(1, cfg.n_mix + 1):
        comps = {}
        for name, v in inv0.items():
            m_old = state[cell - 1, T.SPECIES.index(name)]
            # area of what is left of earlier doses (approx. as one population)
            a_old = v["A0"] * (m_old / v["m0"]) ** 0.6667 if m_old > 0 else 0.0
            m = cfg.minerals[name]
            rest = (m["logk_a"], m["Ea_a"], m["n_a"], m["logk_n"], m["Ea_n"], cfg.field_factor)
            m_new = m_old + v["m0"]
            comps[name] = (m_new, m_new, a_old + v["A0"], rest)
        out.append(T.kinetics_modify(cell, comps))
    return "".join(out)


# ---------------------------------------------------------------- diagnostics

def cdr_dissolution(ds, cfg: T.ColumnConfig | None = None, ca_mg_only: bool = False) -> np.ndarray:
    """Cumulative CO2 removal potential from mineral dissolution, t CO2/ha.

    Cation charge equivalents released by the basalt minerals x 1 mol CO2/eq
    x 44 g/mol, the same accounting basis as soil-based mass balance in
    field trials (before ocean / downstream losses). ca_mg_only leaves out the
    Na of labradorite (0.5 eq/mol), as Beerling et al. (2024) count it.
    """
    cfg = cfg or T.ColumnConfig()
    minerals = json.loads(ds.attrs["minerals"])
    chem = ds["chemistry"]
    eq = 0.0
    added = 0.0
    for name, m in minerals.items():
        mol = chem.sel(species=name).sum("depth").values * cfg.pore_L  # mol/m2 remaining
        if ds.attrs.get("reapply"):
            # add back doses applied after week 0 so the difference is dissolution
            dose = mol[0]
            # chemistry index i is the state after week i-1; doses go in at the
            # start of weeks 52, 104, ...  -> floor((i-1)/52) extra doses by i
            n_doses = np.where(ds.week.values > 0, np.floor((ds.week.values - 1) / 52), 0)
            added = dose * n_doses
        dissolved = mol[0] + added - mol
        eq = eq + dissolved * (m["eq"] - (0.5 if ca_mg_only and name == "Labradorite" else 0.0))
    return eq * 0.044 * 10.0  # mol/m2 * kg/mol -> kg/m2 ; x10 -> t/ha


def mass_balance(ds, cfg: T.ColumnConfig | None = None) -> dict:
    """Base-cation budget per week, mol_c/m2: residual = storage change + export
    - mineral release - rain input. Rain input is small and folded into the
    residual; the residual should be ~0 up to that and numerical error."""
    cfg = cfg or T.ColumnConfig()
    c = ds["chemistry"]
    L = cfg.pore_L
    dissolved = (2 * c.sel(species="Ca") + 2 * c.sel(species="Mg") + c.sel(species="Na")
                 + c.sel(species="K")).sum("depth") * L
    exch = (2 * c.sel(species="CaX2") + 2 * c.sel(species="MgX2")
            + c.sel(species="NaX") + c.sel(species="KX")).sum("depth") * L
    precip = (2 * c.sel(species="Calcite") + 4 * c.sel(species="Sepiolite")).sum("depth") * L
    storage = (dissolved + exch + precip).values
    e = ds["export"]
    exported = (2 * e.sel(species_sol="Ca") + 2 * e.sel(species_sol="Mg")
                + e.sel(species_sol="Na") + e.sel(species_sol="K")).values
    released = np.zeros_like(storage)
    for name, m in json.loads(ds.attrs["minerals"]).items():
        mol = c.sel(species=name).sum("depth").values * L
        released += (mol[0] - mol) * m["eq"]
    if ds.attrs.get("reapply"):
        released = np.full_like(released, np.nan)  # not tracked through doses
    cum_export = np.concatenate([[0.0], np.cumsum(exported)])
    resid = (storage - storage[0]) + cum_export - released
    return dict(storage=storage, cum_export=cum_export, released=released, residual=resid)
