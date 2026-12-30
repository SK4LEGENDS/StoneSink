"""StoneSink web app: a local page on top of forecast/predict.py. No extra packages needed.

    python app/server.py            # then open http://127.0.0.1:8000

It listens on this computer only, and farm data never leaves it.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from forecast.data import CHEM  # noqa: E402
from forecast.predict import WEATHER, InputError, forecast, list_models  # noqa: E402

MAX_BODY = 1_000_000
ONE_AT_A_TIME = threading.Lock()


def examples() -> list[dict]:
    order = {"low": 0, "middle": 1, "high": 2}
    files = sorted((HERE / "examples").glob("*.json"), key=lambda p: (order.get(p.stem, 9), p.stem))
    return [{"id": p.stem, **json.loads(p.read_text(encoding="utf-8"))} for p in files]


def run(req) -> dict:
    if not isinstance(req, dict):
        raise InputError("The request must be a JSON object.")
    farm, samples, weather = req.get("farm"), req.get("samples", []), req.get("weather", [])
    rows_ok = all(isinstance(t, list) and all(isinstance(r, dict) for r in t) for t in (samples, weather))
    if not isinstance(farm, dict) or not rows_ok:
        raise InputError("Farm facts, samples or weather are not in the expected form.")
    known = [m["name"] for m in list_models()]
    if not known:
        raise InputError("There is no trained model in the runs folder yet.")
    if req.get("model") not in known:                      # also keeps file paths out of load()
        raise InputError("That model is no longer in the runs folder. Reload the page.")
    with ONE_AT_A_TIME:
        return forecast(req["model"], farm, samples, weather, req.get("years"), req.get("units", "mmol/L"))


class Handler(BaseHTTPRequestHandler):
    def send(self, code: int, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def local(self) -> bool:
        """Refuse other host names, so a web page elsewhere cannot reach the app through DNS tricks."""
        if self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost"):
            return True
        self.send(403, {"error": "Open the app at http://127.0.0.1"})
        return False

    def do_GET(self):
        if not self.local():
            return
        path = self.path.split("?")[0]
        if path == "/":
            self.send(200, (HERE / "index.html").read_bytes(), "text/html")
        elif path == "/api/setup":
            self.send(200, {"models": list_models(), "examples": examples(), "chem": CHEM, "weather": WEATHER})
        else:
            self.send(404, {"error": "Not found"})

    def do_POST(self):
        if not self.local():
            return
        if self.path != "/api/forecast":
            return self.send(404, {"error": "Not found"})
        try:
            size = int(self.headers.get("Content-Length", 0))
        except ValueError:
            size = -1
        if not 0 < size <= MAX_BODY:
            self.close_connection = True
            return self.send(413, {"error": "The data is empty or too large."})
        try:
            self.send(200, run(json.loads(self.rfile.read(size))))
        except InputError as e:
            self.send(400, {"error": str(e)})
        except ValueError:
            traceback.print_exc()
            self.send(400, {"error": "The data could not be read."})
        except Exception:
            traceback.print_exc()
            self.send(500, {"error": "The model failed on this data. The terminal running the app shows why."})

    def log_message(self, fmt, *args):
        if len(args) < 2 or str(args[1]) != "200":          # only problems
            super().log_message(fmt, *args)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"StoneSink is running at http://127.0.0.1:{a.port}  (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
