# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
"""record_fft.py: Record the FFT stream from the DBV EAR

This script initializes a DBV EAR device and then configures it for FFT streaming
The script saves the FFT stream to a .mat file for plotting / spectrograms

MATLAB:
    load('capture.mat')          % data [n_frames x n_bins] + settings
    imagesc(double(data)'); axis xy

Requires scipy (pip install scipy).

Usage:
    python examples/record_fft.py [--cmd COM14] [--stream COM13]
                                  [--freq 125000] [--nfft 1024] [--win HANN]
                                  [--ovl 0] [--scale DB]
                                  [--seconds 5] [--out capture.mat]

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-24

"""

import argparse
import time

import numpy as np
from scipy.io import savemat

from dbv_edge import Device, FFTFrame, StreamConfig


def main() -> None:
    ap = argparse.ArgumentParser(description="Record the EAR FFT stream to a .mat file")
    ap.add_argument("--cmd", default="COM14", help="command (CDC1) port")
    ap.add_argument("--stream", default="COM13", help="stream (CDC0) port")
    ap.add_argument("--freq", type=int, default=125_000, help="sample rate in Hz")
    ap.add_argument("--nfft", type=int, default=1024, help="FFT size")
    ap.add_argument("--win", default="HANN", help="window type")
    ap.add_argument("--ovl", type=int, default=0, help="window overlap percent")
    ap.add_argument("--scale", default="DB", help="FFT scale: LIN | DB")
    ap.add_argument("--seconds", type=float, default=5.0, help="record duration")
    ap.add_argument("--out", default="capture.mat", help="output .mat path")
    args = ap.parse_args()

    with Device(cmd_port=args.cmd, stream_port=args.stream) as dev:
        cfg = dev.configure(StreamConfig(mode="FFT", freq=args.freq, nfft=args.nfft,
                                         win=args.win, ovl=args.ovl, scale=args.scale))
        print(f"recording {args.seconds:g} s of FFT frames -> {args.out}")

        data = []
        dev.start()
        t0 = time.monotonic()
        for frame in dev.frames(only=FFTFrame):
            data.append(frame.data)
            if time.monotonic() - t0 >= args.seconds:
                break
        dev.stop()

        savemat(args.out, {"data": np.stack(data), "freq": cfg.freq,
                           "nfft": cfg.nfft, "ws": cfg.ws, "win": cfg.win,
                           "ovl": cfg.ovl, "decim": cfg.decim, "scale": cfg.scale})

        st = dev.stream.stats
        print(f"wrote {len(data)} frames x {data[0].size} bins, "
              f"gaps={st.gaps} resyncs={st.resyncs} dropped={st.frames_dropped}")


if __name__ == "__main__":
    main()
