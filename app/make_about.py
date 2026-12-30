"""Save the real data behind the About page's animations.

    python app/make_about.py         # rerun after adding a new trained model or changing the farm table

Climate and split of all 5,000 farms (inputs only, no outcomes), and how the model turns noise into futures.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from forecast.predict import encode, list_models, load  # noqa: E402

GROUPS, YEARS, SHOWN, STEPS = ["train", "val", "test", "monsoon"], 3, 30, 10


def steps(net, b, n, seed=0):
    """The same Heun steps as FlowForecaster.sample, keeping every step: (STEPS + 1, n, 40)."""
    mem, pad = (x.repeat_interleave(n, 0) for x in net.enc(b))
    x = torch.randn(n, 40, generator=torch.Generator().manual_seed(seed))
    out, h = [x], 1 / STEPS

    def vel(x, t):
        return net.dec(x, torch.full((n,), t), mem, pad)[..., 0]
    for i in range(STEPS):
        v = vel(x, i * h)
        x = x + 0.5 * h * (v + vel(x + h * v, (i + 1) * h))
        out.append(x)
    return torch.stack(out)


def main():
    p = pd.read_parquet(ROOT / "data" / "pairs_pilot" / "params.parquet")
    farms = {"temp": p.temp.round(1).tolist(), "rain": p.rainfall.round().astype(int).tolist(),
             "group": "".join(str(GROUPS.index(s)) for s in p.split)}
    ex = json.loads((ROOT / "app" / "examples" / "high.json").read_text(encoding="utf-8"))
    m = next(m for m in list_models() if m["model"] == "flow")
    net, norm, meta = load(m["name"])
    b, _ = encode(ex["farm"], ex["samples"], ex["weather"], [YEARS], norm, meta, ex["units"])
    with torch.no_grad():
        z = steps(net, b, SHOWN)
        same = net.sample(b, SHOWN, STEPS, torch.Generator().manual_seed(0))[0]
    assert torch.allclose(z[-1], same, atol=1e-5), "the recorded steps no longer match FlowForecaster.sample"
    out = {"farms": farms, "noise": {"years": YEARS, "model": m["name"], "steps": np.round(z.numpy().astype(float), 2).tolist()}}
    path = ROOT / "app" / "web" / "src" / "about.json"
    path.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print("saved about.json from", m["name"], {g: farms["group"].count(str(i)) for i, g in enumerate(GROUPS)},
          "temp", p.temp.min().round(1), p.temp.max().round(1), "rain", p.rainfall.min().round(), p.rainfall.max().round(),
          "z", float(z.min()), float(z.max()), float(z[-1].min()), float(z[-1].max()), path.stat().st_size)


if __name__ == "__main__":
    main()
