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
