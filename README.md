# dbv-edge

Python library for the DBV Embedded Acoustic Recorder

## Install

```bash
pip install git+https://github.com/DBV-Technology-LLC/dbv-edge@v0.0.1
```

Optional extras:

| Extra | Pulls in | For |
|-------|----------|-----|
| `[test]` | `pytest` | Running the test suite |
| `[dev]` | everything above + `build` | Local development |

## Quick usage

The device boots with streaming OFF — enable it on the CMD port first
(v0.0.1 has no command client yet; a command is one single write):

```python
from dbv_edge import DataStream, SerialTransport

cmd = SerialTransport("COM14", timeout=0.5)     # CMD port (CDC1), DTR on
cmd.open()
cmd.write(b"$EAR,STREAM,ON\r\n")

t = SerialTransport("COM13", timeout=0.05)      # stream port (CDC0)
stream = DataStream(t)
stream.start()                                  # background reader thread
try:
    for frame in stream.frames():               # TimeSeriesFrame | FFTFrame
        print(frame.packet_id, frame.data.shape)
finally:
    stream.stop()
    t.close()
    cmd.write(b"$EAR,STREAM,OFF\r\n")
    cmd.close()
print(stream.stats)     # packets, nbytes, gaps, resyncs, frames_dropped
```

More patterns in [examples/](examples/) — start with `stream_stats.py`.

## Features (v0.0.1)

- USB CDC stream transport (pyserial) behind an `AbstractTransport` ABC
- Time-series and FFT frame parsing — numpy arrays out, explicit dtype and sample rate
- Wire resync on false markers; gap detection via per-packet sequence numbers (no retry; gaps surface explicitly)
- Bounded drop-oldest frame buffer — a slow consumer loses old frames (counted), never stalls the reader

Planned (v0.0.2+): `$EAR` command client, device discovery by VID/PID, `Device` orchestrator, UDP transport.

## Concurrency model

Single owner per device — CDC ports and bound UDP sockets are OS-level exclusive. Multi-device will work as N independent instances of the planned `Device` orchestrator, with VID/PID discovery (both v0.0.2+); in v0.0.1, open one `SerialTransport` + `DataStream` per device.

## Local development

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```

On Linux/macOS: `python3 -m venv .venv && source .venv/bin/activate`.

## Building from source

```bash
pip install build
python -m build
# → dist/dbv_edge-X.Y.Z-py3-none-any.whl + dist/dbv_edge-X.Y.Z.tar.gz
```

Version is derived from git tags via `setuptools-scm`. Tagged commits → `0.0.1`; untagged commits after a tag → `0.0.2.dev<N>+g<sha>`.

## Repo layout

```
src/dbv_edge/      installed package
  data/            wire format: header, frames, codec, buffer, stream
  transport/       byte transports: ABC + USB serial
examples/          runnable demos
```

## License

LGPL-3.0-or-later. See [LICENSE](LICENSE)
