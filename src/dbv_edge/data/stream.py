# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" stream.py

DataStream: owns THE reader thread. It runs the pull loop (transport ->
parser -> frames), tracks stream health, and delivers finished frames into a
FrameBuffer (the mailbox) for the application thread to consume via frames().

Notes:
- The only file in the package that creates a threading.Thread.
- Composes, does not create: the transport is passed in already constructed
- Gap math is wrap-safe: packet_id is u16 and rolls 65535 -> 0.
- Stats vocabulary: gaps = device-side drops (packet_id jumps),
  resyncs = host wire trouble (false markers, lives in the parser),
  crc_errors = plausible headers failing CRC-8 (framing corruption, parser),
  frames_dropped = consumer fell behind (lives in the buffer).
- Counters are plain ints, no lock: single writer (reader thread); a stats
  snapshot may tear a few packets across fields, fine for stats.

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-21

"""

import threading
from collections.abc import Iterator
from dataclasses import dataclass

from dbv_edge.transport.base import AbstractTransport
from dbv_edge.data.buffer import FrameBuffer, Frame
from dbv_edge.data.codec import PacketParser, packet_to_frame
from dbv_edge.data import header


@dataclass(frozen=True, slots=True)
class StreamStats:
    """Point-in-time snapshot of stream health (immutable)."""
    packets: int = 0
    nbytes: int = 0
    gaps: int = 0               # packets the DEVICE dropped (packet_id jumps)
    resyncs: int = 0            # false sync markers the parser skipped past
    crc_errors: int = 0         # plausible headers that failed the CRC-8 check
    frames_dropped: int = 0     # frames evicted because the consumer lagged
    last_packet_id: int | None = None


class DataStream:
    """Background reader: pulls bytes off the transport, parses, and mails
    frames to the consumer. start() / stop() / frames() / .stats"""

    def __init__(self, transport: AbstractTransport, maxlen: int = 256) -> None:
        self._transport = transport
        self._parser = PacketParser()
        self._buffer = FrameBuffer(maxlen)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._packets = 0
        self._nbytes = 0
        self._gaps = 0
        self._last_id: int | None = None

    def start(self) -> None:
        """Open the transport if needed and launch the reader thread."""
        if not self._transport.is_open:
            self._transport.open()
        self._stop.clear()
        # daemon: a forgotten/crashed script still exits; the reader never
        # keeps the interpreter alive on its own.
        self._thread = threading.Thread(target=self._run,
                                        name="dbv-edge-stream", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the reader and close the mailbox (ends frames()).
        Does NOT close the transport -- the creator owns it. Idempotent."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None
        self._buffer.close()

    def _run(self) -> None:
        """Reader loop. Empty reads just come back after the transport
        timeout -- which is exactly how often the stop event is re-checked."""
        while not self._stop.is_set():
            # 8192-byte gulps ~= one TS packet (20 hdr + 8192 payload)
            data = self._transport.read_available(max_size=8192)
            for pkt in self._parser.feed(data):
                h = pkt.header
                self._packets += 1
                self._nbytes += header.HEADER_LEN + h.payload_len
                if self._last_id is not None:
                    self._gaps += (h.packet_id - ((self._last_id + 1) & 0xFFFF)) & 0xFFFF
                self._last_id = h.packet_id
                self._buffer.put(packet_to_frame(pkt))

    def frames(self, timeout: float = 0.5) -> Iterator[Frame]:
        """Yield frames as they arrive. Ends when the stream is stopped and
        the mailbox is drained. `for frame in stream.frames():` is the API."""
        while True:
            f = self._buffer.get(timeout)
            if f is not None:
                yield f
            elif self._buffer.closed:
                return
            # else: get() timed out, stream still alive -> keep waiting

    @property
    def stats(self) -> StreamStats:
        """Snapshot of the counters (reader keeps running)."""
        return StreamStats(packets=self._packets,
                           nbytes=self._nbytes,
                           gaps=self._gaps,
                           resyncs=self._parser.resyncs,
                           crc_errors=self._parser.crc_errors,
                           frames_dropped=self._buffer.dropped,
                           last_packet_id=self._last_id)


if __name__ == "__main__":

    # Stream test, stream must be enabled separately
    import time
    from dbv_edge.transport.usb_serial import SerialTransport

    t = SerialTransport(port="COM13", timeout=0.05)
    s = DataStream(t)
    s.start()
    print("Streaming (Ctrl+C to stop)...")

    t_win = time.monotonic()
    try:
        for frame in s.frames():
            now = time.monotonic()
            if now - t_win >= 1.0:
                st = s.stats
                print(f"{st.packets:6d} pkts  {st.nbytes / 1024:8.1f} kB  "
                      f"gaps={st.gaps}  resyncs={st.resyncs}  "
                      f"dropped={st.frames_dropped}")
                t_win = now
    except KeyboardInterrupt:
        pass
    finally:
        s.stop()
        t.close()
        print(f"\nfinal: {s.stats}")
