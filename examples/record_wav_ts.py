# SPDX-License-Identifier: LGPL-3.0-or-later
""" record_wav_ts.py

Minimal example: configure the EAR for time-series streaming and record
N seconds to a .wav file.

The TS stream is int16 PCM already, so frames go to disk as-is. The WAV
sample rate is the device-echoed FREQ in Hz (exact) -- not the kHz-rounded
value in the packet headers. Stream gaps (see the final stats line) mean
missing samples: the file plays fine but its timeline is shortened.

Usage:
    python examples/record_wav_ts.py [--cmd COM14] [--stream COM13]
                                     [--freq 125000] [--seconds 5]
                                     [--out capture.wav]
"""

import argparse
import wave

from dbv_edge import Device, StreamConfig, TimeSeriesFrame


def main() -> None:
    ap = argparse.ArgumentParser(description="Record the EAR TS stream to a WAV file")
    ap.add_argument("--cmd", default="COM14", help="command (CDC1) port")
    ap.add_argument("--stream", default="COM13", help="stream (CDC0) port")
    ap.add_argument("--freq", type=int, default=125_000, help="sample rate in Hz")
    ap.add_argument("--seconds", type=float, default=5.0, help="record duration")
    ap.add_argument("--out", default="capture.wav", help="output .wav path")
    args = ap.parse_args()

    with Device(cmd_port=args.cmd, stream_port=args.stream) as dev:
        cfg = dev.configure(StreamConfig(mode="TS", freq=args.freq))
        print(f"recording {args.seconds:g} s @ {cfg.freq} Hz -> {args.out}")

        with wave.open(args.out, "wb") as w:
            w.setnchannels(dev.control.channels())
            w.setsampwidth(2)                       # int16
            w.setframerate(cfg.freq)

            need = int(args.seconds * cfg.freq)     # samples to capture
            got = 0
            dev.start()
            for frame in dev.frames(only=TimeSeriesFrame):
                w.writeframes(frame.data.tobytes())
                got += frame.n_samples
                if got >= need:
                    break
        dev.stop()

        st = dev.stream.stats
        print(f"wrote {got} samples ({got / cfg.freq:.2f} s), "
              f"gaps={st.gaps} resyncs={st.resyncs} dropped={st.frames_dropped}")


if __name__ == "__main__":
    main()
