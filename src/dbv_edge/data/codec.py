# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" codec.py

This module receives a feed of data bytes and returns a list of raw packets parsed from the PacketHeader

Notes: 
- del self.buffer[:] ensures that buffer is cleared without creating a new bytearray object, preserving references to the original buffer.
- if a header fails it continues (back to top of loop) to check for another valid header in data
- breaks return out of the while loop due to not having enough bytes for a complete packet (either header or payload)

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-20

"""

from dataclasses import dataclass

import numpy as np

from dbv_edge.data import header
from dbv_edge.data import frames

@dataclass (frozen=True,slots=True)
class RawPacket:
    header: header.PacketHeader
    payload: bytes


class PacketParser:
    def __init__(self) -> None:
        """ Empty buffer to store incoming bytes"""
        self.buffer = bytearray()
        self.resyncs = 0     # false/garbage sync attempts (host-side wire trouble)
        self.crc_errors = 0  # plausible-looking headers that failed the CRC-8 check

    def feed(self, data: bytes) -> list[RawPacket]:
        """ Append data , parse out complete packet and keep remainder of data for further processing"""
        self.buffer.extend(data)
        packets: list[RawPacket] = []

        # Loop through data as long as possible packets can be extracted
        while True:
            # Search for the Start bytes (0x7e7e)
            start_index = self.buffer.find(header.START_BYTES)

            if start_index < 0:
                # Could not find the start marker discard all data except last byte (in case it's first byte of start marker)
                if len(self.buffer) > 1:
                    del self.buffer[:-1]
                break

            # Found the start marker, remove any preceding bytes
            if start_index > 0:
                del self.buffer[:start_index]

            # Not enough bytes for the header, wait for more data
            if len(self.buffer) < header.HEADER_LEN:
                break

            # Decode a header. plausible checks whether the header has the correct start/stop markers and payload length within limits
            pkt_header = header.PacketHeader.from_bytes(bytes(self.buffer[:header.HEADER_LEN]))
            if not pkt_header.plausible:
                # False marker: skip ONE byte and rescan
                del self.buffer[:1]
                self.resyncs += 1
                continue    # re-run loop

            # Markers/len look right but the header CRC doesn't: corrupt or
            # mid-frame false framing -- skip ONE byte and rescan
            if header.crc8(self.buffer[:header.CRC_OFFSET]) != pkt_header.crc:
                del self.buffer[:1]
                self.crc_errors += 1
                continue

            # Do we have the full payload?
            if len(self.buffer) < header.HEADER_LEN + pkt_header.payload_len:
                # Not enough bytes for the full payload, wait for more data
                break

            # Extract the payload and append the RawPacket to the list
            payload_end = header.HEADER_LEN + pkt_header.payload_len

            payload = bytes(self.buffer[header.HEADER_LEN:payload_end])
            packets.append(RawPacket(header=pkt_header, payload=payload))

            # Remove the processed packet from the buffer
            del self.buffer[:payload_end]

        return packets

# Helper to process our packet payload into it's correct frame
def packet_to_frame(packet: RawPacket) -> frames.TimeSeriesFrame | frames.FFTFrame:
    """ RawPacket -> typed frame. All wire-unit conversions happen HERE, once:
    fft_size log2 -> N, fft_log_scale bit -> Scale.

    .copy() is load-bearing: frombuffer returns a read-only VIEW over the
    payload bytes; the copy gives the frame its own writable memory."""
    hdr = packet.header

    if hdr.packet_type == header.PacketType.TIMESERIES:
        return frames.TimeSeriesFrame(
            channel=hdr.ch,
            bits_per_sample=hdr.bitsPerSample,
            frequency=hdr.sample_rate,
            packet_id=hdr.packet_id,
            data=np.frombuffer(packet.payload, dtype="<i2").copy(),
            decim=hdr.decim,
            filtered=hdr.filtered,
        )
    elif hdr.packet_type == header.PacketType.FFT:
        return frames.FFTFrame(
            channel=hdr.ch,
            bits_per_sample=hdr.bitsPerSample,
            frequency=hdr.sample_rate,
            scale=frames.Scale.DB if hdr.fft_log_scale else frames.Scale.LIN,
            fft_size=1 << hdr.fft_size,
            packet_id=hdr.packet_id,
            data=np.frombuffer(packet.payload, dtype="<u2").copy(),
            win=frames.Window(hdr.win),
            ovl=hdr.ovl,
            decim=hdr.decim,
            filtered=hdr.filtered,
        )
    else:
        raise ValueError(f"Unknown packet type: {hdr.packet_type}")
    
if __name__ == "__main__":

    import struct
    from dbv_edge.data.header import (HEADER_FMT, START_MARKER, STOP_MARKER,
                                      CRC_OFFSET, crc8)

    def make_packet(payload: bytes, options: int = 0x00, packet_id: int = 0,
                    freq_hz: int = 125_000, fft_size: int = 0, decim: int = 1,
                    win: int = 0, ovl: int = 0) -> bytes:
        """Golden packet builder: header (with correct payload_len + crc) + payload."""
        hdr = bytearray(struct.pack(HEADER_FMT, START_MARKER, options, packet_id,
                                    len(payload), 1, 16, freq_hz, fft_size, decim,
                                    win, ovl, 0, STOP_MARKER))
        hdr[CRC_OFFSET] = crc8(hdr[:CRC_OFFSET])
        return bytes(hdr) + payload

    ts_payload = struct.pack("<4h", -100, -1, 0, 100)

    # --- 1. clean TS packet + frame round-trip ---
    p = PacketParser()
    (pkt,) = p.feed(make_packet(ts_payload, packet_id=7))
    assert pkt.header.packet_id == 7
    assert pkt.payload == ts_payload
    frame = packet_to_frame(pkt)
    assert isinstance(frame, frames.TimeSeriesFrame)
    assert list(frame.data) == [-100, -1, 0, 100]
    assert frame.frequency == 125_000            # exact Hz off the wire
    print("1. clean TS packet ok")

    # --- 2. packet split across feeds (mid-header, then mid-payload) ---
    p = PacketParser()
    raw = make_packet(ts_payload, packet_id=8)
    assert p.feed(raw[:9]) == []                 # partial header: nothing yet
    assert p.feed(raw[9:20]) == []               # header done, partial payload
    (pkt,) = p.feed(raw[20:])                    # remainder -> completes
    assert pkt.header.packet_id == 8
    print("2. split feeds ok")

    # --- 3. junk before the marker ---
    p = PacketParser()
    (pkt,) = p.feed(b"\xde\xad\xbe\xef" + make_packet(ts_payload, packet_id=9))
    assert pkt.header.packet_id == 9
    assert p.resyncs == 0                        # junk without 0x7e7e is not a resync
    print("3. junk prefix ok")

    # --- 4. false 0x7e7e (implausible header) then a real packet ---
    p = PacketParser()
    false_start = b"\x7e\x7e" + b"\x00" * 20     # marker, but garbage stop/len behind it
    (pkt,) = p.feed(false_start + make_packet(ts_payload, packet_id=10))
    assert pkt.header.packet_id == 10
    assert p.resyncs >= 1                        # skipped through the false marker
    print(f"4. false marker resync ok (resyncs={p.resyncs})")

    # --- 5. back-to-back packets in one feed ---
    p = PacketParser()
    two = make_packet(ts_payload, packet_id=1) + make_packet(ts_payload, packet_id=2)
    pkts = p.feed(two)
    assert [q.header.packet_id for q in pkts] == [1, 2]
    assert len(p.buffer) == 0                    # fully consumed
    print("5. back-to-back ok")

    # --- 6. FFT packet: options bits + log2 N + DB scale decode ---
    p = PacketParser()
    fft_payload = struct.pack("<4H", 0, 6000, 9633, 65535)   # DB codes
    opts = 0x01 | 0x04 | 0x20                    # FFT, fft_log_scale=1, filtered=1
    (pkt,) = p.feed(make_packet(fft_payload, options=opts, packet_id=3,
                                fft_size=10, decim=4, win=2, ovl=50))
    frame = packet_to_frame(pkt)
    assert isinstance(frame, frames.FFTFrame)
    assert frame.scale is frames.Scale.DB
    assert frame.fft_size == 1024                # 1 << 10
    assert frame.win is frames.Window.HANN       # enum 2
    assert frame.ovl == 50
    assert frame.decim == 4
    assert frame.filtered is True
    assert frame.bin_hz == (125_000 / 4) / 1024  # bins span the DECIMATED rate
    assert list(frame.dbfs()) == [0.0, -60.0, -96.33, -655.35]
    print("6. FFT packet ok")

    # --- 7. decimated TS: config fields ride along, duration scales by M ---
    p = PacketParser()
    (pkt,) = p.feed(make_packet(ts_payload, packet_id=11, decim=8))
    frame = packet_to_frame(pkt)
    assert frame.decim == 8
    assert frame.filtered is False
    assert frame.sample_rate == 125_000 / 8
    assert frame.duration == 4 / (125_000 / 8)   # 4 samples at the effective rate
    print("7. decimated TS ok")

    # --- 8. corrupt header byte: plausible markers but bad CRC -> rejected ---
    p = PacketParser()
    bad = bytearray(make_packet(ts_payload, packet_id=12))
    bad[8] ^= 0xFF                               # flip freq bits; start/stop/len intact
    pkts = p.feed(bytes(bad) + make_packet(ts_payload, packet_id=13))
    assert [q.header.packet_id for q in pkts] == [13]
    assert p.crc_errors >= 1
    print(f"8. corrupt header rejected ok (crc_errors={p.crc_errors})")

    print("\ncodec: all checks passed")

