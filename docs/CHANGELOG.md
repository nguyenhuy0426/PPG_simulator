# Changelog

Dated changes and the measurements made at the time, newest first. Numbers apply to the build of that date; the
[main README](../README.md) describes the current one.

## 11 December 2026: current build

This `main` is the build deployed on the Pi 4. Features the user chose to hide or remove are kept, working, on
branch `archive/full-features-2026-12-11` (main as of `d397978a`, before this change).

| Area | In this build | Moved to the archive branch |
|---|---|---|
| Pages (rail, `--page`, phone `view`) | Classic / Monitor, Recordings, PPG morphology (`ui/pages.py`) | Calibration / RX page (test sine, pass dots, RX SpO₂ calibration sweep) |
| Classic / Monitor | A read-only **Normal** chip in the TX card; the engine, the BLE `condition` key and `config.json` accept Normal only (`SELECTABLE_CONDITIONS`) | Pathology menu (Arrhythmia, Weak/Strong perfusion, Vasoconstriction, Vasodilation); **3-Gaussian** button. Settings → *Amplitude & shape* still selects the 3-Gaussian (PPG) waveform kind |
| PPG morphology sources | **Real reference** (own source: HR slider, notch profile, plays on the LEDs), LSM-GAN, APFT-GAN (`core/waveform_sources.py`) | Fitted 3-Gaussian source (the Classic page plays the 3-Gaussian shape) |
| ESP32-S3 MAX30102 firmware | Second sensor on GPIO4/5, RED and IR panels, bench SpO₂ estimate | — |

The phone (protocol v3) can no longer open the Calibration page or press 3-Gaussian: those keys are dropped on the
Pi. The Android app is unchanged and still shows those controls; they do nothing. Without the Calibration page no
new RX SpO₂ fit can be made; the RX lane reads with saved fits, or with the generator's A, B and says
*uncalibrated*.

## 29 November – 2 December 2026: Pi 4 resources, optimisation, security, system test

**Pi 4 resources, optimisation, security and system test (29 November – 2 December 2026):** measured on the Pi 4;
details, scripts and raw data in [docs/hardware-validation/2026-11-29-pi4-perf](hardware-validation/2026-11-29-pi4-perf/README.md)
and [docs/hardware-validation/2026-11-29-system-test](hardware-validation/2026-11-29-system-test/README.md) (Vietnamese).
- **Resources:** the GUI app uses about 75 MB RSS; model workers run as separate processes (LSM-GAN 220 MB, APFT-GAN
  about 650 MB) and return their memory when done. No leak in 30-minute runs (+0.37 MB/h, then flat; Python objects,
  threads and file descriptors flat). No thermal throttling in any run.
- **CPU optimisations, DAC codes and model outputs bit-identical:** BLE notifies only subscribed characteristics, the
  DAC thread sleeps until its next tick instead of waking 2000 times a second, the MAX30102 RED writer is rewritten in
  C++ (`hw/native/`, build on the Pi with `make -C hw/native`; without the binary, or with `PPG_FLICKER_NATIVE=0`, the
  Python writer runs), model checksums are hashed in blocks and APFT loads with `mmap`. App + writer in MAX30102 mode:
  89 → 66 % of one core; idle app 42 → 36 %; Classic 69 → 61 %; APFT anonymous memory −384 MB.
- **UI:** hidden pages and the Settings window are laid out once in the background after start-up (first visit to a
  page 2–2.7 s → 74–247 ms, first Settings open 7.3 s → 0.9 s; for 30–40 s after start-up the GUI may pause once for
  about 1.5 s). The **Settings → MAX30102** tick box is now the switch itself (takes effect and is saved at once);
  Classic and the RX card say when the mode is on. **AC balance** and **Beep** moved to Settings, bar "Receiver".
  The Neural page no longer stops a recording started from Recordings.
- **System test:** both OPT101 lanes pass every rig check (99.1–99.3 Hz per channel, 0 ADC errors, RX rate correct in
  30/30 windows, mean 75.06 bpm for 75 set). The phone controller applied every command and stayed connected 10 min;
  its reconnect after a dropped link is in [MedicalSimulator](https://github.com/halovie123/MedicalSimulator)
  (branch `fix/ble-auto-reconnect`).
- **TX sample loss with the GUI fixed (3 December 2026):** before, with the GUI running Classic, the TX ring overflowed
  after about 3.5 min (1929 samples dropped in 5 min) because the DAC thread waited for the GIL and for full garbage
  collections. `core/interpreter_tuning.py` now sets a 0.5 ms GIL switch interval and freezes the start-up objects
  out of the collector, and both real-time loops repay up to 40 ms of a stall
  ([docs/hardware-validation/2026-11-15-gil-stalls](hardware-validation/2026-11-15-gil-stalls/README.md)).
  Pi 4, GUI on Classic, 6 min: 0 samples dropped, ring fill 10–20 of 1024, DAC tick mean 5.000 ms, RX 98.7–99.8 Hz
  with no gap over 50 ms. Cost: the app uses about 74 % of one core in Classic instead of about 61 %.
- **Known limits:** IR at 1500 mV DC sits at the OPT101 ceiling (~2.4–2.5 V); use 1300–1400 mV for headroom. RX SpO₂ needs
  the Calibration page's SpO₂ calibration first; that page is only on branch `archive/full-features-2026-12-11`.
- **Security:** no secrets in the repository or its history. Open items: BLE accepts commands without pairing, the
  trial upload uses plain HTTP, the MQTT password is shared, and the Pi's outbox (SQLite) and the trial PostgreSQL
  database are not encrypted. They store simulated signals and metadata, not patient data.

## 23 November 2026: MAX30102 mode

**MAX30102 mode (23 November 2026):** a MAX30102 cancels the steady simulator light as ambient light. With
**Settings → MAX30102** on, both LEDs flicker between 0 and their PPG level 1500 times a second each (DC 600 mV on
both; IR AC 300 mV, RED AC from the SpO₂ target as in Classic), and a MAX30102 in front of each LED reads its pulse.
One writer process (`hw/native/max30102_flicker`, `make -C hw/native`) writes IR 0x61 then RED 0x60 on every toggle.
HR, SpO₂ target, respiration and noise stay the user's; Classic, PPG morphology (Model) and Recordings output all go
out this way. (Until 4 Dec 2026 the mode drove the red LED only.)
- Bench test with an ESP32-S3 + MAX30102 ([firmware/esp32s3_max30102](../firmware/esp32s3_max30102/README.md)): 114 of
  115 one-second reports OK, darkness NO SIGNAL, 0 I2C errors
  ([docs/hardware-validation/2026-11-23-max30102](hardware-validation/2026-11-23-max30102/README.md)).

  | Source | Set | MAX30102 read |
  |---|---|---|
  | Classic | 75 bpm | 72.6–73.9 bpm |
  | Classic | 110 bpm | 106.6–109.1 bpm |
  | Model (Gaussian clip) | 80 bpm | 79.2–80.1 bpm |
  | Recordings (`data_1.csv`) | 79 bpm | 76.4–78.9 bpm |

- With one sensor, both of its channels see the same light, so there is no SpO₂ from it. With one sensor in front
  of each LED (the 4 Dec 2026 bench below) the red and IR channels are read apart. The OPT101 RX pauses while the
  mode runs.

## 18 November 2026: recordings, phone and remote

**Recordings, phone and remote (18 November 2026):**
- **Classic** shows HR, SpO₂, respiration and a **Noise** card (0–1 × AC); PI is no longer shown on any page.
- **Recordings** plays a saved CSV to the LEDs (it takes the DAC over from Classic) and deletes a recording (two taps).
  Files damaged by the old record-pump race (a few rows out of time order) are put back in order on load.
- **Database upload is opt-in:** a recording reaches PostgreSQL only when the user taps **Upload to DB** for that file
  (two taps, on the Pi or the phone); nothing is uploaded automatically.
- **PPG morphology:** *Save to Recordings* stores the current window as a Recordings CSV; *Export CSV* sends it
  (`time_s, ir_v, red_v`) to the phone, which saves it where the user picks.
- **MQTT** can use several brokers at once (the Pi's own Mosquitto over Tailscale and a cloud broker such as EMQX);
  `server/pi_broker/` installs and configures the broker on the Pi. The Android controller is
  [MedicalSimulator](https://github.com/halovie123/MedicalSimulator).

## November 2026: RX analysis and APFT on the Pi

**RX analysis and APFT on the Pi (November 2026):** measured on the Pi 4 with the real DAC/OPT101 loop; details,
scripts and raw captures in [docs/hardware-validation/2026-11-14-ir-overload](hardware-validation/2026-11-14-ir-overload/README.md).
- **Channel mapping and IR level:** IR = MCP4725 0x61 → ADC A4, RED = 0x60 → A0. The DAC code always reads back as
  written. Held above about 600–750 mV DAC, the IR receive level falls with on-time (1.9 → 0.8 V in 150 s at 1000 mV)
  and recovers after a rest; at ≤ 600 mV it holds within 2 % (§17). This sits after the DAC (IR LED/driver or optics),
  not in software.
- **RX SpO₂:** per-beat peak-to-trough ratio of ratios; the Calibration page's "SpO₂ calibration" sweeps 98/90/80/70 %
  and fits the receive path's A', B' (§13–14). One fit is kept per DC pair (up to 8, matched within 20 mV), so run the
  calibration at the DC levels you use; readings of 100–102 % are shown as 100 %. The Classic SpO₂ setpoint releases a
  manual RED AC so R follows it.
- **APFT-GAN on the Neural page** with an HR min–max range of 60–100 bpm (§18–20), see *Neural waveform models* below.
- **Pulse tone:** a short 880 Hz beep on every received beat, streamed through one `aplay` process so beeps do not
  click or drop (§15). Beat detection locks within about three beats after Start, including the dark → DC step.
  Heard on the Pi's HDMI monitor speaker.
- **RX respiratory rate:** spectral fusion of per-beat baseline, amplitude and interval (Charlton 2018) over 30–60 s,
  shown only when the peak is clear: read 10/18/27/36 brpm at 16 % modulation on the Pi, mostly "unclear" at the
  default 4 % (§16). An engineering check of the optical loop, not a clinical respiratory rate.

## October 2026: RX beside TX and bench diagnostics

**RX beside TX & Bench Diagnostics (October 2026):**
- **Live A0/A4 RX card on every page:** Classic, Recordings and PPG morphology (and, on the archive branch, Calibration) each show a read-only RX card next to the TX plot (the earlier bottom dock, and the RX strip inside the Signal setup window, are removed). It displays the rolling 8-second window at up to 10 Hz refresh, as the AC part only (DC removed; raw mV on the Calibration page), with explicit status states (disabled, dry-run, stale, error, full-scale) and touch-optimized scrolling on 1024×600 screens ([docs/rx-monitor-2026-10-01.md](rx-monitor-2026-10-01.md)).
- **Physical Sensor Diagnostic Protocol:** A bench test and signal conditioning plan is established for OPT101 / CJMCU-101 modules, covering internal 1 MΩ feedback verification, 3.3 V Grove Hat input limits, dark readings, stepped sine wave tests (1–10 Hz), and RC low-pass filtering at $f_c \approx 33.9\text{ Hz}$ ([docs/opt101-a0-diagnostic-2026-10-01.md](opt101-a0-diagnostic-2026-10-01.md)).

## 30 September 2026: touch controls and sequence output

**Touch and sequence update (30 September 2026):** Numeric controls use sliders;
Settings and calibration include −/+ fine steps. **04 PPG morphology** offers
fitted Gaussian and an exploratory **LSM-GAN 30-second sequence**, a real training
reference, and a live **OPT101 RX** card (A0/A4).
Play/Stop uses the shared MCP4725 writer; clips stop at 30 seconds or when leaving
the page. Opening the page does not emit output. Classic Gaussian is preserved.

LSM keeps native 40 Hz timing and has no HR/notch conditioning. The existing v2
checkpoint has excessive beat variability relative to median validation data;
it is a development baseline, not a validated human-PPG replacement. IR/RED share
one shape with nominal scaling. See [architecture choice, measured sequence audit
and touch/output details](ppg_touch_sequence_output_2026-09-30.md).
The [earlier morphology comparison](ppg_morphology_selection_2026-09-28.md)
remains a historical exploratory result; test has already been viewed.
