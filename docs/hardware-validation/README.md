# Hardware validation records

Each dated folder holds what was run for a hardware check and the files it produced. Most come
from the Raspberry Pi 4; a file made on the laptop says so (in 2026-09-30, `pytest.txt` and
`ui-smoke.txt`). These records are software evidence. None of them measures a DAC voltage, an
LED current or the optical path unless it says so.

| Folder | Contents |
|---|---|
| [2026-12-04-max30102-spo2/](2026-12-04-max30102-spo2/README.md) | (Vietnamese) The app's MAX30102 mode now flickers both LEDs (one writer process for both DACs); quick HR and SpO₂ run with two MAX30102 on an ESP32-S3, one in front of each LED, driven only through the app: SpO₂ error −2.0 to +0.9 points with the 26 Nov optical calibration, HR within ±1 bpm; at 90 and 120 bpm no SpO₂. Also why both sensors read NO SIGNAL with the default sensor setup and what changed that (400 sps averaged by 4) |
| [2026-11-29-system-test/](2026-11-29-system-test/README.md) | (Vietnamese) Whole-system tests (dry-run loopback and the real rig) and the two OPT101 lanes. Morning: no LED light at the sensors and 50 Hz pickup (the OPT101 modules were unplugged). After re-plugging: every rig check passes, RX rate 30/30 windows at 75.06 bpm for 75 set. Page-switch speed (first visit 2-2.7 s to 0.07-0.25 s), the MAX30102 switch, AC balance and beep in Settings; Classic with the GUI still drops TX samples after ~4 min |
| [2026-11-29-pi4-perf/](2026-11-29-pi4-perf/README.md) | (Vietnamese) RAM and per-core CPU of the app per scenario (idle, Classic, MAX30102, model generation), 30-min leak runs, security and database review, and the optimisations on `claude/pi4-perf-security-1f4895` (BLE notify only when subscribed, DAC thread sleep, C++ MAX30102 writer, APFT mmap) with bit-identical DAC codes and model outputs |
| [2026-11-23-max30102/](2026-11-23-max30102/README.md) | MAX30102 (ESP32-S3) reading the simulator: the app's MAX30102 mode on Classic, Model and Recording output (114/115 reports OK, rate 0.5–2.0 % low, darkness NO SIGNAL), toggle-rate and write-timing tests, LCD and sensor sharing the ESP32 board |
| [2026-11-21-dc-sweep-ac/](2026-11-21-dc-sweep-ac/README.md) | DC sweep 300-1500 mV at 45 mV AC: received vs sent AC per step, before and after AC balance (`core/ac_balance.py`) |
| [2026-09-30/](2026-09-30/) | DAC writer timing counters (headless and with the UI), the LSM-GAN strip on the Pi's PyTorch 2.5.1 compared with the laptop, an A0 capture during playback |

## Generators on the Pi

`scripts/verify_generators_on_pi.py` and `tests/test_verify_generators_on_pi.py` (commit `b04a7f90`, 2026-10-19)
compared the PhysioMix, PhysioFlow and LSM-GAN strips computed on the Pi with the laptop's. Neither file is in the
repository any more: the merge `95958d4a` (2026-11-07) left them out, and PhysioMix and PhysioFlow had already left
the app. No `generators.json` from the Pi was ever committed here. `assets/neural/generator_reference.json` remains
and no code reads it now. To repeat the check, restore the script from that commit
(`git show b04a7f90:scripts/verify_generators_on_pi.py`) and adapt it to the generators the app still ships.
