## 1.0.0 - 2026-08-04

First stable release. License and copyright formalization; API unchanged
from 0.0.3.

### 8/4/2026
- SPDX-FileCopyrightText / SPDX-License-Identifier headers on every source file
- LICENSE: DBV Technology LLC copyright assertion above the LGPL-3.0-or-later text
- README: copyright + trademark notice in the License section; install refs point at v1.0.0

## 0.0.3 - 2026-07-27

New 20-byte packet header (exact-Hz freq, decim/win/ovl, filtered bit, CRC-8),
self-describing frames, and headless/interop examples (terminal waterfall,
browser viewer, MATLAB capture).

### 7/27/2026
- header.py: 20-byte header — freq u32 exact Hz (was u16 kHz), decim/win/ovl u8 fields, filtered options bit
- header CRC-8/SMBUS verified in the parser; bad headers rejected, counted as crc_errors in StreamStats
- frames.py: Window enum; win/ovl/decim/filtered carried on frames; TS duration/sample_rate are decim-aware
- decim now applies to TS too — TS examples pin decim=1
- ControlClient.filt() + StreamConfig.filt: DECIM anti-alias FIR (0.45*fs/M) enable/disable
- adding examples/term_fft.py: FFT waterfall in the terminal (SSH-friendly)
- adding examples/web_view.py: live TS/FFT browser viewer, stdlib HTTP only
- adding examples/matlab_capture_ts.py/.m: capture TS into the MATLAB workspace via py interop
- tests split into test_api.py / test_buffer.py (was test_smoke.py); pyproject trimmed

## 0.0.2 - 2026-07-24

Command/control layer and high-level Device: $EAR request/response client,
validated StreamConfig settings object, Device orchestrator, TS-to-WAV example.

### 7/24/2026
- adding control/config.py StreamConfig: immutable validated stream settings, cfg() round trip
- ControlClient.apply() / Device.configure() take and return StreamConfig
- converting examples/stream_stats.py to the Device API
- README quick usage on the Device API

### 7/23/2026
- adding control/client.py ControlClient: $EAR request/response engine with timeouts + one typed method per command
- adding device.py Device: owns both ports, configure/start/frames/stop lifecycle, context manager
- adding examples/record_wav_ts.py: record the TS stream to a .wav file
- public exports ControlClient, Device, StreamConfig

## 0.0.1 - 2026-07-21

Bare-minimum USB stream driver: open a COM port, parse the EAR wire format,
consume typed frames from a background reader thread.

### 7/21/2026
- adding buffer.py FrameBuffer: bounded drop-oldest mailbox between reader thread and app
- adding stream.py DataStream: reader thread, wrap-safe gap detection, frames() iterator, StreamStats
- adding transport/base.py AbstractTransport ABC + transport/usb_serial.py SerialTransport
- adding examples/stream_stats.py: stream statistics over time (pkt/s, kB/s, gaps, resyncs, dropped)
- public exports in dbv_edge/__init__.py
- planned for v0.0.2: control layer ($EAR command client), discovery, Device orchestrator, pytest suite

### 7/20/2026
- adding header.py with structs from C code
- adding frames.py with TS/FFT data formats
- adding codec.py for byte stream parsing
