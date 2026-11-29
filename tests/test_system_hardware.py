"""Whole-system check on the real rig (Pi 4: MCP4725 x2, LEDs, two OPT101, Grove ADC): scripts/system_check_hw.py
with short phases. Skipped unless PPG_HW_TEST=1.

Run on the Pi from the app directory with the app STOPPED (the check takes the app's instance lock and drives the
DACs and the ADC itself), without PPG_DRY_RUN:
    systemctl --user stop ppg-simulator
    PPG_HW_TEST=1 .venv/bin/python -m pytest tests/test_system_hardware.py -q -s
It turns the LEDs on (Classic, then the MAX30102 flicker) for about two minutes and parks both DACs at 0 V at the end.
The JSON of the run is written to $PPG_HW_TEST_OUT when set (else to pytest's tmp_path).
"""
import importlib.util
import json
import os
from pathlib import Path

import pytest

hardware = pytest.mark.skipif(os.environ.get("PPG_HW_TEST") != "1",
                              reason="hardware check: set PPG_HW_TEST=1 on the Pi with the app stopped")


def _script():
    path = Path(__file__).resolve().parents[1] / "scripts" / "system_check_hw.py"
    spec = importlib.util.spec_from_file_location("system_check_hw", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@hardware
def test_tx_to_both_opt101_lanes_runs_clean_on_the_rig(tmp_path):
    from config import DRY_RUN
    if DRY_RUN:
        pytest.fail("PPG_DRY_RUN=1 is set: this test needs the real DACs and ADC")
    import instance_lock
    out = Path(os.environ.get("PPG_HW_TEST_OUT") or tmp_path / "system_check_hw.json")
    try:
        result = _script().run(out, dark_s=10, classic_s=60, max30102_s=10, after_s=20)
    except instance_lock.AlreadyRunning as exc:
        pytest.fail(f"stop the app first ({exc})")
    failed = [c for c in result["checks"] if not c["passed"]]
    print(json.dumps(result["summary"], indent=1))
    assert not failed, json.dumps(failed, indent=1)


# ── The pass/fail logic itself, on any host ─────────────────────────────────────────────────────────────────────────

def _lane(median_mv, swing_mv, hr, reason="ok"):
    return {"n": 1000, "rate_hz": 99.8, "gaps_over_50ms": 0, "max_gap_ms": 20.0, "saturated": 0, "dc_mv": median_mv,
            "median_mv": median_mv, "sd_mv": 30.0, "p2p_mv": 120.0, "swing_mv": swing_mv, "hr": hr, "hr_reason": reason}


def _result(dark_mv, lit_mv, swing_mv, hr, reason):
    windows = [{"phase": "dark", "lanes": {k: _lane(dark_mv, 1.0, None, None) for k in ("IR", "RED")}}]
    for phase in ("classic",) * 6 + ("after",) * 2:
        windows.append({"phase": phase, "lanes": {k: _lane(lit_mv, swing_mv, hr, reason) for k in ("IR", "RED")}})
    ok = {"errors": 0, "invalid": 0, "saturated": 0, "status": "ok"}
    return {"set": {"heart_rate": 75.0}, "windows": windows, "rx_counters_end": {"IR": ok, "RED": ok},
            "tx": {"dac_errors_ir": 0, "dac_errors_red": 0, "classic_stats": {"dropped_samples": 0}},
            "max30102": {"rx_paused": True, "rx_resumed": True, "writes": 1000}}


def test_checks_pass_a_receiver_that_follows_the_leds():
    """Levels of the 2026-11-21 rig: IR ~2400 mV lit, a clean pulse, the set rate read back."""
    _summary, checks = _script().summarise(_result(dark_mv=20.0, lit_mv=2400.0, swing_mv=80.0, hr=74.6, reason="ok"))
    assert all(c["passed"] for c in checks), [c for c in checks if not c["passed"]]


def test_checks_flag_a_receiver_that_does_not_see_the_leds():
    """The 2026-11-29 morning rig (OPT101 modules unplugged): the level does not move with the LEDs and 50 Hz
    pickup makes a large but pulse-free swing; the swing check alone would pass, the LED-response and rate checks
    must not."""
    _summary, checks = _script().summarise(_result(dark_mv=40.0, lit_mv=45.0, swing_mv=150.0, hr=None,
                                                   reason="unclear"))
    failed = {c["name"] for c in checks if not c["passed"]}
    assert "IR/classic: OPT101 level rises with the LED on (median vs dark)" in failed
    assert "RED/classic: RX rate within 5% of the set HR" in failed
    assert "IR/classic: swing above the rate estimator's floor" not in failed
