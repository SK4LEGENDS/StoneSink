"""Save one forecast for the landing page, so that page never waits for the model.

    python app/make_hero.py          # rerun after adding a new trained model or new examples

Uses the high-removal example, because its curve is the easiest to read.
"""
import json
from pathlib import Path

import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forecast.predict import forecast, list_models  # noqa: E402

HERE = Path(__file__).parent


def main():
    ex = json.loads((HERE / "examples" / "high.json").read_text(encoding="utf-8"))
    model = list_models()[0]
    r = forecast(model["name"], ex["farm"], ex["samples"], ex["weather"], 5, ex["units"])
    out = {"model": r["model"], "truth": ex["truth"] if ex["target"] == model["target"] else None,
           "farm": ex["farm"], "weeks": [s["week"] for s in ex["samples"]],
           "years": [{k: y[k] for k in ("years", "cumulative", "late", "total")} for y in r["years"]]}
    (HERE / "web" / "src" / "hero.json").write_text(json.dumps(out), encoding="utf-8")
    # running totals of all 200 futures after 1 to 5 measured years, lowest first, for the 3D scene
    fan = [[np.round(p, 2).tolist() for p in sorted(np.cumsum(y["paths"], 1), key=lambda p: p[-1])] for y in r["years"][1:]]
    (HERE / "web" / "src" / "futures.json").write_text(json.dumps(fan, separators=(",", ":")), encoding="utf-8")
    print("saved hero.json and futures.json from", model["name"])


if __name__ == "__main__":
    main()
