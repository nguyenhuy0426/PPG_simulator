"""Stalls of the real-time threads under the Pi 4 GUI (2026-11-15).

With the GUI on Classic, RX left holes over 50 ms and the engine counted "Lost" samples; headless it did not.
Three causes were measured on the Pi (docs/hardware-validation/2026-11-15-gil-stalls):

* the 200 Hz DAC ticker repaid a stall for 20 ms, the 100 Hz generator for 40 ms, so every 20-40 ms stall grew
  the ring until it overflowed;
* a 5 ms GIL switch interval made every I2C syscall return of the RX and DAC threads wait up to 5 ms;
* full GC passes over the GUI's objects held the GIL 47-86 ms.

These tests pin the host-checkable parts. They do not show the Pi timing itself.
"""

import gc
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import MODEL_TICK_US_PPG  # noqa: E402
from core import interpreter_tuning  # noqa: E402
from core.signal_engine import CATCH_UP_S, ticker_for  # noqa: E402

PI_DAC_HZ = 200
GEN_PERIOD_S = MODEL_TICK_US_PPG / 1_000_000.0


def ring_growth(stall_s, dac_hz=PI_DAC_HZ, every_s=0.5, duration_s=60.0, step_s=0.001):
    """Samples produced minus samples consumed when both engine loops miss the same `stall_s` every `every_s`.

    Each loop polls its ticker every `step_s` outside the stalls, as _generation_loop and _dac_loop do; the
    generator writes `dac_hz / 100` samples per model tick (config.UPSAMPLE_RATIO_PPG)."""
    upsample = round(dac_hz * GEN_PERIOD_S)
    gen, dac = ticker_for(GEN_PERIOD_S, 0.0), ticker_for(1.0 / dac_hz, 0.0)
    produced = consumed = 0
    for i in range(1, round(duration_s / step_s)):
        now = i * step_s
        if (now % every_s) < stall_s:
            continue
        produced += upsample * gen.due(now)
        consumed += dac.due(now)
    return produced - consumed


def test_stall_inside_the_catch_up_window_does_not_grow_the_ring():
    """120 stalls of 30 ms in 60 s. Before the fix the DAC dropped 2 samples per stall: ring +240."""
    assert abs(ring_growth(0.030)) <= 2


def test_dac_and_generator_repay_a_stall_for_the_same_time():
    for hz in (100, 200, 500, 1000):
        dac = ticker_for(1.0 / hz, 0.0)
        gen = ticker_for(GEN_PERIOD_S, 0.0)
        assert dac._limit / hz == gen._limit * GEN_PERIOD_S == CATCH_UP_S


def test_gil_switch_interval_is_shortened_for_the_io_threads():
    before = sys.getswitchinterval()
    try:
        interpreter_tuning.tune_gil_for_io_threads()
        assert sys.getswitchinterval() == interpreter_tuning.GIL_SWITCH_INTERVAL_S
        assert sys.getswitchinterval() < 0.005
    finally:
        sys.setswitchinterval(before)


def test_startup_objects_are_left_out_of_later_collections():
    class Widget:
        pass

    built_at_startup = Widget()
    try:
        interpreter_tuning.freeze_startup_objects()
        assert gc.get_freeze_count() > 0
        assert not any(obj is built_at_startup for obj in gc.get_objects())
    finally:
        gc.unfreeze()
