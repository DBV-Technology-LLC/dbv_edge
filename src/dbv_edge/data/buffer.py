# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" buffer.py

Mailbox between two threads: the DataStream reader thread put()s finished
frames in, the application thread get()s them out. Bounded: when full the
OLDEST frame is evicted (slow consumer lags gracefully, never stalls the
reader).

Notes:
- No thread lives here. threading.Condition = lock + doorbell: the lock keeps
  the two threads from touching the deque at the same instant; the doorbell
  lets an empty get() sleep until put() delivers (no polling).
- All shared state (deque / dropped / closed) is only touched under the lock.
- close() wakes any blocked get(); queued frames remain readable until drained.

CTV:
- https://docs.python.org/3/library/threading.html#condition-objects
- the thread pauses execution waiting for the condition then gets exclusive access to the shared state (deque / dropped / closed)
- this effectively implements a standard queue but with no blocking on put() , drops oldest, and has drop stats

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-21

"""

import threading
from collections import deque

from dbv_edge.data import frames

# A frame can be either a TimeSeriesFrame or an FFTFrame
Frame = frames.TimeSeriesFrame | frames.FFTFrame

class FrameBuffer:
    """Bounded drop-oldest queue of frames with blocking get()."""

    def __init__(self, maxlen: int = 256) -> None:
        self._maxlen = maxlen
        # No deque(maxlen=...): that evicts silently -- we evict by hand so
        # drops are counted.
        self._q: deque[Frame] = deque()
        self._cond = threading.Condition()
        self._closed = False
        self.dropped = 0    # evictions due to slow consumer

    def put(self, frame: Frame) -> bool:
        """Producer side. Append a frame, evicting the oldest if full.
        Returns True if an eviction happened. Ignored after close()."""
        with self._cond:
            if self._closed:
                return False
            
            # Check if we need to evict the oldest frame (queue full)           
            evicted = len(self._q) >= self._maxlen

            if evicted:
                self._q.popleft()
                self.dropped += 1

            # Append the new frame and notify any waiting consumer
            self._q.append(frame)
            self._cond.notify()
            return evicted

    def get(self, timeout: float | None = None) -> Frame | None:
        """Consumer side. Block until a frame arrives or the buffer closes.
        Returns None on timeout, or when closed and drained."""
        with self._cond:
            self._cond.wait_for(lambda: self._q or self._closed, timeout)
            return self._q.popleft() if self._q else None

    def close(self) -> None:
        """Stop accepting frames and wake any blocked get(). Idempotent."""
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    @property
    def closed(self) -> bool:
        with self._cond:
            return self._closed

    def __len__(self) -> int:
        """Frames currently queued (snapshot)."""
        with self._cond:
            return len(self._q)


if __name__ == "__main__":

    import time
    import numpy as np

    def make_frame(pid: int) -> Frame:
        return frames.TimeSeriesFrame(channel=1, bits_per_sample=16,
                                      frequency=125_000, packet_id=pid,
                                      data=np.array([pid], dtype=np.int16))

    # --- 1. FIFO order ---
    fb = FrameBuffer()
    fb.put(make_frame(1))
    fb.put(make_frame(2))
    assert fb.get().packet_id == 1
    assert fb.get().packet_id == 2
    print("1. fifo ok")

    # --- 2. drop-oldest at maxlen ---
    fb = FrameBuffer(maxlen=2)
    assert fb.put(make_frame(1)) is False
    assert fb.put(make_frame(2)) is False
    assert fb.put(make_frame(3)) is True         # evicts 1
    assert fb.dropped == 1
    assert fb.get().packet_id == 2               # oldest survivor
    print("2. drop-oldest ok")

    # --- 3. empty get times out with None ---
    fb = FrameBuffer()
    t0 = time.monotonic()
    assert fb.get(timeout=0.1) is None
    assert time.monotonic() - t0 >= 0.1
    print("3. timeout ok")

    # --- 4. close: drains remaining, then None; put ignored ---
    fb = FrameBuffer()
    fb.put(make_frame(1))
    fb.close()
    assert fb.put(make_frame(2)) is False        # ignored after close
    assert fb.get().packet_id == 1               # queued frame still readable
    assert fb.get(timeout=0.1) is None           # drained -> None, no wait
    print("4. close ok")

    # --- 5. doorbell: blocked get() woken by put() from another thread ---
    fb = FrameBuffer()
    threading.Thread(target=lambda: (time.sleep(0.1), fb.put(make_frame(42)))).start()
    t0 = time.monotonic()
    f = fb.get(timeout=2.0)                      # sleeps until the put
    assert f.packet_id == 42
    assert 0.1 <= time.monotonic() - t0 < 1.0
    print("5. cross-thread wake ok")

    print("\nbuffer: all checks passed")
