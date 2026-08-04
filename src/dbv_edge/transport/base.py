# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
"""

This code defines the Abstract Base Class for the transport layer, providing a common interface for sending and receiving data across different transport mechanisms.

The EAR currently supports USB Serial (COM) but could support other transport mechanisms such as USB, TCP/IP, SPI, or I2C in the future...

Notes:
- base class defines methods without implementation. Requires subclasses to fill them in
- __enter__/__exit__ are concrete so every transport supports `with` for free

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-20

"""

from abc import ABC, abstractmethod

class AbstractTransport(ABC):
    @abstractmethod
    def open(self) -> None:
        """Acquire the underlying resource (port/socket). Idempotent calls are
        not required; callers open once. Raises on failure."""

    @abstractmethod
    def close(self) -> None:
        """Release the resource. Must be safe to call more than once and on a
        never-opened transport (best-effort teardown paths depend on this)."""

    @property
    @abstractmethod
    def is_open(self) -> bool:
        """True between a successful open() and close()."""

    @abstractmethod
    def read_available(self, max_size: int = 65536) -> bytes:
        """Return whatever bytes have ALREADY arrived (up to max_size),
        immediately. If none have arrived, block up to the transport's timeout
        for the first byte, then return what came -- possibly b"". Never blocks
        while data is waiting: callers rely on this to keep the OS RX buffer
        drained at stream rate."""

    @abstractmethod
    def write(self, data: bytes) -> int:
        """Send data in a SINGLE underlying write and return the byte count.
        The device treats one USB write as one command, so implementations must
        not split data across writes."""

    def __enter__(self) -> "AbstractTransport":
        self.open()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
