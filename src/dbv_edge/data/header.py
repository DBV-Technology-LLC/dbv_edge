# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" header.py

This module defines the TS and FFT packet header format over the COM stream.

The TS/FFT packet consists of a header followed by a payload. A packet can contain either
Time Series data or pre-calculated FFT coefficients depending on the EAR configuration.

TS/FFT packet == [header][payload]

[header]
- start (2 bytes) = 0x7e7e
- header_options (1 byte)
- packet_id (2 bytes)
- payload_len (2 bytes)
- ch (1 byte)
- bitsPerSample (1 byte)
- freq (4 bytes)
- fft_size (1 byte)
- decim (1 byte)
- win (1 byte)
- ovl (1 byte)
- crc (1 byte)          <-- CRC-8/SMBUS over every header byte before this field
- stop (2 bytes) = 0x4040

[header_options]
- packet_type (2 bit)
- fft_log_scale (1 bit)
- timing_info (1 bit)
- gps_info (1 bit)
- filtered (1 bit)       <-- DECIM anti-alias FIR (0.45*fs/M) was applied (FILT on, M > 1)
- rsvd (2 bits)

[payload]
- uint16_t * len (FFT)      <-- unsigned FFT coefficient magnitudes
- int16_t * len (TS)        <-- signed 2's complement ADC samples

Notes: 
- The data is little endian packed (use '<' in struct format strings) 
- @dataclass is defined as frozen  to make instances immutable
- @dataclass uses slots to reduce memory footprint and improve attribute access speed
- @properties are computed as readable fields
- The `from_bytes` class method allows creating a `PacketHeader` instance from a bytes object representing the header.
- The maximum payload size is defined as MAX_PAYLOAD_LEN = 16384 BYTES
- The header options are bit fields. See bit masks / class methods for extracting individual fields.
- freq is the exact sample rate in Hz (u32)
- fft_size is in powers of 2. fft_n is converted to the actual FFT length (2^fft_size)
- win is the firmware window enum (0=RECT..5=FLATTOP), ovl the overlap percent
- decim is the stream decimation factor M (1 = none; TS and FFT), effective rate = freq/M

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-20

"""

from dataclasses import dataclass
from enum import IntEnum
import struct

HEADER_FMT = "<HBHHBBIBBBBBH"
HEADER_LEN = struct.calcsize(HEADER_FMT)
CRC_OFFSET = HEADER_LEN - 3     # crc covers offsets 0..CRC_OFFSET-1 (crc + stop excluded)

START_BYTES = b"\x7e\x7e"
STOP_BYTES = b"\x40\x40"
START_MARKER = 0x7e7e
STOP_MARKER = 0x4040

MAX_PAYLOAD_LEN = 16384

OPT_TYPE_MASK = 0x03
OPT_FFT_LOG = 1 << 2
OPT_TIMING = 1 << 3
OPT_GPS = 1 << 4
OPT_FILTERED = 1 << 5
OPT_RSVD = 0xC0

class PacketType (IntEnum):
    TIMESERIES = 0
    FFT = 1


# CRC-8/SMBUS: poly 0x07, init 0x00, MSB-first, no reflection, no final XOR.
# Matches firmware pkt_header_crc8(); check("123456789") = 0xF4.
def _crc8_table() -> bytes:
    table = bytearray(256)
    for byte in range(256):
        crc = byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
        table[byte] = crc
    return bytes(table)

_CRC8_TABLE = _crc8_table()

def crc8(data: bytes | bytearray) -> int:
    crc = 0x00
    for b in data:
        crc = _CRC8_TABLE[crc ^ b]
    return crc

# Data class for the packet header
@dataclass(frozen=True, slots=True)
class PacketHeader:
    start: int
    header_options: int
    packet_id: int
    payload_len: int
    ch: int
    bitsPerSample: int
    freq: int
    fft_size: int
    decim: int
    win: int
    ovl: int
    crc: int
    stop: int

    @classmethod
    def from_bytes(cls, data: bytes) -> "PacketHeader":
        unpacked = struct.unpack_from(HEADER_FMT, data)
        return cls(*unpacked)

    @property
    def plausible(self) -> bool:
        return (self.start == START_MARKER
                and self.stop == STOP_MARKER
                and self.payload_len <= MAX_PAYLOAD_LEN)
    @property
    def packet_type(self) -> int:
        return self.header_options & OPT_TYPE_MASK

    @property
    def fft_log_scale(self) -> bool:
        return bool(self.header_options & OPT_FFT_LOG)

    @property
    def timing_info(self) -> bool:
        return bool(self.header_options & OPT_TIMING)

    @property
    def gps_info(self) -> bool:
        return bool(self.header_options & OPT_GPS)

    @property
    def filtered(self) -> bool:
        return bool(self.header_options & OPT_FILTERED)

    @property
    def rsvd_bits(self) -> int:
        return (self.header_options & OPT_RSVD) >> 6

    @property
    def sample_rate(self) -> int:
        return self.freq

    @property
    def fft_n(self) -> int:
        return 1 << self.fft_size
    
# 5. Main Code Block (Idiomatic Python execution block)
if __name__ == "__main__":

    print("Creating and verifying TS/FFT packet header and payload")
    print(f"Header format: {HEADER_FMT}, Header length: {HEADER_LEN}")

    # CRC-8/SMBUS check value
    assert crc8(b"123456789") == 0xF4

    print(f"Start bytes: {START_BYTES}, Stop bytes: {STOP_BYTES}")
    print(f"Start marker: {START_MARKER}, Stop marker: {STOP_MARKER}")

    # pack an example struct
    example_header = struct.pack(
        HEADER_FMT,
        0x7e7e,  # start
        0x01,    # header_options (example)
        0x1234,  # packet_id
        0x0010,  # payload_len
        0x01,    # ch
        0x10,    # bitsPerSample
        125_000, # freq (Hz)
        0x08,    # fft_size
        0x08,    # decim
        0x02,    # win
        0x00,    # ovl
        0x00,    # crc
        0x4040   # stop
    )
    print(example_header)

    # unpack to verify
    unpacked_header = struct.unpack(HEADER_FMT, example_header)
    print(unpacked_header)  

    assert(unpacked_header[0] == START_MARKER)
    assert(unpacked_header[-1] == STOP_MARKER)  

    # pack a payload
    payload = (100, 200, 300, 400)
    example_payload = struct.pack("<4H", *payload)
    print(example_payload)

    # unpack to verify
    unpacked_payload = struct.unpack("<4H", example_payload)
    print(unpacked_payload)

    assert(payload == unpacked_payload)

    # create a PacketHeader instance from bytes
    header_instance = PacketHeader.from_bytes(example_header)
    print(header_instance)

    # verify the header instance fields
    assert(header_instance.start == START_MARKER)
    assert(header_instance.header_options == 0x01)
    assert(header_instance.packet_id == 0x1234)
    assert(header_instance.payload_len == 0x0010)
    assert(header_instance.ch == 0x01)
    assert(header_instance.bitsPerSample == 0x10)
    assert(header_instance.freq == 125_000)
    assert(header_instance.fft_size == 0x08)
    assert(header_instance.decim == 0x08)
    assert(header_instance.win == 0x02)
    assert(header_instance.ovl == 0x00)
    assert(header_instance.crc == 0x00)
    assert(header_instance.stop == STOP_MARKER)

    print("\n@property / bit fields....")
    print(header_instance.packet_type)
    print(header_instance.fft_log_scale)
    print(header_instance.timing_info)
    print(header_instance.gps_info)
    print(header_instance.filtered)
    print(header_instance.rsvd_bits)