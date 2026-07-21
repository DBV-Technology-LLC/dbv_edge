# SPDX-License-Identifier: LGPL-3.0-or-later
"""dbv-edge — Python library for the DBV acoustic sensor."""

from importlib.metadata import PackageNotFoundError, version as _pkg_version

try:
    __version__ = _pkg_version("dbv-edge")
except PackageNotFoundError:
    __version__ = "0.0.0+unknown"

from dbv_edge.data.frames import TimeSeriesFrame, FFTFrame, Scale
from dbv_edge.data.buffer import Frame, FrameBuffer
from dbv_edge.data.stream import DataStream, StreamStats
from dbv_edge.transport.base import AbstractTransport
from dbv_edge.transport.usb_serial import SerialTransport

__all__ = [
    "AbstractTransport",
    "DataStream",
    "FFTFrame",
    "Frame",
    "FrameBuffer",
    "Scale",
    "SerialTransport",
    "StreamStats",
    "TimeSeriesFrame",
    "__version__",
]
