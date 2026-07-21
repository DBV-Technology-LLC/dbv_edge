# SPDX-License-Identifier: LGPL-3.0-or-later
""" test_smoke.py

v0.0.1 smoke tests: public API imports resolve, and FrameBuffer behaves
(FIFO, drop-oldest, timeout, close semantics, cross-thread wake).
Hardware-free; the full parser/stream suite is planned for v0.0.2.

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-21

"""

import threading
import time

import numpy as np

import dbv_edge
from dbv_edge import FrameBuffer
from dbv_edge.data import frames


def make_frame(pid: int) -> frames.TimeSeriesFrame:
    return frames.TimeSeriesFrame(channel=1, bits_per_sample=16,
                                  frequency=125_000, packet_id=pid,
                                  data=np.array([pid], dtype=np.int16))


def test_public_api_exports():
    for name in dbv_edge.__all__:
        assert getattr(dbv_edge, name, None) is not None, name
    assert dbv_edge.__version__


def test_fifo_order():
    fb = FrameBuffer()
    fb.put(make_frame(1))
    fb.put(make_frame(2))
    assert fb.get().packet_id == 1
    assert fb.get().packet_id == 2


def test_drop_oldest_at_maxlen():
    fb = FrameBuffer(maxlen=2)
    assert fb.put(make_frame(1)) is False
    assert fb.put(make_frame(2)) is False
    assert fb.put(make_frame(3)) is True         # evicts 1
    assert fb.dropped == 1
    assert fb.get().packet_id == 2               # oldest survivor


def test_empty_get_times_out_with_none():
    fb = FrameBuffer()
    t0 = time.monotonic()
    assert fb.get(timeout=0.1) is None
    assert time.monotonic() - t0 >= 0.1


def test_close_drains_then_none_and_ignores_put():
    fb = FrameBuffer()
    fb.put(make_frame(1))
    fb.close()
    assert fb.put(make_frame(2)) is False        # ignored after close
    assert fb.get().packet_id == 1               # queued frame still readable
    assert fb.get(timeout=0.1) is None           # drained -> None, no wait


def test_blocked_get_woken_by_cross_thread_put():
    fb = FrameBuffer()
    threading.Thread(target=lambda: (time.sleep(0.1), fb.put(make_frame(42)))).start()
    t0 = time.monotonic()
    f = fb.get(timeout=2.0)                      # sleeps until the put
    assert f.packet_id == 42
    assert 0.1 <= time.monotonic() - t0 < 1.0
