# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" device.py

Device: High level Embedded Acoustic Recorder device
- ControlClient: Command Port (Serial Command / Control / Stream)
- DataStream: TS / FFT Stream

This object wraps the command and stream ports into a single high-level device interface.

The Device owns the Serial ports and handles their lifecycle (open/close)

Usage ex:

    with Device(cmd_port="COM14", stream_port="COM13") as dev:
        dev.configure(StreamConfig(mode="TS", freq=125_000))
        dev.start()
        for frame in dev.frames(only=TimeSeriesFrame):
            ...


Notes:
- The __enter__ and __exit__ handle opening and closing the device, so it can be used in a `with` statement for automatic resource management.
- configure() ensures stream is off / settings are updated and 
- Old-mode packets can still sit in OS buffers across a mode switch; packets
  are self-describing, so frames(only=...) is the filter for that.
- stop()/close() are best-effort and idempotent: a dead device on teardown
  doesn't raise out of a `with` block.

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-23

"""

from collections.abc import Iterator

import serial

from dbv_edge.control.client import ControlClient
from dbv_edge.control.config import StreamConfig
from dbv_edge.data.stream import DataStream
from dbv_edge.data.buffer import Frame
from dbv_edge.transport.base import AbstractTransport
from dbv_edge.transport.usb_serial import SerialTransport


class Device:
    """CMD + stream ports orchestrated as one device.
    configure() / start() / frames() / stop() / close()."""

    def __init__(self, cmd_port: str, stream_port: str, maxlen: int = 256) -> None:

        # Create the transport instances for CMD and stream ports
        self._cmd_t = SerialTransport(cmd_port, timeout=0.05)
        self._stream_t = SerialTransport(stream_port, timeout=0.05)

        # Create the control ($EAR,) and Stream (Frames) clients
        self.control = ControlClient(self._cmd_t)
        self.stream = DataStream(self._stream_t, maxlen=maxlen)

    def open(self) -> None:
        """Open the command (serial) device"""
        if not self._cmd_t.is_open:
            self._cmd_t.open()

    def close(self) -> None:
        """Stop everything and release both ports. Idempotent."""
        self.stop()
        self._stream_t.close()
        self._cmd_t.close()

    def __enter__(self) -> "Device":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def configure(self, config: StreamConfig) -> StreamConfig:
        """Disable Stream, apply the config and then return the updated
        device configuration (ground truth, reusable for a later restore)."""
        self.control.stream(False)
        return self.control.apply(config)

    def start(self) -> None:
        """Launch the reader thread, then enable the stream """
        self.stream.start()
        self.control.stream(True)

    def stop(self) -> None:
        """Disable the stream (best-effort) and stop the reader."""

        # Try to send stream-off Serial command
        try:
            self.control.stream(False)
        except Exception:
            pass    # device gone/unresponsive -- still tear down our side

        # Stop the reader thread (DataStream)
        self.stream.stop()

    def frames(self, only: type | None = None, timeout: float = 0.5) -> Iterator[Frame]:
        """Yield frames as they arrive; `only=TimeSeriesFrame` (or FFTFrame)
        drops stale other-mode packets buffered across a mode switch."""

        # This just yields frames back up from the stream frames but with a filter applied for the requested type
        for f in self.stream.frames(timeout):
            if only is None or isinstance(f, only):
                yield f


if __name__ == "__main__":

    # Quick Device Test Config / Stream 
    import time
    from dbv_edge.data.frames import TimeSeriesFrame

    # CTV Defaults COM14 (CMD) / COM13 (Stream)
    # Note: swapping these will run but hang due to no stream RX...

    # Wrap with try to catch Serial exceptions (invalid ports)
    try:
        # with gurantees __enter__ and __exit__ run. Not that COM exists
        with Device(cmd_port="COM14", stream_port="COM13") as dev:

            # Check / Print FW Version from Device
            print("VER:", dev.control.version())

            # Apply configuration
            cfg = dev.configure(StreamConfig(mode="TS",
                                             freq=125_000))

            print("CFG:", cfg)

            # Start the stream and collect frames for 2 sec
            dev.start()
            t0 = time.monotonic()
            n = 0

            for frame in dev.frames(only=TimeSeriesFrame):
                n += 1
                if time.monotonic() - t0 >= 2.0:
                    break

            dev.stop()
            print(f"{n} TS frames in 2 s, stats: {dev.stream.stats}")

    except Exception as e:
        print(f"Couldn't connect to Serial Device!! {e}")

    print("\ndevice: smoke ok")
