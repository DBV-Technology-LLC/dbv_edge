# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" term_fft.py

Live FFT waterfall in the terminal: each printed line is one FFT frame,
each character one frequency band (low freq left), block height = level
in dBFS. Plain print() only -- works over any SSH session, no GUI.

The device-side DECIM setting throttles the line rate: at 125 kHz with
NFFT 1024 and DECIM 8 the waterfall scrolls at ~15 lines/s.

Usage:
    python examples/term_fft.py [--cmd COM14] [--stream COM13]
                                [--freq 125000] [--nfft 1024] [--decim 8]
                                [--floor -90] [--width 0 (0 = terminal)]
    Ctrl+C stops.

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-27

"""

import argparse
import shutil
import sys

import numpy as np

from dbv_edge import Device, FFTFrame, StreamConfig

BLOCKS = " ▁▂▃▄▅▆▇█"


def main() -> None:
    ap = argparse.ArgumentParser(description="EAR FFT waterfall in the terminal")
    ap.add_argument("--cmd", default="COM14", help="command (CDC1) port")
    ap.add_argument("--stream", default="COM13", help="stream (CDC0) port")
    ap.add_argument("--freq", type=int, default=125_000, help="sample rate in Hz")
    ap.add_argument("--nfft", type=int, default=1024, help="FFT size")
    ap.add_argument("--decim", type=int, default=8, help="FFT decimation (line rate)")
    ap.add_argument("--floor", type=float, default=-90.0, help="dBFS mapped to blank")
    ap.add_argument("--width", type=int, default=0, help="columns (0 = terminal width)")
    args = ap.parse_args()

    # Legacy Windows consoles default to a non-UTF-8 codepage
    if sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
        sys.stdout.reconfigure(encoding="utf-8")

    width = args.width or shutil.get_terminal_size().columns - 1

    with Device(cmd_port=args.cmd, stream_port=args.stream) as dev:
        cfg = dev.configure(StreamConfig(mode="FFT", freq=args.freq, nfft=args.nfft,
                                         win="HANN", ovl=0, scale="DB",
                                         decim=args.decim))
        fs_eff = cfg.freq / cfg.decim       # decimated rate feeding the FFT
        print(f"0 .. {fs_eff / 2000:g} kHz | NFFT {cfg.nfft} HANN | "
              f"{fs_eff / cfg.nfft:.0f} lines/s | {args.floor:g} dBFS floor | "
              f"Ctrl+C stops")

        dev.start()
        try:
            for frame in dev.frames(only=FFTFrame):
                db = frame.dbfs()
                # bins -> `width` bands, loudest bin wins each band
                w = min(width, db.size)
                edges = np.linspace(0, db.size, w + 1).astype(int)
                band = np.maximum.reduceat(db, edges[:-1])
                lvl = np.clip((band - args.floor) / -args.floor, 0.0, 1.0)
                print("".join(BLOCKS[int(v * (len(BLOCKS) - 1))] for v in lvl))
        except KeyboardInterrupt:
            pass
        dev.stop()

        st = dev.stream.stats
        print(f"\n{st.packets} packets, gaps={st.gaps} "
              f"resyncs={st.resyncs} dropped={st.frames_dropped}")


if __name__ == "__main__":
    main()
