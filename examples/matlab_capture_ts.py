# SPDX-License-Identifier: LGPL-3.0-or-later
""" matlab_capture_ts.py

Helper module for calling dbv_edge from MATLAB: capture N seconds of the
TS stream and hand the samples back in-memory (no temp files).

The samples are returned as raw little-endian int16 bytes because bytes
convert cleanly in every MATLAB version (typecast(uint8(...), 'int16')),
unlike numpy arrays whose auto-conversion depends on the MATLAB release.

MATLAB usage (see matlab_capture_ts.m for the full script):

    insert(py.sys.path, int32(0), 'd:/Python/dbv_edge/examples');
    res = py.matlab_capture_ts.capture_ts('COM14', 'COM13', 125000, 5);
    x   = typecast(uint8(res{1}), 'int16');
    fs  = double(res{2});

Python smoke test:
    python examples/matlab_capture_ts.py [--cmd COM14] [--stream COM13]

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-27

"""

import numpy as np

from dbv_edge import Device, StreamConfig, TimeSeriesFrame


def capture_ts(cmd: str = "COM14", stream: str = "COM13",
               freq: int = 125_000, seconds: float = 5.0) -> tuple[bytes, int, int]:
    """Capture `seconds` of TS samples and return (pcm_bytes, fs_hz, gaps).

    pcm_bytes is exactly seconds*fs int16 samples, little-endian. gaps is
    the stream gap count -- nonzero means samples are missing and the
    buffer's timeline is shortened accordingly.
    """

    # MATLAB passes numerics as double -- coerce to what the API expects
    freq = int(freq)
    seconds = float(seconds)

    with Device(cmd_port=str(cmd), stream_port=str(stream)) as dev:
        cfg = dev.configure(StreamConfig(mode="TS", freq=freq, decim=1))

        need = int(seconds * cfg.freq)
        got = 0
        chunks: list[np.ndarray] = []

        dev.start()
        for frame in dev.frames(only=TimeSeriesFrame):
            chunks.append(frame.data)
            got += frame.n_samples
            if got >= need:
                break
        dev.stop()

        gaps = dev.stream.stats.gaps

    data = np.concatenate(chunks)[:need]
    return data.tobytes(), cfg.freq, int(gaps)


if __name__ == "__main__":

    # Quick smoke test from plain Python (no MATLAB required)
    import argparse

    ap = argparse.ArgumentParser(description="capture_ts() smoke test")
    ap.add_argument("--cmd", default="COM14", help="command (CDC1) port")
    ap.add_argument("--stream", default="COM13", help="stream (CDC0) port")
    ap.add_argument("--freq", type=int, default=125_000, help="sample rate in Hz")
    ap.add_argument("--seconds", type=float, default=2.0, help="capture duration")
    args = ap.parse_args()

    pcm, fs, gaps = capture_ts(args.cmd, args.stream, args.freq, args.seconds)
    x = np.frombuffer(pcm, dtype=np.int16)
    print(f"{x.size} samples @ {fs} Hz ({x.size / fs:.2f} s), "
          f"rms={np.sqrt(np.mean(x.astype(np.float64) ** 2)):.1f} LSB, gaps={gaps}")
