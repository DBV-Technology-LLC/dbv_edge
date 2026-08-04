# dbv-edge

Python library for the DBV Embedded Acoustic Recorder - Edge Processing

## Install

```bash
pip install git+https://github.com/DBV-Technology-LLC/dbv-edge@v0.0.3
```

- pip install upgrades / removes old version automatically
- pip install also downgrades
- same version number will not reinstall without --force-reinstall

Optional extras:

| Extra | Pulls in | For |
|-------|----------|-----|
| `[test]` | `pytest` | Running the test suite |
| `[examples]` | `scipy` | Examples that save .mat files (record_fft) |
| `[dev]` | everything above + `build` | Local development |

`pip install "dbv-edge[dev] @ git+https://github.com/DBV-Technology-LLC/dbv-edge@v0.0.3"`

## Quick Start

Linux:
```shell
(.venv) user@bs:~/dbv-edge $ lsusb
Bus 001 Device 001: ID 1d6b:0002 Linux Foundation 2.0 root hub
Bus 001 Device 002: ID 0424:2514 Microchip Technology, Inc. (formerly SMSC) USB 2.0 Hub
Bus 001 Device 003: ID cafe:4002 DBV Technology, LLC Embedded Acoustic Recorder```

`ls -l /dev/serial/by-id/`

python examples/stream_stats.py --stream /dev/ttyACM0 --cmd /dev/ttyACM1

## API Usage

The device boots with streaming ON but requires $EAR,RECORD,ON to be sent for .wav file Runs

```python
from dbv_edge import Device, StreamConfig, TimeSeriesFrame

with Device(cmd_port="COM14", stream_port="COM13") as dev:
    dev.configure(StreamConfig(mode="TS", freq=125_000))
    dev.start()                                     # background reader thread
    for frame in dev.frames(only=TimeSeriesFrame):  # TimeSeriesFrame | FFTFrame
        print(frame.packet_id, frame.data.shape)
print(dev.stream.stats)     # packets, nbytes, gaps, resyncs, crc_errors, frames_dropped
```

`dev.control` is the full command client ($EAR,ACK/VER/TIME/STATUS/CH/STORAGE/STREAM/RECORD + stream settings).

## Features (v0.0.3)

- USB CDC stream transport (pyserial) behind an `AbstractTransport` ABC
- Time-series and FFT frame parsing — numpy arrays out, explicit dtype and sample rate
- Wire resync on false markers; header CRC-8 validation; gap detection via per-packet sequence numbers (no retry; gaps surface explicitly)
- Bounded drop-oldest frame buffer — a slow consumer loses old frames (counted), never stalls the reader
- Command/control client — $EAR request/response with timeouts, one typed method per command
- StreamConfig — immutable, validated stream settings; configure() returns the device's actual config
- Device — both ports as one object: configure/start/frames/stop, `with` releases everything

## Local development

Windows
```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```

Linux/MacOS
```shell
python3 -m venv .venv && source .venv/bin/activate`.
```

## Building from source

```bash
pip install build
python -m build
```

Output --> dist/dbv_edge-X.Y.Z-py3-none-any.whl + dist/dbv_edge-X.Y.Z.tar.gz

Version is derived from git tags via `setuptools-scm`. Tagged commits → `0.0.1`
Untagged commits after a tag → `0.0.2.dev<N>+g<sha>`

## Repo layout

```
src/dbv_edge/      installed package
  data/            wire format: header, frames, codec, buffer, stream
  transport/       byte transports: ABC + USB serial
  control/         $EAR command client + StreamConfig
  device.py        Device: control + stream as one object
examples/          runnable demos
```

## License

Copyright (C) 2026 DBV Technology LLC.

dbv-edge is free software, released under the GNU Lesser General Public
License v3.0 or (at your option) any later version (`LGPL-3.0-or-later`).
See [LICENSE](LICENSE).

"DBV" and the DBV logo are trademarks of DBV Technology LLC. This license
does not grant permission to use the DBV name, logo, or product names.
