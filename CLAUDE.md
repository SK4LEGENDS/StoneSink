# StoneSink

*Forecasting ten years of carbon removal from a few years of sparse measurements.*

A generative deep learning model that reads a few years of sparse, noisy
drainage measurements from a field treated with crushed basalt (enhanced rock
weathering, ERW) and generates many plausible 10-year carbon-export futures.

**Research question.** In simulated rock weathering with unknown soil
properties, how many years of sparse, noisy monitoring does a generative model
need to make reliable 10-year carbon forecasts, and does that hold in an unseen
climate?

The full plan, in plain language, is `docs/plan/index.html`. This direction
replaced the neural-operator (FNO) plan on 2026-12-25; the
old code is in git history up to commit `c9342d5`.

---

## Layout

```
sim/                  PHREEQC soil column (templates, runner, parse, weather, sweep)
data/
  erw_soil.zarr/          v2 simulations, soil properties varied (gitignored)
  erw_soil_params.parquet inputs + hash per run (commit this)
  erw.zarr/, params.parquet   v1, soil fixed; only for trials, never mix with v2
  forecast.npz            table built from v2 (gitignored)
forecast/
  data.py             simulations -> table -> noisy monitoring batches
  model.py            encoder (Transformer/GRU), flow-matching generator, Gaussian head
  baselines.py        current rate continues, XGBoost quantiles
  train.py            training loop, writes runs/<name>.pt
  evaluate.py         scores on export in years 6-10
scripts/phase1_gate.py  simulator check against a published trial
tests/
docs/plan/            plan page
```

## Commands

```bash
python -m sim.sweep --n 5000 --jobs 8 --vary-soil --out data/erw_soil.zarr   # resumable
python -m forecast.data
python -m forecast.train --model flow --encoder transformer
python -m forecast.evaluate --runs flow_transformer_s0
python -m pytest -q
```

---

## Rules

- **Held-out farms.** Tune on `val` only. `test` and `monsoon` are scored once,
  after every choice is fixed (`evaluate --final`).
- **No peeking.** The model never gets the hidden soil properties
  (`field_factor`, `cec`, `log_pco2`), weather after monitoring stops, or
  noise-free chemistry. `tests/test_forecast.py` checks this.
- **Score unseen years.** The headline target is export in years 6-10. The
  10-year total contains years that were measured.
- **XGBoost is a baseline row, not the research.** Report it honestly even when
  it wins.
- **Rule for "enough monitoring"** (proposed, fix before opening the test
  farms): error <= 25 % and 90 % ranges covering 85-95 % of farms. Always report
  the full curve as well.
- **Claims stay "within this simulator".** Say "we found no prior study", not
  "first".
- Do not commit `data/*.zarr`, `data/*.npz` or `runs/`.
- 1D column only. Free-tier GPU (Kaggle/Colab). No web app until after the paper.

## Known assumptions to test

- `field_factor` range 0.8-16 is our choice around the calibrated value 8.
- Monitoring settings (visit every 4 weeks, 20 % missed, 10 % noise) are ours.
- Export includes the soil's natural alkalinity. Runs without rock are needed to
  subtract it (pilot: at most 0.6 t CO2/ha in 10 years).
- Chemistry is stored per kg of water, and dissolution uses a little water, so
  mass balances need the water mass at high CEC (see `tests/test_sim.py`).
