# SPDX-License-Identifier: LGPL-3.0-or-later
""" stream_stats.py

v0.0.1 example: stream from the EAR over USB and print stream statistics
once per second (packet rate, throughput, gaps, resyncs, dropped frames).

The device boots with streaming OFF, so this script first sends
$EAR,STREAM,ON on the CMD port (one single write; DTR must be asserted --
SerialTransport does that by default), then consumes frames.

Usage:
    python examples/stream_stats.py [--stream COM13] [--cmd COM14] [--seconds 10]
    Ctrl+C stops any time.
"""

import argparse
import time

from dbv_edge import DataStream, SerialTransport


def main() -> None:
    ap = argparse.ArgumentParser(description="EAR stream statistics over time")
    ap.add_argument("--stream", default="COM13", help="stream (CDC0) port")
    ap.add_argument("--cmd", default="COM14", help="command (CDC1) port")
    ap.add_argument("--seconds", type=float, default=None,
                    help="stop after N seconds (default: run until Ctrl+C)")
    args = ap.parse_args()

    # Turn streaming on. v0.0.1 has no control client yet: a command is just
    # one single write() of the full $EAR line (the firmware treats one USB
    # write as one command).
    cmd = SerialTransport(args.cmd, timeout=0.5)
    cmd.open()
    cmd.write(b"$EAR,STREAM,ON\r\n")

    t = SerialTransport(args.stream, timeout=0.05)
    stream = DataStream(t)
    stream.start()

    t0 = time.monotonic()
    t_win = t0
    prev = stream.stats
    print(f"{'sec':>5}  {'pkt/s':>7}  {'kB/s':>8}  {'gaps':>5}  {'resyncs':>7}  {'dropped':>7}")
    try:
        for _frame in stream.frames():
            now = time.monotonic()
            if now - t_win >= 1.0:
                st = stream.stats
                dt = now - t_win
                print(f"{now - t0:5.0f}  "
                      f"{(st.packets - prev.packets) / dt:7.1f}  "
                      f"{(st.nbytes - prev.nbytes) / 1024 / dt:8.1f}  "
                      f"{st.gaps:5d}  {st.resyncs:7d}  {st.frames_dropped:7d}")
                prev, t_win = st, now
            if args.seconds is not None and now - t0 >= args.seconds:
                break
    except KeyboardInterrupt:
        pass
    finally:
        stream.stop()
        t.close()
        cmd.write(b"$EAR,STREAM,OFF\r\n")
        cmd.close()

    st = stream.stats
    print(f"\ntotal: {st.packets} packets, {st.nbytes / 1024:.1f} kB, "
          f"gaps={st.gaps}, resyncs={st.resyncs}, dropped={st.frames_dropped}")


if __name__ == "__main__":
    main()
