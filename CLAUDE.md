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
  pairs.py            every farm with and without rock; what training data comes from
data/
  pairs/              shards from sim.pairs (gitignored, made on Kaggle)
  forecast.npz        table merged from the shards (gitignored)
  real/               field data for testing, not redistributed (gitignored)
  erw.zarr, erw_soil.zarr   older simulations without natural alkalinity; do not train on them
kaggle/               notebooks: simulate_1..4 (CPU), train (GPU)
forecast/
  data.py             simulations -> table -> noisy monitoring batches
  model.py            encoder (Transformer/GRU), flow-matching generator, Gaussian head
  baselines.py        current rate continues, XGBoost quantiles
  train.py            training loop, writes runs/<name>.pt
  evaluate.py         scores on export in years 6-10
  predict.py          one farm's own data -> forecast (old and new checkpoint layouts)
app/                  local web app: server.py, examples/, make_examples.py, make_hero.py, make_about.py
  web/                React site (Vite): Home, Forecast, About; built into web/dist (gitignored)
scripts/phase1_gate.py  simulator check against a published trial
tests/
docs/plan/            plan page
```

## Commands

```bash
python -m sim.pairs --n 5000 --first 32 --jobs 8 --out data/pairs_pilot   # short local pilot
python -m forecast.data --pairs data/pairs
python -m forecast.train --model flow --encoder transformer
python -m forecast.evaluate --runs flow_transformer_s0
npm --prefix app/web install && npm --prefix app/web run build   # once, and after page changes
python app/server.py                      # web app at http://127.0.0.1:8000
python -m forecast.predict --farm farm.json --samples samples.csv --weather weather.csv
python -m pytest -q
```

---

## Rules

- **Held-out farms.** Tune on `val` only. `test` and `monsoon` are scored once,
  after every choice is fixed (`evaluate --final`).
- **No peeking.** The model never gets the hidden soil properties
  (`field_factor`, `cec`, `log_pco2`, `carb_depth`, `carb_pct`), weather after monitoring stops, or
  noise-free chemistry. `tests/test_forecast.py` checks this.
- **Heavy runs go on Kaggle**, not the laptop: only tests and short pilots run locally.
- **Target is net CO2 removal:** treated farm minus its untreated twin, counting carbon
  from dissolved calcite and stored in new calcite (`sim/pairs.py`).
- **Score unseen years.** The headline target is net removal in years 6-10. The
  10-year total contains years that were measured.
- **XGBoost is a baseline row, not the research.** Report it honestly even when
  it wins.
- **Rule for "enough monitoring"** (proposed, fix before opening the test
  farms): error <= 25 % and 90 % ranges covering 85-95 % of farms. Always report
  the full curve as well.
- **Claims stay "within this simulator".** Say "we found no prior study", not
  "first".
- Do not commit `data/*.zarr`, `data/*.npz` or `runs/`.
- 1D column only. Free-tier GPU (Kaggle/Colab).
- **Web app** (`app/`) is a local demo on top of `forecast/predict.py`; it adds no
  Python packages and stays on this computer. Node is only needed to build the pages. Example farms come from `val`, never `test` or
  `monsoon`. After the training table changes, rerun `python app/make_examples.py`;
  after that or a new model, rerun `python app/make_hero.py` and `python app/make_about.py`, then build again. The About page reads
  `runs/scores_val.json`, or `scores_trial.json` until it exists. Names for the footer: `app/web/src/site.js`.

## Known assumptions to test

- `field_factor` range 0.8-16 is our choice around 8, which was matched to the 2023 preprint
  of Beerling et al. (15.4 +- 4.1 t CO2/ha). The published 2024 figure is 10.5 +- 3.8 (Ca + Mg
  only) and fits about 5-6, still inside the range. The code default stays 8 because the older
  datasets used it and their hashes leave out default values.
- Monitoring settings (visit every 4 weeks, 20 % missed, 10 % noise) are ours.
- Natural carbonate (57 % of farms, 0.5-10 % CaCO3 below 0.2-1 m) and lime (0-4 t/ha)
  ranges in `sim/pairs.py` are ours. They hide the rock signal in the drainage of many
  farms, as in the German lysimeters.
- Chemistry is stored per kg of water, and dissolution uses a little water, so
  mass balances need the water mass at high CEC (see `tests/test_sim.py`).
