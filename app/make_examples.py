"""Write example farms for the web app from validation farms (never test or monsoon).

    python app/make_examples.py

Farms are picked by the size of their simulated 10-year total (20th, 50th and 80th
percentile), not by how well any model forecasts them. The simulator's true result
is stored so the app can show it next to the forecast.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forecast.data import CHEM, TABLE, Monitoring  # noqa: E402
from forecast.predict import WEATHER, farm_fields  # noqa: E402

OUT = Path(__file__).parent / "examples"
PICKS = [("low", "Low-removal farm", 0.2), ("middle", "Middle farm", 0.5), ("high", "High-removal farm", 0.8)]


def r4(x):
    return float(f"{x:.4g}")


def main():
    mon = Monitoring()
    with np.load(TABLE) as z:
        val = np.flatnonzero(z["split"] == "val")
        d = {k: z[k][val] for k in z.files if k in ("farm", "chem", "chem_ctrl", "flow", "weather", "y")}
    order = np.argsort(d["y"].sum(1))
    fields = farm_fields(d["farm"].shape[1])
    for n, (key, title, q) in enumerate(PICKS):
        i, rng = order[int(q * (len(order) - 1))], np.random.default_rng(n)
        farm = dict(zip(fields, map(float, d["farm"][i])))
        farm["grain_size"] = np.exp(farm["grain_size"])
        farm["soil_ph"] += mon.noise_soil_ph * rng.standard_normal()
        samples = []
        for t in range(int(rng.integers(0, mon.every_weeks)), 260, mon.every_weeks):
            if not d["flow"][i, t] or rng.random() < mon.p_missed:
                continue
            row = {"week": t + 1}
            for pre, src in (("", "chem"), ("ctrl_", "chem_ctrl")):
                if src not in d:
                    continue
                for j, k in enumerate(CHEM):
                    if rng.random() < mon.p_analyte:
                        continue
                    v = float(d[src][i, t, j])
                    row[pre + k] = round(v + mon.noise_ph * rng.standard_normal(), 2) if k == "pH" else r4(
                        1000 * v * np.exp(mon.noise * rng.standard_normal()))
            samples.append(row)
        w = d["weather"][i, :260].reshape(20, 13, 3)
        wx = np.stack([w[..., 0].sum(1), w[..., 1].mean(1), w[..., 2].sum(1)], 1)
        ex = {"name": title, "units": "mmol/L", "target": "net" if "lime" in fields else "export",
              "farm": {k: r4(v) for k, v in farm.items()}, "samples": samples,
              "weather": [{"quarter": j + 1, **{k: round(float(v), 1) for k, v in zip(WEATHER, r)}} for j, r in enumerate(wx)],
              "truth": [r4(v) for v in d["y"][i]]}
        OUT.mkdir(exist_ok=True)
        (OUT / f"{key}.json").write_text(json.dumps(ex, indent=1), encoding="utf-8")
        print(key, ex["farm"], len(samples), "samples, 10-year total", round(sum(ex["truth"]), 2))


if __name__ == "__main__":
    main()
