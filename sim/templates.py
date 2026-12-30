"""PHREEQC input as f-string templates.

One PHREEQC "cell" = the pore water of one 5 cm soil layer under 1 m^2,
represented as 1 kg water. Quantities per m^2 are recovered by multiplying
by the cell's pore volume (dz * theta * 1000 L).

Rate parameters are Palandri & Kharaka (2004, USGS OFR 2004-1068) TST
parameters: log10 k25 (mol m^-2 s^-1), Ea (kJ/mol), and reaction order on
a(H+) for the acid mechanism. Labradorite stands in for basaltic plagioclase.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Basalt mineralogy. mass fraction, molar mass (kg/mol), cation charge
# equivalents released per mol (for CDR accounting), rate parameters.
MINERALS = {
    "Labradorite": dict(
        frac=0.50, M=0.2706, eq=1.5,
        logk_a=-7.87, Ea_a=42.1, n_a=0.626, logk_n=-10.91, Ea_n=45.2,
    ),
    "Diopside": dict(
        frac=0.30, M=0.21655, eq=4.0,
        logk_a=-6.36, Ea_a=96.1, n_a=0.71, logk_n=-11.11, Ea_n=40.6,
    ),
    "Forsterite": dict(
        frac=0.08, M=0.14069, eq=4.0,
        logk_a=-6.85, Ea_a=67.2, n_a=0.47, logk_n=-10.64, Ea_n=79.0,
    ),
}

# Labradorite (An50) log_k = mean of Albite and Anorthite in phreeqc.dat.
# Diopside / Forsterite log_k and delta_h after llnl.dat. They stay strongly
# undersaturated in soil water, so the rate is effectively far-from-equilibrium.
PHASES = """
PHASES
Labradorite
    Ca0.5Na0.5Al1.5Si2.5O8 + 8 H2O = 0.5 Ca+2 + 0.5 Na+ + 1.5 Al(OH)4- + 2.5 H4SiO4
    -log_k  -18.86
    -delta_h 18.74 kcal
Diopside
    CaMgSi2O6 + 4 H+ + 2 H2O = Ca+2 + Mg+2 + 2 H4SiO4
    -log_k  21.73
    -delta_h -32.3 kcal
Forsterite
    Mg2SiO4 + 4 H+ = 2 Mg+2 + H4SiO4
    -log_k  27.86
    -delta_h -49.1 kcal
EXCHANGE_SPECIES
    H+ + X- = HX
    -log_k 1.0
    -gamma 9.0 0.0
"""


def _rate(name: str) -> str:
    # PARM: 1 A0 (m2/kgw)  2 logk_a  3 Ea_a  4 n_a  5 logk_n  6 Ea_n  7 field factor
    return f"""{name}
    -start
    10 moles = 0
    20 IF M <= 0 THEN GOTO 200
    30 dT = 1 / TK - 1 / 298.15
    40 ka = 10 ^ PARM(2) * EXP(-PARM(3) * 1000 / 8.314 * dT) * ACT("H+") ^ PARM(4)
    50 kn = 10 ^ PARM(5) * EXP(-PARM(6) * 1000 / 8.314 * dT)
    60 area = PARM(1) * (M / M0) ^ 0.6667
    70 om = 1 - SR("{name}")
    80 IF om < 0 THEN om = 0
    90 moles = PARM(7) * area * (ka + kn) * om * TIME
    100 IF moles > M THEN moles = M
    200 SAVE moles
    -end
"""


RATES = "RATES\n" + "".join(_rate(n) for n in MINERALS)

SPECIES = [
    "Ca", "Mg", "Na", "K", "Cl", "Si", "Al", "Alk", "DIC", "pH",
    "Labradorite", "Diopside", "Forsterite",
    "Calcite", "Kaolinite", "Gibbsite", "Sepiolite", "CaX2", "MgX2", "NaX", "KX",
]
SPECIES_UNITS = {s: "mol/kgw" for s in SPECIES}
SPECIES_UNITS.update(pH="-", Alk="eq/kgw")

PUNCH = """SELECTED_OUTPUT 1
    -reset false
USER_PUNCH 1
    -headings cell """ + " ".join(SPECIES) + """
    10 PUNCH CELL_NO, TOT("Ca"), TOT("Mg"), TOT("Na"), TOT("K"), TOT("Cl"), TOT("Si"), TOT("Al")
    20 PUNCH ALK, TOT("C(4)"), -LA("H+")
    30 PUNCH KIN("Labradorite"), KIN("Diopside"), KIN("Forsterite")
    40 PUNCH EQUI("Calcite"), EQUI("Kaolinite"), EQUI("Gibbsite"), EQUI("Sepiolite(d)")
    50 PUNCH MOL("CaX2"), MOL("MgX2"), MOL("NaX"), MOL("KX")
"""


@dataclass
class ColumnConfig:
    n_cells: int = 20
    dz: float = 0.05            # m
    theta: float = 0.30         # volumetric water content (fixed)
    n_mix: int = 4              # cells receiving basalt (top 20 cm plough layer)
    rho_b: float = 1.35         # bulk density kg/L
    cec: float = 0.10           # mol_c / kg soil (10 cmol/kg)
    log_pco2: float = -2.0      # soil gas CO2 (1 %)
    rho_rock: float = 2900.0    # kg/m3
    roughness: float = 10.0     # BET / geometric surface area
    field_factor: float = 8.0   # lab -> field rate. 8 was matched to the 2023 preprint of
                                # Beerling et al. (15.4 +- 4.1 t CO2/ha over 4 yr). The published
                                # PNAS 2024 value is 10.5 +- 3.8 (Ca + Mg only), which fits ~5-6.
                                # Kept at 8: older datasets used it and their hashes omit defaults.
    dispersivity: float = 0.02  # m
    carb_depth: float = 1.0     # m; soil below this holds carbonate (1.0 = none in the column)
    carb_pct: float = 0.0       # % CaCO3 by weight there
    lime: float = 0.0           # t/ha CaCO3 already in the plough layer
    integrator: str = "-cvode true"  # KINETICS option; "-runge_kutta 3" is ~2x faster
    minerals: dict = field(default_factory=lambda: MINERALS)

    @property
    def pore_L(self) -> float:
        """Litres of pore water per cell per m^2."""
        return self.dz * self.theta * 1000.0


def mineral_inventory(app_rate_t_ha: float, grain_size_um: float, cfg: ColumnConfig) -> dict:
    """Moles and surface area per kgw in each plough-layer cell."""
    basalt_kg_m2 = app_rate_t_ha * 0.1
    per_kgw = basalt_kg_m2 / cfg.n_mix / cfg.pore_L
    ssa = cfg.roughness * 6.0 / (cfg.rho_rock * grain_size_um * 1e-6)  # m2/kg
    inv = {}
    for name, m in cfg.minerals.items():
        kg = per_kgw * m["frac"]
        inv[name] = dict(m0=kg / m["M"], A0=kg * ssa)
    return inv


def initial_calcite(cell: int, cfg: ColumnConfig) -> float:
    """mol/kgw in 1-based `cell`: soil carbonate below carb_depth plus lime in the plough layer."""
    kg = 0.0
    if (cell - 0.5) * cfg.dz > cfg.carb_depth:
        kg += cfg.carb_pct / 100 * cfg.rho_b / cfg.theta
    if cell <= cfg.n_mix:
        kg += cfg.lime * 0.1 / cfg.n_mix / cfg.pore_L
    return kg / 0.10009


def rain_solution(temp_c: float) -> str:
    return f"""SOLUTION 0 rain
    temp {temp_c:.3f}
    pH 5.6 charge
    units mmol/kgw
    Na 0.02
    Ca 0.005
    Cl 0.03
    C(4) 1 CO2(g) -3.4
"""


def setup_input(soil_ph: float, temp_c: float, inventory: dict, cfg: ColumnConfig) -> str:
    n = cfg.n_cells
    x_per_kgw = cfg.cec * cfg.rho_b / cfg.theta
    blocks = [PHASES, RATES, rain_solution(temp_c)]
    blocks.append(f"""SOLUTION 1-{n} soil water
    temp {temp_c:.3f}
    pH {soil_ph:.3f}
    units mmol/kgw
    Ca 1.0
    Mg 0.4
    Na 0.3
    K 0.2
    Si 0.2
    Al 1 Gibbsite 0.0
    C(4) 1 CO2(g) -3.4
    Cl 1 charge
EXCHANGE 1-{n}
    X {x_per_kgw:.5f}
    -equilibrate 1
""" + "".join(f"""EQUILIBRIUM_PHASES {i}
    CO2(g) {cfg.log_pco2} 10
    Calcite 0 {initial_calcite(i, cfg):.6g}
    Kaolinite 0 0
    Gibbsite 0 0
    Chalcedony 0 0
    Sepiolite(d) 0 0   # Mg-silicate clay: caps Mg in alkaline, poorly drained soils
""" for i in range(1, n + 1)))
    if inventory and any(v["m0"] > 0 for v in inventory.values()):
        lines = [f"KINETICS 1-{cfg.n_mix}"]
        for name, v in inventory.items():
            m = cfg.minerals[name]
            lines.append(
                f"{name}\n    -m0 {v['m0']:.6e}\n    -m {v['m0']:.6e}\n"
                f"    -parms {v['A0']:.6e} {m['logk_a']} {m['Ea_a']} {m['n_a']} "
                f"{m['logk_n']} {m['Ea_n']} {cfg.field_factor}"
            )
        lines.append(f"    {cfg.integrator}")
        blocks.append("\n".join(lines) + "\n")
    blocks.append("PRINT\n    -reset false\n")
    blocks.append(PUNCH)
    blocks.append("END\n")
    return "\n".join(blocks)


def equilibrate_input(cfg: ColumnConfig) -> str:
    return f"RUN_CELLS\n    -cells 1-{cfg.n_cells}\n    -time_step 0\nEND\n"


def set_temperature(temp_c: float, cfg: ColumnConfig) -> str:
    mods = "".join(
        f"SOLUTION_MODIFY {i}\n    -temperature {temp_c:.3f}\n" for i in range(1, cfg.n_cells + 1)
    )
    return rain_solution(temp_c) + mods


def week_input(temp_c: float, shifts: int, seconds: float, cfg: ColumnConfig) -> str:
    head = set_temperature(temp_c, cfg)
    if shifts == 0:
        return head + f"RUN_CELLS\n    -cells 1-{cfg.n_cells}\n    -time_step {seconds:.1f}\nEND\n"
    return head + f"""TRANSPORT
    -cells {cfg.n_cells}
    -shifts {shifts}
    -time_step {seconds / shifts:.3f}
    -flow_direction forward
    -boundary_conditions flux flux
    -lengths {cfg.n_cells}*{cfg.dz}
    -dispersivities {cfg.n_cells}*{cfg.dispersivity}
    -diffusion_coefficient 0.0
    -punch_cells 1-{cfg.n_cells}
    -punch_frequency 1
    -print_frequency 100000
END
"""


def kinetics_modify(cell: int, comps: dict) -> str:
    """Re-application: comps[name] = (m, m0, A0, parms tuple)."""
    out = [f"KINETICS_MODIFY {cell}"]
    for name, (m, m0, A0, rest) in comps.items():
        parms = " ".join(str(x) for x in (A0, *rest))
        out.append(f"    -component {name}\n        -m {m:.6e}\n        -m0 {m0:.6e}\n        -d_params {parms}")
    return "\n".join(out) + "\n"
