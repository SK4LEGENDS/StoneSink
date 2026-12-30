"""Phase 1 gate: one column, chemically sensible against a published trial.

Reference: Beerling et al. (2024) PNAS, US Corn Belt, basalt 50 t/ha/yr for
4 years: cumulative CDR potential 10.5 +- 3.8 t CO2/ha (soil mass balance, Ca + Mg
only). field_factor = 8 was matched to the 2023 preprint, which gave 15.4 +- 4.1.

Writes figures/phase1_column.png and figures/phase1_summary.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from joblib import Parallel, delayed  # noqa: E402

from sim.runner import cdr_dissolution, mass_balance, run_column  # noqa: E402

CORN_BELT = dict(rainfall=1000, temp=11, soil_ph=6.0, grain_size=100)
SEEDS = range(1, 6)
REF, REF_SD = 10.5, 3.8  # t CO2/ha over 4 yr, Beerling et al. 2024


def trial(seed):
    ds = run_column(app_rate=50, years=4, seed=seed, reapply=True, **CORN_BELT)
    return cdr_dissolution(ds, ca_mg_only=True)


def ten_year(app_rate, seed=1):
    return run_column(app_rate=app_rate, years=10, seed=seed, **CORN_BELT)


def main():
    out = ROOT / "figures"
    out.mkdir(exist_ok=True)
    jobs = [delayed(trial)(s) for s in SEEDS] + [delayed(ten_year)(a) for a in (0, 50)]
    res = Parallel(n_jobs=len(jobs))(jobs)
    cdr4 = np.stack(res[: len(SEEDS)])
    ctrl, trt = res[len(SEEDS):]

    final = cdr4[:, -1]
    mb = mass_balance(trt)
    exp_alk = lambda ds: np.cumsum(ds["export"].sel(species_sol="Alk").values)  # noqa: E731
    excess_alk = exp_alk(trt) - exp_alk(ctrl)  # eq/m2 vs no-basalt control
    summary = dict(
        reference="Beerling et al. 2024 PNAS: 10.5 +- 3.8 t CO2/ha over 4 yr, Ca + Mg only",
        simulated_4yr_cdr_t_ha_mean=float(final.mean()),
        simulated_4yr_cdr_t_ha_sd_over_weather_seeds=float(final.std()),
        within_reference_1sigma=bool(abs(final.mean() - REF) <= REF_SD),
        ten_year_single_dose_cdr_t_ha=float(cdr_dissolution(trt)[-1]),
        ten_year_excess_alkalinity_export_t_co2_ha=float(excess_alk[-1] * 0.044 * 10),
        mass_balance_residual_mol_m2=float(mb["residual"][-1]),
        mass_balance_cum_export_mol_m2=float(mb["cum_export"][-1]),
        topsoil_pH_initial=float(trt.chemistry.sel(species="pH")[0, 0]),
        topsoil_pH_10yr=float(trt.chemistry.sel(species="pH")[-1, 0]),
        control_topsoil_pH_10yr=float(ctrl.chemistry.sel(species="pH")[-1, 0]),
        note="field_factor 8 was matched to the 2023 preprint (15.4 +- 4.1); about 5-6 fits the published value. "
             "Consistency check, not validation",
    )
    (out / "phase1_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))

    yrs = trt.week.values / 52
    fig, ax = plt.subplots(2, 2, figsize=(11, 7.5), constrained_layout=True)
    a = ax[0, 0]
    for ds, lab, col in ((ctrl, "control", "0.55"), (trt, "50 t/ha basalt", "C0")):
        a.plot(yrs, ds.chemistry.sel(species="Alk")[:, -1] * 1e3, color=col, label=lab)
    a.set(xlabel="years", ylabel="alkalinity at 1 m (meq/kgw)", title="Drainage alkalinity")
    a.legend(frameon=False)

    a = ax[0, 1]
    for ds, lab, col in ((ctrl, "control", "0.55"), (trt, "50 t/ha basalt", "C0")):
        a.plot(yrs, ds.chemistry.sel(species="pH")[:, 1], color=col, label=lab)
    a.set(xlabel="years", ylabel="pH", title="Topsoil pH (5-10 cm)")

    a = ax[1, 0]
    wk = np.arange(cdr4.shape[1]) / 52
    a.fill_between(wk, cdr4.min(0), cdr4.max(0), alpha=0.3, color="C0", lw=0)
    a.plot(wk, cdr4.mean(0), color="C0", label="simulated (5 weather seeds)")
    a.errorbar([4], [REF], yerr=[REF_SD], fmt="o", color="C3", capsize=4, label="Beerling et al. 2024")
    a.set(xlabel="years", ylabel="cumulative CDR, Ca + Mg (t CO2/ha)", title="Corn Belt trial, 50 t/ha/yr")
    a.legend(frameon=False)

    a = ax[1, 1]
    a.plot(yrs, mb["residual"], color="C2")
    a.set(xlabel="years", ylabel="mol_c / m2", title="Base-cation mass-balance residual")
    fig.savefig(out / "phase1_column.png", dpi=140)


if __name__ == "__main__":
    main()
