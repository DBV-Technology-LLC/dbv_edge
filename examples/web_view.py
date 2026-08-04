# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" web_view.py

Minimal live viewer for a headless host: stdlib HTTP server + one inline
HTML page that polls /data at ~10 Hz and draws the latest TS waveform or
FFT spectrum on a <canvas>. No dependencies beyond the library; view from
any browser on the LAN (e.g. a phone: http://raspberrypi.local:8000).

A reader thread keeps only the newest frame as a JSON payload; the page
polls it. Polling beats websockets here: ~30 lines total, and 10 Hz is
plenty for an eyeball check.

Usage:
    python examples/web_view.py [--cmd COM14] [--stream COM13]
                                [--mode FFT] [--freq 125000] [--nfft 1024]
                                [--port 8000]
    Ctrl+C stops.

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-27

"""

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

from dbv_edge import Device, FFTFrame, StreamConfig, TimeSeriesFrame

TS_POINTS = 2000    # max waveform points per payload

PAGE = b"""<!doctype html>
<meta charset="utf-8">
<title>EAR live</title>
<body style="margin:16px;background:#111;color:#ccc;font-family:monospace">
<div id="info">connecting...</div>
<canvas id="c" width="900" height="300" style="width:100%;margin-top:8px"></canvas>
<script>
const cv = document.getElementById('c'), g = cv.getContext('2d');
const info = document.getElementById('info');
async function tick() {
  try {
    const d = await (await fetch('/data')).json();
    if (d.data) { draw(d); info.textContent = d.info; }
  } catch (e) { info.textContent = 'no data'; }
  setTimeout(tick, 100);
}
function draw(d) {
  const W = cv.width, H = cv.height, n = d.data.length;
  g.fillStyle = '#111'; g.fillRect(0, 0, W, H);
  g.strokeStyle = '#4c9'; g.beginPath();
  for (let i = 0; i < n; i++) {
    const y = d.kind === 'fft'
      ? (1 - (d.data[i] - d.floor) / -d.floor) * H  // floor..0 dBFS -> bottom..top
      : (0.5 - d.data[i] * 0.5) * H;                // -1..1 full scale
    const x = i / (n - 1) * W;
    i ? g.lineTo(x, y) : g.moveTo(x, y);
  }
  g.stroke();
}
tick();
</script>
"""


def reader(dev: Device, fs: int, floor: float, latest: dict) -> None:
    """Consume frames, keep only the newest one as a ready-to-send JSON body."""
    for frame in dev.frames():
        if isinstance(frame, FFTFrame):
            payload = {"kind": "fft", "floor": floor,
                       "info": f"FFT {frame.fft_size} pt @ {fs} Hz | "
                               f"0..{frame.sample_rate / 2000:g} kHz | "
                               f"{floor:g} dBFS floor",
                       "data": np.round(frame.dbfs(), 1).tolist()}
        elif isinstance(frame, TimeSeriesFrame):
            x = frame.data[::max(1, frame.n_samples // TS_POINTS)]
            payload = {"kind": "ts",
                       "info": f"TS @ {fs} Hz | {x.size} of {frame.n_samples} samples",
                       "data": np.round(x / 32768.0, 4).tolist()}
        else:
            continue
        with latest["lock"]:
            latest["body"] = json.dumps(payload).encode()


def main() -> None:
    ap = argparse.ArgumentParser(description="EAR live viewer in the browser")
    ap.add_argument("--cmd", default="COM14", help="command (CDC1) port")
    ap.add_argument("--stream", default="COM13", help="stream (CDC0) port")
    ap.add_argument("--mode", default="FFT", choices=("FFT", "TS", "fft", "ts"))
    ap.add_argument("--freq", type=int, default=125_000, help="sample rate in Hz")
    ap.add_argument("--nfft", type=int, default=1024, help="FFT size")
    ap.add_argument("--floor", type=float, default=-120.0,
                    help="dBFS at the bottom of the spectrum plot")
    ap.add_argument("--port", type=int, default=8000, help="HTTP port")
    args = ap.parse_args()

    latest = {"lock": threading.Lock(), "body": b"{}"}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/data":
                with latest["lock"]:
                    body, ctype = latest["body"], "application/json"
            elif self.path == "/":
                body, ctype = PAGE, "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass    # one line per poll otherwise

    with Device(cmd_port=args.cmd, stream_port=args.stream) as dev:
        mode = args.mode.upper()
        if mode == "FFT":
            cfg = dev.configure(StreamConfig(mode="FFT", freq=args.freq,
                                             nfft=args.nfft, win="HANN",
                                             ovl=0, scale="DB", decim=1))
        else:
            cfg = dev.configure(StreamConfig(mode="TS", freq=args.freq, decim=1))

        dev.start()
        threading.Thread(target=reader, args=(dev, cfg.freq, args.floor, latest),
                         daemon=True).start()

        print(f"{mode} @ {cfg.freq} Hz -> http://localhost:{args.port}  (Ctrl+C stops)")
        server = ThreadingHTTPServer(("", args.port), Handler)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        server.server_close()


if __name__ == "__main__":
    main()
