# StoneSink

**Forecasting ten years of carbon removal from a few years of sparse measurements.**

![StoneSink landing page: a drone spreads crushed rock over a field, next to a forecast for one example farm](docs/images/home.webp)

Spreading crushed basalt on farmland captures CO₂. This is called enhanced rock weathering. The hard part is showing how much carbon it removed, because that takes years of water samples.

StoneSink is a generative deep learning model. It reads a few years of patchy, noisy drainage measurements from one field and draws 200 possible ten-year futures. Together they give a range, not just a single number.

## Research question

> In simulated rock weathering with unknown soil properties, how many years of sparse, noisy monitoring does a generative model need for reliable ten-year carbon forecasts? Does the answer hold in a climate it has never seen?

## Status

| Part | State |
|---|---|
| Soil simulator (PHREEQC) | Working |
| Forecasting models and baselines | Working, early trial scored |
| Web app with 3D pages | Working, runs on your own computer |
| Full training on Kaggle | Still to finish |
| Final scores on the test and monsoon farms | Not opened yet, on purpose |

## How it works

1. **Simulate.** Each farm is a one-metre soil column, run week by week in PHREEQC with and without rock. The difference is the net carbon removal.
2. **Measure.** The model sees what a real project might have: a visit every four weeks, 20% of visits missed and 10% lab noise. It never sees the hidden soil properties or future weather.
3. **Forecast.** A Transformer or GRU encoder reads the measurements. A flow-matching generator then turns random noise into forty quarters of carbon, once for each future.
4. **Score.** The score covers years 6 to 10, which no measurement has seen.

The design has 5,000 farms:

| Group | Farms | Use |
|---|---|---|
| Training | 3,383 | The model learns from these |
| Validation | 390 | Choosing settings |
| Test | 449 | Opened once, at the end |
| Monsoon | 778 | Hot and wet farms, never used in training |

## Early trial results

**These are not the final results.** The networks learned from 756 farms with fixed soil and were scored on 89 others, so small gaps between models may be chance.

Forecast error for years 6 to 10, lower is better:

| Years measured | 0 | 1 | 2 | 3 | 5 |
|---|---|---|---|---|---|
| **Flow matching (ours)** | 29.0% | 19.9% | 19.4% | 16.0% | 15.2% |
| Bell curve network | 31.8% | 20.6% | 19.6% | 16.2% | 16.1% |
| XGBoost | 32.7% | 30.4% | 26.8% | 22.0% | 22.6% |
| Current rate continues | – | 61.3% | 55.2% | 56.3% | 48.1% |

We propose to call monitoring "enough" when the error is at most 25% and the 90% ranges hold the true value for 85 to 95% of farms. In this trial, the flow model's ranges held it for 84 to 89% of farms.

## The web app

| Forecast page | About page |
|---|---|
| ![Forecast page with a 3D soil block and 200 futures drawn as ribbons](docs/images/forecast.webp) | ![About page with 5,000 farms drawn as dots, sorted by climate](docs/images/about-data.webp) |

- **Home:** a 3D drone scene and a scroll story, from rock on the field to 200 futures.
- **Forecast:** pick an example farm or enter your own, then see the futures in 3D or as an exact chart.
- **About:** the project in seven sections, including the model turning noise into futures step by step.

The scenes are illustrations. The forecasts, example farms and scores come from the project's own model and simulator. The app runs only on your computer, and farm data never leaves it.

## Run it

You need Python 3.12 and Node. Node is only used to build the pages.

```bash
git clone https://github.com/SK4LEGENDS/StoneSink.git
cd StoneSink
python -m venv .venv
.venv\Scripts\activate            # Windows. On Mac or Linux: source .venv/bin/activate
pip install -r requirements.txt

npm --prefix app/web install
npm --prefix app/web run build
python app/server.py              # then open http://127.0.0.1:8000
```

**Trained models are not in this repository.** Without a `.pt` file in `runs/`, the pages open but the Forecast page cannot make a forecast, and the About page has no scores to show.

## Train your own model

Full runs are meant for Kaggle, not a laptop:

1. Run `python kaggle/make_notebooks.py`, then upload `kaggle/stonesink_code.zip` to Kaggle as a dataset.
2. Run the notebooks `simulate_1` to `simulate_4` on CPU.
3. Run `train.ipynb` on GPU, then put the finished `.pt` files in `runs/`.

A short local version, with fewer farms:

```bash
python -m sim.pairs --n 5000 --first 32 --jobs 8 --out data/pairs_pilot
python -m forecast.data --pairs data/pairs_pilot
python -m forecast.train --model flow --encoder transformer
python -m forecast.evaluate --runs flow_transformer_s0
```

Run the tests with `python -m pytest -q`.

## Folders

| Folder | What is inside |
|---|---|
| `sim/` | The PHREEQC soil column, and farms with and without rock |
| `forecast/` | Data, models, baselines, training, scoring and prediction |
| `app/` | The local server, example farms and the React site in `app/web` |
| `kaggle/` | Notebooks for the long runs |
| `scripts/`, `figures/` | The simulator check against a published trial |
| `docs/plan/` | The full project plan as a web page |
| `tests/` | Tests for the simulator, models and server |

## Limits

- **Everything is simulated.** The answers hold inside this simulator and are not advice for a real field.
- **Some ranges are our assumptions,** such as reaction speed, natural carbonate, lime and how often samples are missed.
- **The simulator is not validated.** Its reaction speed was matched to the 2023 preprint of a US Corn Belt trial (15.4 ± 4.1 t CO₂/ha over four years). The published 2024 value is lower, 10.5 ± 3.8, and our simulator gives 14.1 on the same basis. That is inside the error range, but near its top.
- **Real projects mostly test soil.** Our model reads drainage water, which is harder to collect.
- **The soil column is simple.** It has no crops or fertiliser.

## Sources

- Beerling et al. (2024), [Enhanced weathering in the US Corn Belt delivers carbon removal with agronomic benefits](https://doi.org/10.1073/pnas.2319436121), PNAS
- Lipman et al. (2022), [Flow Matching for Generative Modeling](https://arxiv.org/abs/2210.02747)
- [PHREEQC version 3](https://www.usgs.gov/software/phreeqc-version-3), US Geological Survey
