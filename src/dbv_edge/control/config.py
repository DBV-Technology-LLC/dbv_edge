# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" config.py

StreamConfig: the device stream settings as one immutable, validated object.
- Fields left as None are not applied. 
- apply()/configure() accept and return StreamConfig

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-24

"""

from dataclasses import dataclass, fields

MODES = ("TS", "FFT")
WINDOWS = ("RECT", "HAMMING", "HANN", "BLACKMAN", "BLACKMAN_HARRIS", "FLATTOP")
OVERLAPS = (0, 25, 50)
SCALES = ("LIN", "DB")
NFFTS = (128, 256, 512, 1024, 2048, 4096)
DECIMS = (1, 2, 4, 8, 16, 32, 64)


@dataclass(frozen=True, slots=True)
class StreamConfig:
    """Any subset of the device stream settings (None = leave as-is)."""
    freq: int | None = None         # sample rate, Hz (12 kHz .. 500 kHz)
    mode: str | None = None         # TS | FFT
    nfft: int | None = None         # FFT size (device also sets ws=nfft)
    ws: int | None = None           # window size, 1..nfft (< nfft zero-pads)
    win: str | None = None          # window type
    ovl: int | None = None          # overlap percent
    decim: int | None = None        # stream decimation M (TS and FFT): rate = freq/M
    filt: bool | None = None        # DECIM anti-alias FIR (0.45*fs/M), on by default
    scale: str | None = None        # LIN | DB

    @staticmethod
    def _check(name: str, value, allowed) -> None:
        if value is not None and value not in allowed:
            raise ValueError(f"{name}={value!r}: expected one of {allowed}")

    def __post_init__(self) -> None:
        for name in ("mode", "win", "scale"):
            v = getattr(self, name)
            if v is not None:
                object.__setattr__(self, name, v.upper())

        self._check("mode", self.mode, MODES)
        self._check("win", self.win, WINDOWS)
        self._check("ovl", self.ovl, OVERLAPS)
        self._check("scale", self.scale, SCALES)
        self._check("nfft", self.nfft, NFFTS)
        self._check("decim", self.decim, DECIMS)

        if self.filt is not None and not isinstance(self.filt, bool):
            raise ValueError(f"filt={self.filt!r}: expected True or False")
        
        if self.ws is not None:
            if self.ws < 1 or (self.nfft is not None and self.ws > self.nfft):
                raise ValueError(f"ws={self.ws}: expected 1..nfft")

    def to_kwargs(self) -> dict:
        """The non-None fields as a kwargs dict."""
        return {f.name: v for f in fields(self)
                if (v := getattr(self, f.name)) is not None}

    @classmethod
    def from_cfg(cls, cfg: dict) -> "StreamConfig":
        """Build from a cfg() dict (UPPERCASE keys); unknown keys ignored."""
        filt = cfg.get("FILT")
        if isinstance(filt, str):
            filt = filt.upper() == "ON"
        return cls(freq=cfg.get("FREQ"), mode=cfg.get("MODE"),
                   nfft=cfg.get("NFFT"), ws=cfg.get("WS"),
                   win=cfg.get("WIN"), ovl=cfg.get("OVL"),
                   decim=cfg.get("DECIM"), filt=filt,
                   scale=cfg.get("SCALE"))


if __name__ == "__main__":

    # Quick check for config creation/conversion/errors

    # Check StreamConfig creation
    c = StreamConfig(mode="fft", nfft=2048, win="hann")
    assert c.mode == "FFT" and c.win == "HANN"
    assert c.to_kwargs() == {"mode": "FFT", "nfft": 2048, "win": "HANN"}

    # Create a StreamConfig from a dict and back
    d = {"MODE": "TS", "NFFT": 1024, "WS": 1024, "WIN": "HAMMING",
            "OVL": 0, "DECIM": 1, "SCALE": "LIN", "FREQ": 125_000}
    
    c = StreamConfig.from_cfg(d)
    assert c.freq == 125_000 and c.ws == 1024
    assert StreamConfig(**c.to_kwargs()) == c

    # Check invalid values raise ValueError for list of invalid dicts
    for bad in (dict(mode="XX"), dict(win="HAN"), dict(ovl=30),
                dict(scale="LOG"), dict(nfft=1000), dict(decim=3),
                dict(filt="ON"), dict(nfft=1024, ws=2048), dict(ws=0)):
        try:
            StreamConfig(**bad)
            raise AssertionError(f"{bad} should have raised")
        except ValueError:
            #print(f"Value Error! {bad}")
            pass

    print("pass")
