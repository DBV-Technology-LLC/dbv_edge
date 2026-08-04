# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" stream_stats.py

USB Stream stats from EAR 

Usage:
    python examples/stream_stats.py [--cmd COM14] [--stream COM13] [--seconds 10]
    Ctrl+C stops early.
"""

import argparse
import time

from dbv_edge import Device


def main() -> None:
    ap = argparse.ArgumentParser(description="EAR stream statistics")
    ap.add_argument("--cmd", default="COM14", help="command (CDC1) port")
    ap.add_argument("--stream", default="COM13", help="stream (CDC0) port")
    ap.add_argument("--seconds", type=float, default=10.0, help="run time")
    args = ap.parse_args()

    # Create the EAR device
    with Device(cmd_port=args.cmd, stream_port=args.stream) as dev:
        dev.start()

        # Set up timer counters for elapsed time and printing intervals
        t0 = time.monotonic()
        t_print = t0
        try:
            # Loop over frames from device stream -- yields frames as they arrive
            for _frame in dev.frames():
                now = time.monotonic()

                # Print stream stats every sec
                if now - t_print >= 1.0:
                    st = dev.stream.stats
                    print(f"{now - t0:5.0f}  {st.packets:6d} pkts  "
                          f"{st.nbytes / 1024:8.1f} kB  gaps={st.gaps}  "
                          f"resyncs={st.resyncs}  crc={st.crc_errors}  "
                          f"dropped={st.frames_dropped}")
                    t_print = now

                # Break after specified run time
                if now - t0 >= args.seconds:
                    break
        except KeyboardInterrupt:
            pass

        st = dev.stream.stats
        elapsed = time.monotonic() - t0
        
        print(f"{elapsed:.1f} s: {st.packets} packets, {st.nbytes / 1024:.1f} kB, "
              f"gaps={st.gaps}, resyncs={st.resyncs}, crc={st.crc_errors}, "
              f"dropped={st.frames_dropped}")


if __name__ == "__main__":
    main()
