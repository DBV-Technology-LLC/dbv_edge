# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" client.py

ControlClient: request/response command layer for the EAR CMD port (CDC1).
uses StreamConfig for applying stream settings. 

Get a Value:
$EAR,[KEY]    --> $RSP,KEY,VAL

Set a Value:
$EAR,[KEY],[VAL]   --> $RSP,KEY,VAL

Error Response:
- $RSP,ERROR,KEY,REASON

NOTE: Not all values are settable. See below

Keys:             Description:                              Get/Set:
- $EAR,ACK        -- device responds with $RSP,ACK          - GET        
- $EAR,VER        -- firmware version "v3.2.2"              - GET
- $EAR,TIME       -- Time "2000-01-01_00-14-31"             - GET
- $EAR,STATUS     -- Recorder Status see ENUM               - GET
- $EAR,CH         -- Number of ADC channels                 - GET
- $EAR,STORAGE    -- Free space on the SD card in KiB       - GET
- $EAR,STREAM     -- USB stream on/off                      - GET/SET
- $EAR,RECORD     -- SD .wav recording on/off               - GET/SET
- $EAR,FREQ       -- Sample rate in Hz                      - GET/SET
- $EAR,MODE       -- Stream Mode TS or FFT                  - GET/SET
- $EAR,NFFT       -- FFT size                               - GET/SET
- $EAR,WS         -- Window size                            - GET/SET
- $EAR,WIN        -- Window type                            - GET/SET
- $EAR,OVL        -- Window overlap percent                 - GET/SET
- $EAR,DECIM      -- stream decimation factor M             - GET/SET
- $EAR,FILT       -- DECIM anti-alias FIR on/off            - GET/SET
- $EAR,SCALE      -- FFT scale (Linear or dB)               - GET/SET

Timeout:
- Raised if no $RSP arrives within timeout period
- Malformed / unknown commands get no reply from MCU

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-23

"""

import threading
import time

from dbv_edge.control.config import StreamConfig
from dbv_edge.transport.base import AbstractTransport


class ControlClient:
    """Typed $EAR command client. request() is the engine; one thin method
    per firmware command sits on top."""

    def __init__(self, transport: AbstractTransport, timeout: float = 0.5) -> None:
        self._transport = transport
        self._timeout = timeout         # per-request reply deadline
        self._rx = bytearray()          # partial-line carry between reads
        self._lock = threading.Lock()

    def request(self, key: str, *args: object) -> list[str]:
        """Send $EAR,KEY[,args] and return the $RSP payload fields (the part
        after $RSP,KEY). Raises RuntimeError on $RSP,ERROR and TimeoutError
        if no matching reply arrives within the deadline."""

        # Force key to uppercase
        key = key.upper()

        # Lock to ensure single request at a time
        with self._lock:

            # Open transport if needed and drain stale data
            if not self._transport.is_open:
                self._transport.open()

            self._drain()

            # Compose and send the command line
            line = ",".join(["$EAR", key, *[str(a) for a in args]])
            self._transport.write(line.encode("ascii") + b"\r\n")

            # Wait for the response until the deadline
            deadline = time.monotonic() + self._timeout
            while time.monotonic() < deadline:
                for fields in self._read_lines():
                    if fields[0] != "$RSP" or len(fields) < 2:
                        continue
                    if fields[1] == key:
                        return fields[2:]
                    
                    # Errors name the offending key: $RSP,ERROR,KEY[,REASON]
                    # (bare $RSP,ERROR,... with a foreign key is stale -- skip)
                    if fields[1] == "ERROR" and len(fields) >= 3 and fields[2] == key:
                        raise RuntimeError(f"$EAR,{key} -> {','.join(fields[1:])}")
                    
            raise TimeoutError(f"no $RSP for $EAR,{key} within {self._timeout}s")

    def _drain(self) -> None:
        """Discard stale bytes (e.g. the late reply of a timed-out request)
        so they can't satisfy this request. Costs one transport timeout when
        the line is idle -- hence the short CMD-port timeout."""
        del self._rx[:]
        while self._transport.read_available(max_size=4096):
            pass

    def _read_lines(self) -> list[list[str]]:
        """One transport gulp -> complete lines, split on commas. Partial
        trailing line stays in self._rx for the next call."""

        # Read Lines from transport and return list
        data = self._transport.read_available(max_size=4096)
        if data:
            self._rx.extend(data)
        lines: list[list[str]] = []
        while (i := self._rx.find(b"\n")) >= 0:
            raw = bytes(self._rx[:i])
            del self._rx[:i + 1]
            text = raw.decode("ascii", errors="replace").strip()
            if text:
                lines.append(text.split(","))
        return lines

    def ack(self) -> None:
        """Simple live check"""
        self.request("ACK")

    def version(self) -> str:
        """Firmware Version String"""
        return ",".join(self.request("VER"))

    def device_time(self) -> str:
        """Device RTC as YYYY-MM-DD_HH-MM-SS."""
        return self.request("TIME")[0]

    def status(self) -> int:
        """Recorder state enum (firmware recStatus)."""
        return int(self.request("STATUS")[0])

    def channels(self) -> int:
        """Number of ADC channels."""
        return int(self.request("CH")[0])

    def storage_kib(self) -> int:
        """Free space on the SD card in KiB."""
        return int(self.request("STORAGE")[0])

    @staticmethod
    def _onoff(on: bool) -> str:
        return "ON" if on else "OFF"

    def stream(self, on: bool | None = None) -> bool:
        """USB stream on/off (device boots ON)."""
        args = () if on is None else (self._onoff(on),)
        return self.request("STREAM", *args)[0] == "ON"

    def record(self, on: bool | None = None) -> bool:
        """SD .wav recording on/off, independent of the stream. Always records
        at full rate (unaffected by DECIM/FILT). Redundant ON/OFF raises
        (firmware ALREADY_RUNNING / NOT_RUNNING)."""
        args = () if on is None else (self._onoff(on),)
        return self.request("RECORD", *args)[0] == "ON"

    def freq(self, hz: int | None = None) -> int:
        """Sample rate in Hz. 12 kHz..500 kHz, must divide 12 MHz exactly;
        rejected while recording."""
        args = () if hz is None else (hz,)
        return int(self.request("FREQ", *args)[0])

    def mode(self, mode: str | None = None) -> str:
        """Stream mode: TS | FFT."""
        args = () if mode is None else (mode.upper(),)
        return self.request("MODE", *args)[0]

    def nfft(self, n: int | None = None) -> int:
        """FFT size, pow2 128..4096. Setting NFFT also sets WS=N."""
        args = () if n is None else (n,)
        return int(self.request("NFFT", *args)[0])

    def ws(self, n: int | None = None) -> int:
        """Window size 1..NFFT; set AFTER nfft() to zero-pad."""
        args = () if n is None else (n,)
        return int(self.request("WS", *args)[0])

    def window(self, name: str | None = None) -> str:
        """Window: RECT|HAMMING|HANN|BLACKMAN|BLACKMAN_HARRIS|FLATTOP."""
        args = () if name is None else (name.upper(),)
        return self.request("WIN", *args)[0]

    def overlap(self, pct: int | None = None) -> int:
        """Window overlap percent: 0 | 25 | 50."""
        args = () if pct is None else (pct,)
        return int(self.request("OVL", *args)[0])

    def decim(self, m: int | None = None) -> int:
        """Stream decimation M, pow2 1..64 (TS and FFT): effective stream rate
        = freq/M. SD recording is unaffected and always runs at full rate."""
        args = () if m is None else (m,)
        return int(self.request("DECIM", *args)[0])

    def filt(self, on: bool | None = None) -> bool:
        """DECIM anti-alias FIR (cutoff 0.45*fs/M), active only when M > 1.
        Enabled by default."""
        args = () if on is None else (self._onoff(on),)
        return self.request("FILT", *args)[0] == "ON"

    def scale(self, scale: str | None = None) -> str:
        """FFT scale: LIN | DB."""
        args = () if scale is None else (scale.upper(),)
        return self.request("SCALE", *args)[0]

    def cfg(self) -> dict[str, int | float | str]:
        """Full stream config as a dict: the read-only $EAR,CFG dump
        (MODE/NFFT/WS/WIN/OVL/DECIM/SCALE) plus FREQ in Hz, numbers
        parsed."""
        fields = self.request("CFG")
        out: dict[str, int | float | str] = {}
        for k, v in zip(fields[::2], fields[1::2]):
            try:
                out[k] = int(v)
            except ValueError:
                try:
                    out[k] = float(v)
                except ValueError:
                    out[k] = v
        out["FREQ"] = self.freq()
        return out

    def apply(self, config: StreamConfig) -> StreamConfig:
        """Apply a StreamConfig (its non-None fields only) in the safe
        order, and return the re-read device config as ground truth --
        so the result can be saved and passed back in later. NFFT before
        WS is the one hard ordering rule (NFFT clobbers WS)."""
        if config.freq is not None:
            self.freq(config.freq)
        if config.mode is not None:
            self.mode(config.mode)
        if config.nfft is not None:
            self.nfft(config.nfft)
        if config.ws is not None:
            self.ws(config.ws)
        if config.win is not None:
            self.window(config.win)
        if config.ovl is not None:
            self.overlap(config.ovl)
        if config.decim is not None:
            self.decim(config.decim)
        if config.filt is not None:
            self.filt(config.filt)
        if config.scale is not None:
            self.scale(config.scale)
        return StreamConfig.from_cfg(self.cfg())

    def reset(self) -> None:
        """$EAR,RESET: MCU software reset 
        NOTE: This will kill the COM ports!"""
        with self._lock:
            if not self._transport.is_open:
                self._transport.open()
            self._drain()
            self._transport.write(b"$EAR,RESET\r\n")
            try:
                self._read_lines()
            except Exception:
                pass


if __name__ == "__main__":

    # Quick test with EAR Device Command Port Only
    from dbv_edge.transport.usb_serial import SerialTransport

    # Open the Serial port and pass to ControlClient
    t = SerialTransport(port="COM14", timeout=0.05)
    t.open()
    c = ControlClient(t)

    # ACK device and request settings one by one
    c.ack()
    print("ACK ok")
    print("VER:    ", c.version())
    print("TIME:   ", c.device_time())
    print("STATUS: ", c.status())
    print("CH:     ", c.channels())
    print("STORAGE:", c.storage_kib(), "KiB free")
    print("STREAM: ", c.stream())
    print("CFG:    ", c.cfg())

    # Create a stream config and apply it
    cfg = StreamConfig(mode="FFT",
                               nfft=2048,
                               win="HANN",
                               ovl=50,
                               scale="DB")
    
    print("\napply FFT...")
    print(c.apply(cfg))

    print("\napply defaults...")
    print(c.apply(StreamConfig(freq=125_000,
                               mode="TS",
                               nfft=1024,
                               win="HAMMING",
                               ovl=0,
                               decim=1,
                               scale="LIN")))

    t.close()
