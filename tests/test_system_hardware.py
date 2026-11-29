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

pytestmark = pytest.mark.skipif(os.environ.get("PPG_HW_TEST") != "1",
                                reason="hardware check: set PPG_HW_TEST=1 on the Pi with the app stopped")


def _script():
    path = Path(__file__).resolve().parents[1] / "scripts" / "system_check_hw.py"
    spec = importlib.util.spec_from_file_location("system_check_hw", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
