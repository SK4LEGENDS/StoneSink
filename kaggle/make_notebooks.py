"""Writes the Kaggle notebooks and the code zip they use: python kaggle/make_notebooks.py"""
import json
import zipfile
from pathlib import Path

HERE, PARTS = Path(__file__).parent, 4
CODE = ["sim/__init__.py", "sim/parse.py", "sim/runner.py", "sim/sweep.py", "sim/templates.py", "sim/weather.py",
        "sim/pairs.py", "forecast/__init__.py", "forecast/data.py", "forecast/model.py", "forecast/train.py",
        "forecast/baselines.py", "forecast/evaluate.py"]
SETUP = """import os, shutil, zipfile
from pathlib import Path
INPUT, OUT, CODE = Path("/kaggle/input"), Path("/kaggle/working"), Path("/tmp/StoneSink")
CODE.mkdir(parents=True, exist_ok=True)
for z in INPUT.rglob("stonesink_code.zip"):              # Kaggle normally unzips it for you
    if z.is_file():
        zipfile.ZipFile(z).extractall(CODE)
for p in INPUT.rglob("pairs.py"):
    shutil.copytree(p.parent.parent, CODE, dirs_exist_ok=True)
assert (CODE / "sim/pairs.py").exists(), "Add the stonesink-code dataset with Add Input"
(CODE / "data").mkdir(exist_ok=True)
os.chdir(CODE)
"""


def notebook(name, cells, gpu):
    nb = dict(nbformat=4, nbformat_minor=5, metadata=dict(
        kernelspec=dict(name="python3", display_name="Python 3", language="python"),
        language_info=dict(name="python"),
        kaggle=dict(accelerator="nvidiaTeslaT4" if gpu else "none", isInternetEnabled=True, isGpuEnabled=gpu,
                    language="python", sourceType="notebook", dataSources=[])), cells=[])
    for i, (kind, text) in enumerate(cells):
        c = dict(cell_type=kind, id=f"c{i}", metadata={}, source=text.strip().splitlines(keepends=True))
        nb["cells"].append(c | (dict(execution_count=None, outputs=[]) if kind == "code" else {}))
    (HERE / name).write_text(json.dumps(nb, indent=1), encoding="utf8", newline="\n")


with zipfile.ZipFile(HERE / "stonesink_code.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in CODE:
        z.write(HERE.parent / f, f)

for i in range(1, PARTS + 1):
    notebook(f"simulate_{i}.ipynb", [
        ("markdown", f"""# StoneSink: simulate farms, part {i} of {PARTS}
Input: the **stonesink-code** dataset. Settings: **Internet on**, **Accelerator: None**.
Then **Save Version > Save & Run All (Commit)**. You can close the browser and switch the computer off.

If the last line says shards remain, add this notebook's own output as an input and run it again."""),
        ("code", f"PART = {i}      # 1, 2, 3 or 4: a different number in each simulate notebook\n\n" + SETUP
         + "!pip install -q phreeqpython zarr"),
        ("code", """# Quick check: one farm with and without rock
import time
from sim.pairs import make_params, run_pair
t = time.time()
r = run_pair(make_params(5000).loc[0])
assert r["ok"], r["error"]
net = (r["co2"] - r["co2_ctrl"]).sum()
assert abs(net - 3.64) < 0.1, f"expected about 3.64 t CO2/ha, got {net:.2f}"
print(f"works: {net:.2f} t CO2/ha in {time.time() - t:.0f} s on {os.cpu_count()} cores")"""),
        ("code", f"""# Keep the farms of an earlier session, then simulate the rest (at most about 11 hours)
(OUT / "pairs").mkdir(exist_ok=True)
for f in INPUT.rglob("shard_*.npz"):
    shutil.copy(f, OUT / "pairs")
!python -u -m sim.pairs --n 5000 --part {{PART - 1}}/{PARTS} --hours 11 --out {{OUT}}/pairs"""),
    ], gpu=False)

notebook("train.ipynb", [
    ("markdown", f"""# StoneSink: train and compare the models
Inputs: the **stonesink-code** dataset and the outputs of all {PARTS} `simulate` notebooks.
Settings: **Internet on**, **Accelerator: GPU T4 x2**. Then **Save Version > Save & Run All (Commit)**.

If it stops early, add this notebook's own output as an input and run it again: training resumes from its save points.
Only validation farms are scored here. The test and monsoon farms stay closed."""),
    ("code", SETUP + """(OUT / "runs").mkdir(exist_ok=True)
if not Path("runs").exists():
    os.symlink(OUT / "runs", "runs", target_is_directory=True)      # save points go straight to the output
!pip install -q xgboost"""),
    ("code", """!python -m forecast.data --pairs {INPUT}
import numpy as np
z = np.load("data/forecast.npz")
print(dict(zip(*np.unique(z["split"], return_counts=True))), "of 5000 farms")
for f in INPUT.rglob("*_s0*"):                          # save points and logs of an earlier session
    shutil.copy(f, "runs")"""),
    ("code", """# Two models at a time, one per GPU
import subprocess, sys, torch
gpus = max(1, torch.cuda.device_count())
jobs = [(m, e) for m in ("flow", "gaussian") for e in ("transformer", "gru")]
names = [f"{m}_{e}_s0" for m, e in jobs]
for i in range(0, len(jobs), gpus):
    ps = []
    for g, (m, e) in enumerate(jobs[i:i + gpus]):
        n = f"{m}_{e}_s0"
        log = Path(f"runs/{n}.log")
        if log.exists() and ": best val" in log.read_text():
            continue
        ps.append((n, subprocess.Popen([sys.executable, "-u", "-m", "forecast.train", "--model", m, "--encoder", e, "--epochs", "150"],
                                       env={**os.environ, "CUDA_VISIBLE_DEVICES": str(g)}, stdout=open(log, "a"), stderr=subprocess.STDOUT)))
    for n, p in ps:
        code = p.wait()
        print("\\n".join(Path(f"runs/{n}.log").read_text().splitlines()[-3:]), "\\n")
        assert code == 0, f"{n} failed, see runs/{n}.log\""""),
    ("code", "!python -m forecast.evaluate --runs {' '.join(names)}"),
    ("code", """shutil.make_archive(str(OUT / "stonesink_results"), "zip", OUT / "runs")
print("Download stonesink_results.zip from the Output tab")"""),
], gpu=True)
