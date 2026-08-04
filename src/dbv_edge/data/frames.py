# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" frames.py

This code convertes the payload from bytes to structured data for Time Series (TS) or FFT frames.

The two dataclasses define either the Time Series ADC data or the FFT coefficient magnitudes.
The channels / bits per sample / freq are combined with the data to fully describe the frame.

Data Format: 

Time Series
- int16_t linear code = -32768 / 32767

FFT Coefficients
- uint16_t linear code = 1 / 65535
- uint16_t db code = -dBFS x 100

Notes: 
- the reference to the data array is immutable but the data itself can be changed
- dBFS (decibels relative to full scale) = 20 * log10(signal / full_scale)
- log scale 0 dBFS = full scale, -infinity dBFS = 0
- Linear: 1 ---> 1/65535
- dB: 0dB ----> neg inf (will be capped -96.33dB)
- nyquist bin (fs/2) bin dropped (not included in FFT data)

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-20

"""

from enum import Enum, IntEnum
from dataclasses import dataclass
import sys

import numpy as np
import numpy.typing as npt

VOLTS_PER_LSB = 4.096 / 32768   # Conversion factor from ADC LSB to volts. Pre-Amp specific

# Enumeration for scale types (Linear or Decibel) for FFT dataclass
class Scale(str, Enum):
    LIN = "LIN"
    DB = "DB"

# Firmware window-type enum (header.win)
class Window(IntEnum):
    RECT = 0
    HAMMING = 1
    HANN = 2
    BLACKMAN = 3
    BLACKMAN_HARRIS = 4
    FLATTOP = 5

@dataclass (frozen=True,slots=True)
class TimeSeriesFrame:
    channel: int
    bits_per_sample: int
    frequency: int
    packet_id: int
    data: npt.NDArray[np.int16]
    decim: int = 1              # stream decimation M: samples are decim/frequency apart
    filtered: bool = False      # anti-alias FIR (0.45*fs/M) was applied before decimation

    @property
    def volts(self) -> np.ndarray:
        """Convert the ADC data to volts using the VOLTS_PER_LSB conversion factor."""
        return self.data * VOLTS_PER_LSB

    @property
    def n_samples(self) -> int:
        """Return the number of samples in the data array."""
        return self.data.size

    @property
    def sample_rate(self) -> float:
        """Effective sample rate of the data in Hz (frequency / decim)."""
        return self.frequency / self.decim

    @property
    def duration(self) -> float:
        """Return the duration of the time series in seconds."""
        return self.n_samples / self.sample_rate


@dataclass (frozen=True,slots=True)
class FFTFrame:
    channel: int
    bits_per_sample: int
    frequency: int
    scale: Scale
    fft_size: int
    packet_id: int
    data: npt.NDArray[np.uint16]
    win: Window = Window.RECT
    ovl: int = 0                # window overlap percent (0/25/50)
    decim: int = 1              # stream decimation M: FFT input is the decimated stream
    filtered: bool = False      # anti-alias FIR (0.45*fs/M) was applied before decimation

    @property
    def n_bins(self) -> int:
        """Return the number of FFT bins in the data array."""
        return self.data.size

    @property
    def sample_rate(self) -> float:
        """Effective sample rate of the samples behind this FFT (frequency / decim)."""
        return self.frequency / self.decim

    @property
    def bin_hz(self) -> float:
        """Return the frequency resolution (Hz per bin): bins span 0..fs/(2*decim)."""
        return self.sample_rate / self.fft_size

    def freqs(self) -> np.ndarray:
        """Return the array ofcenter freq (Hz) of each bin: k * fs/N. Nyquist not incl"""
        return np.arange(self.n_bins) * self.bin_hz
    
    def dbfs(self) -> np.ndarray:
        """ Return the dbFS data. if scale is already DB convert from micro coding. else compute from linear magnitude ratio. """
        if self.scale is Scale.DB:
            return self.data / -100.0
        return 20.0 * np.log10(np.maximum(self.data, 1) / 65535.0)
    
    def magnitude_ratio(self) -> np.ndarray:
        """Return the magnitude ratio for the FFT data. If TS just normalize, FFT compute linear magnitude ratio from the data."""
        if self.scale is Scale.LIN:
            return self.data / 65535.0
        return 10.0 ** (self.dbfs() / 20.0)

if __name__ == "__main__":

    # ------------------------- TS -------------------------------- #

    # Create a TS frame of 1 sec @ 12kHz
    ts_data = np.linspace(-32768, 32767, 12000, dtype=np.int16)
    frame = TimeSeriesFrame(
        channel=1,
        bits_per_sample=16,
        frequency=12e3,
        packet_id=1,
        data = ts_data
    )

    print(frame)

    assert(frame.channel == 1)
    assert(frame.bits_per_sample == 16)
    assert(frame.frequency == 12e3)


    # Convert TimeSeriesFrame data to volts
    print("TimeSeriesFrame data in volts:", frame.volts)
    print("TimeSeriesFrame number of samples:", frame.n_samples)
    print("TimeSeriesFrame duration (s):", frame.duration)

    assert(frame.volts is not None)
    assert(frame.n_samples == 12000)
    assert(frame.duration == 1.0)


    # ------------------------- FFT -------------------------------- #

    # Create an FFT frame of 1024 fft_size with ndarray length 1024 linspace
    fft_data = np.linspace(0, 65535, 512, dtype=np.uint16)
    fft_frame = FFTFrame(
        channel=1,
        bits_per_sample=16,
        frequency=12e3,
        scale=Scale.LIN,
        fft_size=1024,
        packet_id=1,
        data=fft_data
    )

    print(fft_frame)

    assert(fft_frame.channel == 1)
    assert(fft_frame.bits_per_sample == 16)
    assert(fft_frame.frequency == 12e3)
    assert(fft_frame.fft_size == 1024)
    assert(fft_frame.data.size == 512)

    # properties
    print(fft_frame.n_bins)
    #print(fft_frame.bin_hz)

    assert(fft_frame.n_bins == 512)
    assert(fft_frame.bin_hz == 12e3 / 1024)

    # class methods
    #print(fft_frame.freqs())
    #print(fft_frame.dbfs())
    #print(fft_frame.magnitude_ratio())

    #sys.exit()
