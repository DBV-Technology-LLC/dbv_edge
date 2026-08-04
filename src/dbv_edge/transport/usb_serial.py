# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" usb_serial.py

This code defines the USB serial port transport layer implementation for receiving stream packets from the EAR

Notes:
- serial obj assigned in open() NOT init so port is only claimed when open() is called

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-20   

"""

import serial

from dbv_edge.transport.base import AbstractTransport

class SerialTransport(AbstractTransport):
    """USB serial transport implementation for receiving stream packets from the EAR."""
    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 0.05,
                 dtr: bool = True, rts: bool = True):
        # baudrate is a formality: USB CDC ignores it, pyserial requires it.
        # timeout is the idle block in read_available(), not a data-wait.
        self._port = port
        self._baudrate = baudrate
        self._timeout = timeout
        self._dtr = dtr
        self._rts = rts
        self._serial = None             # assign in Open()

    def open(self) -> None:
        """Open the serial port."""
        self._serial = serial.Serial(port=self._port, baudrate=self._baudrate, timeout=self._timeout)
        
        # Grow the OS RX buffer: the default ~4 KB fills in a few ms at stream on Windows
        try:
            self._serial.set_buffer_size(rx_size=1 << 20)   # Windows-only; no-op elsewhere
        except Exception:
            pass

        self._serial.dtr = self._dtr
        self._serial.rts = self._rts
    
    def close(self) -> None:
        """Close the serial port."""
        if self._serial is not None:
            self._serial.close()
            self._serial = None
    
    @property
    def is_open(self) -> bool:
        """Check if the serial port is open."""
        return self._serial is not None and self._serial.is_open
    
    def read_available(self, max_size: int = 65536) -> bytes:
        """Read available data from the serial port up to max_size bytes."""
        if self._serial is None:
            raise RuntimeError("Serial port is not open")
        
        # Determine how many bytes are available to read from the serial port
        n = self._serial.in_waiting

        # Read data if waiting. otherwise read 1 byte to avoid immediate timeout/ get notified immediately when data comes in again
        return self._serial.read(size=min(n, max_size) if n else 1)

    def write(self, data: bytes) -> int:
        """Write data to the serial port."""
        if self._serial is None:
            raise RuntimeError("Serial port is not open")
        return self._serial.write(data)

if __name__ == "__main__":

    # Create a serial transport obj to connect to the EAR Stream
    t = SerialTransport(port="COM13", baudrate=115200, timeout=1)

    # Verify open / close
    t.open()
    print(f"Serial port open: {t.is_open}")
    t.close()
    print(f"Serial port open after close: {t.is_open}")

    # Verify read_available works
    t.open()
    print(f"Serial attempting to read...")
    data = t.read_available(max_size=8192)  # one gulp, or b'' after timeout
    print(f"Read {len(data)} bytes: {data[:32]!r}{'...' if len(data) > 32 else ''}")
    t.close()
    print(f"Serial port open after final close: {t.is_open}")

