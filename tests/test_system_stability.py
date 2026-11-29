"""Whole-system stability without hardware: remote command -> SignalEngine -> DACs -> (simulated optics) -> OPT101
receiver -> RX estimators, every output mode, and repeated start/stop with thread, fd, memory and thread-exception
checks.

The optics are a TEST DOUBLE and labelled as such: LoopbackADC reads the DAC code the engine last wrote and returns it
through a fixed gain, a dark offset and seeded noise. It proves the software path end to end on any host; it says
nothing about LEDs, OPT101s or the Grove ADC. The same checks on the real rig: tests/test_system_hardware.py
(PPG_HW_TEST=1 on the Pi with the app stopped).

Run: PPG_DRY_RUN=1 python -m pytest tests/test_system_stability.py -q   (~40 s)
"""
import gc
import math
import os
import random
import sys
import threading
import time
import tracemalloc
from types import SimpleNamespace

import pytest

from config import ADC_CHANNEL_IR, ADC_CHANNEL_RED, ADC_MAX_VALUE, ADC_VOLTAGE_REF, DAC_FULLSCALE_MV, DAC_IDLE_VALUE, \
    DAC_MAX_VALUE, DRY_RUN
from core.rx_heart_rate import estimate_rx_rate, latest_stretch
from core.rx_spo2 import estimate_rx_spo2
from core.signal_engine import SIG_RUNNING, SIG_STOPPED, SignalEngine
from core.waveform_clip import WaveformClip
from hw.opt101_rx import RX_STATUS_OK, OPT101Receiver

# Without PPG_DRY_RUN=1 SignalEngine.begin() would open the real DACs: on the Pi next to the running app that is a
# second I2C writer. The hardware run is tests/test_system_hardware.py.
pytestmark = pytest.mark.skipif(not DRY_RUN, reason="needs PPG_DRY_RUN=1 (drives SignalEngine with simulated DACs)")

OPT101_RAIL_MV = 2500.0          # the OPT101 output saturates near 2.5 V on this rig (config.OPT101_SATURATION_MV)
RX_SECONDS = 8.0                 # the rate estimator needs >= 5 s gap-free; 8 s leaves margin for start-up
MIN_RX_RATE_HZ = 85.0            # nominal 100 Hz per channel; a loaded CI host may lose a few ticks
CYCLES = 6


class LoopbackADC:
    """Test double of hw.grove_adc.GroveVoltageADC: reading = dark + gain x the DAC voltage last written, + noise."""

    GAIN = {ADC_CHANNEL_IR: 0.9, ADC_CHANNEL_RED: 0.7}

    def __init__(self, dacs, dark_mv=20.0, noise_mv=0.8, seed=7):
        self.dacs, self.dark_mv, self.noise_mv = dacs, dark_mv, noise_mv
        self.rng = random.Random(seed)
        self.reads = 0

    def read_raw(self, channel):
        code = self.dacs.last_ir if channel == ADC_CHANNEL_IR else self.dacs.last_red
        mv = self.dark_mv + self.GAIN[channel] * code * DAC_FULLSCALE_MV / DAC_MAX_VALUE + self.rng.gauss(0, self.noise_mv)
        self.reads += 1
        return round(min(max(mv, 0.0), OPT101_RAIL_MV) / (ADC_VOLTAGE_REF * 1000.0) * ADC_MAX_VALUE)


@pytest.fixture
def thread_errors():
    """Exceptions raised in any thread during the test (threading.excepthook), so a dying worker fails the test."""
    caught = []
    previous = threading.excepthook
    threading.excepthook = lambda args: caught.append(f"{args.thread.name if args.thread else '?'}: {args.exc_value!r}")
    yield caught
    threading.excepthook = previous


@pytest.fixture
def system(monkeypatch):
    """A dry-run engine and a receiver reading it through LoopbackADC; the receiver is the one the engine pauses."""
    engine = SignalEngine()
    assert engine.begin()
    adc = LoopbackADC(engine.dac_manager)
    rx = OPT101Receiver(adc=adc, dry_run=False)
    monkeypatch.setattr(OPT101Receiver, "_instance", rx)
    assert rx.begin()
    yield SimpleNamespace(engine=engine, rx=rx, adc=adc)
    rx.stop()
    engine.shutdown()


def _fds():
    return len(os.listdir("/proc/self/fd")) if sys.platform.startswith("linux") else None


def _tx_as_rx(history, lane):
    """The engine's display history (t, IR V, RED V) at 100 Hz as RX-like samples in ADC codes."""
    per_code = ADC_VOLTAGE_REF / ADC_MAX_VALUE
    return [SimpleNamespace(timestamp=t, raw=round(row[lane] / per_code), saturated=False)
            for row in history for t in (row[0],)]


def _rx_window(rx, channel, seconds):
    samples = rx.get_samples(channel)
    if not samples:
        return []
    end = samples[-1].timestamp
    return [s for s in samples if s.timestamp >= end - seconds]


def test_remote_command_drives_classic_output_through_to_the_rx_estimates(system, thread_errors):
    from comm.ble_server import BLECommandHandler
    engine, rx = system.engine, system.rx
    engine.set_max30102_mode(False)
    handler = BLECommandHandler(engine)
    applied = handler.handle_command({"hr": 90, "noise": 0, "run": True})
    assert applied.get("run") is True and applied.get("hr") == 90
    assert rx.start()
    try:
        time.sleep(RX_SECONDS)
        tx_history = engine.get_display_history()
        stats = engine.get_stats()
        rx_lanes = {ch: _rx_window(rx, ch, RX_SECONDS - 1.0) for ch in (ADC_CHANNEL_IR, ADC_CHANNEL_RED)}
    finally:
        rx.stop()
        assert handler.handle_command({"run": False}).get("run") is False

    assert engine.state == SIG_STOPPED
    assert engine.dac_manager.last_ir == DAC_IDLE_VALUE and engine.dac_manager.last_red == DAC_IDLE_VALUE
    assert stats["samples_generated"] > 0 and stats["dropped_samples"] == 0 and stats["clipped_samples"] == 0
    for ch, samples in rx_lanes.items():
        seconds = samples[-1].timestamp - samples[0].timestamp
        assert len(samples) / seconds >= MIN_RX_RATE_HZ, f"A{ch}: {len(samples) / seconds:.1f} Hz"
        assert rx.error_count(ch) == 0 and rx.invalid_count(ch) == 0 and rx.saturation_count(ch) == 0
        assert rx.channel_status(ch) == RX_STATUS_OK
    tx_rate = estimate_rx_rate(_tx_as_rx(tx_history[-int((RX_SECONDS - 1) * 100):], 1))
    assert tx_rate.reason == "ok" and tx_rate.bpm == pytest.approx(90, rel=0.1)
    for ch, samples in rx_lanes.items():
        rate = estimate_rx_rate(samples)
        assert rate.reason == "ok", f"A{ch}: {rate}"
        assert rate.bpm == pytest.approx(tx_rate.bpm, abs=2.0), f"A{ch}: RX {rate.bpm:.1f} vs TX {tx_rate.bpm:.1f}"
    spo2 = estimate_rx_spo2(rx_lanes[ADC_CHANNEL_IR], rx_lanes[ADC_CHANNEL_RED], 110.0, 25.0)
    assert spo2.reason == "ok" and math.isfinite(spo2.spo2)
    assert thread_errors == []


def test_max30102_output_pauses_rx_and_hands_it_back(system, thread_errors):
    engine, rx = system.engine, system.rx
    assert rx.start()
    engine.set_max30102_mode(True)
    engine.start_simulation(engine.get_ppg_params().condition)
    try:
        time.sleep(0.8)
        assert not rx.is_running                         # the OPT101 reads would make the write times irregular
        reads_during = system.adc.reads
        time.sleep(0.4)
        assert system.adc.reads == reads_during
        assert engine.dac_manager.last_ir == DAC_IDLE_VALUE   # IR held at 0 in this mode
    finally:
        engine.stop_simulation()
        engine.set_max30102_mode(False)
    assert engine.get_stats()["max30102_writes"] > 0
    assert rx.is_running                                  # resumed after the output stopped
    before = rx.sample_count(ADC_CHANNEL_IR)
    time.sleep(0.3)
    assert rx.sample_count(ADC_CHANNEL_IR) > before
    assert thread_errors == []


def test_max30102_switched_on_and_off_while_classic_runs_takes_effect_at_once(system, thread_errors):
    """The Settings switch acts on a running output: on pauses the OPT101 reads and holds IR at 0, off gives IR
    and the OPT101 reads back without a restart; calibration never runs the RED-only output."""
    engine, rx = system.engine, system.rx
    engine.set_max30102_mode(False)
    assert rx.start()
    engine.start_simulation(engine.get_ppg_params().condition)
    try:
        time.sleep(0.5)
        assert rx.is_running and engine.dac_manager.last_ir != DAC_IDLE_VALUE
        engine.set_max30102_mode(True)
        time.sleep(0.5)
        assert not rx.is_running and engine.dac_manager.last_ir == DAC_IDLE_VALUE
        engine.set_max30102_mode(False)
        time.sleep(0.5)
        assert rx.is_running and engine.dac_manager.last_ir != DAC_IDLE_VALUE
        assert engine.get_stats()["max30102_writes"] > 0     # counted when the RED writer stops
        before = rx.sample_count(ADC_CHANNEL_IR)
        time.sleep(0.3)
        assert rx.sample_count(ADC_CHANNEL_IR) > before
        engine.set_max30102_mode(True)                       # the mode on, then calibration: IR + RED as usual
        engine.start_calibration(2.0, 900.0, 700.0, 45.0)
        time.sleep(0.5)
        assert engine.is_calibrating and rx.is_running and engine.dac_manager.last_ir != DAC_IDLE_VALUE
    finally:
        engine.stop_simulation()
        engine.set_max30102_mode(False)
    assert rx.is_running
    assert thread_errors == []


def _clip():
    rows = tuple((i / 40, 1.2 + 0.05 * math.sin(2 * math.pi * 1.25 * i / 40), 1.2 + 0.03 * math.sin(2 * math.pi * 1.25 * i / 40))
                 for i in range(1200))
    return WaveformClip(rows, 40.0, "system-test")


def _one_cycle(engine, rx, mode):
    """Start one output mode, let it run, stop it; returns the engine stats taken while it ran."""
    if mode == "classic":
        engine.set_max30102_mode(False)
        engine.start_simulation(engine.get_ppg_params().condition)
    elif mode == "max30102":
        engine.set_max30102_mode(True)
        engine.start_simulation(engine.get_ppg_params().condition)
    elif mode == "clip":
        engine.set_max30102_mode(False)
        engine.start_waveform(_clip())
    elif mode == "calibration":
        engine.set_max30102_mode(False)
        engine.start_calibration(2.0, 900.0, 700.0, 45.0)
    assert engine.state == SIG_RUNNING
    time.sleep(0.25)
    stats = engine.get_stats()
    engine.stop_simulation()
    engine.set_max30102_mode(False)
    return stats


def test_repeated_start_stop_of_every_mode_leaves_no_threads_fds_or_memory_behind(system, thread_errors):
    engine, rx = system.engine, system.rx
    modes = ("classic", "max30102", "clip", "calibration")
    assert rx.start()
    _one_cycle(engine, rx, "classic")                     # warm-up: lazy imports, first allocations
    gc.collect()
    threads0, fds0 = threading.active_count(), _fds()
    tracemalloc.start()
    try:
        snapshots = []
        for cycle in range(CYCLES):
            for mode in modes:
                stats = _one_cycle(engine, rx, mode)
                assert stats["samples_generated"] > 0, mode
                assert engine.state == SIG_STOPPED
                assert engine.dac_manager.last_ir == DAC_IDLE_VALUE and engine.dac_manager.last_red == DAC_IDLE_VALUE
                assert rx.is_running, f"RX not running after {mode}"
            gc.collect()
            snapshots.append(tracemalloc.get_traced_memory()[0])
    finally:
        tracemalloc.stop()
    gc.collect()
    assert threading.active_count() == threads0, [t.name for t in threading.enumerate()]
    if fds0 is not None:
        assert _fds() == fds0
    # RX keeps appending into its bounded buffers while the cycles run, so allow their fill; anything else would grow
    # with every cycle.
    growth = snapshots[-1] - snapshots[1]
    assert growth < 512 * 1024, f"traced memory grew {growth / 1024:.0f} KiB over {CYCLES - 2} cycles"
    for ch in (ADC_CHANNEL_IR, ADC_CHANNEL_RED):
        assert rx.error_count(ch) == 0 and rx.invalid_count(ch) == 0
    assert thread_errors == []


def test_rx_reports_a_dead_adc_instead_of_inventing_samples(thread_errors):
    """The receiving side's failure path: a hat that stops answering gives no samples and a 'disconnected' state."""
    class DeadADC:
        def read_raw(self, channel):
            raise OSError("[Errno 121] Remote I/O error")

    rx = OPT101Receiver(adc=DeadADC(), dry_run=False)
    rx._ready = True                                     # begin() would fail its probe read, as on the rig
    assert rx.start()
    try:
        time.sleep(0.3)
    finally:
        rx.stop()
    for ch in (ADC_CHANNEL_IR, ADC_CHANNEL_RED):
        assert rx.sample_count(ch) == 0
        assert rx.error_count(ch) >= 10 and rx.channel_status(ch) == "disconnected"
        assert latest_stretch(rx.get_samples(ch)) == []
    assert thread_errors == []
