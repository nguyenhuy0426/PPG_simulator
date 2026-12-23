# PPG Signal Simulator for Raspberry Pi 4

**Dual-channel (IR / RED) PPG simulator: Raspberry Pi software, KiCad 10 boards and a printable optical enclosure.**

![Version](https://img.shields.io/badge/version-5.0.0-blue)
![Platform](https://img.shields.io/badge/platform-Raspberry%20Pi%204-green)
![Language](https://img.shields.io/badge/language-Python%203.10+-orange)
![License](https://img.shields.io/badge/license-MIT-yellow)

**Group #2:** HuyNN, VyPT
**Institution:** Industrial University of Ho Chi Minh City (IUH), Faculty of Electronic Technology
**Version:** 5.0.0

A bench instrument that generates photoplethysmography (PPG) waveforms as analog voltages, drives an infrared and a red
LED with them, and reads the light back through photodiodes. It is meant for testing pulse-oximetry front ends without a
human subject. Graduation thesis, IUH, 2026.

> Not a medical device. Optical waveform fidelity and SpO₂ accuracy have not been verified against a commercial
> oximeter.

| Live monitor | Waveform setup | 30-second sequence |
|---|---|---|
| ![PPG monitor in dry-run mode](docs/ui/monitor-1280.png) | ![Signal setup controls](docs/ui/setup-1280.png) | ![LSM-GAN sequence screen](docs/ui/touch-output/lsm-vi-1280.png) |

## Contents

[At a glance](#at-a-glance) · [How it works](#how-it-works) · [Features](#features) ·
[Specifications](#specifications) · [Hardware](#hardware) · [Install and run](#install-and-run) ·
[Remote control](#remote-control) · [Repository layout](#repository-layout) · [Tests](#tests) ·
[Status and limits](#status-and-limits) · [Security](#security) · [Documentation](#documentation)

## At a glance

| | |
|---|---|
| **Hardware** | Raspberry Pi 4; two MCP4725 12-bit I²C DACs (IR and RED); two OPT101 photodiode receivers read through a Grove Base Hat ADC; KiCad boards for the LED/IR driver and the receivers |
| **Real-time path** | Signal model at 100 Hz, interpolated to a 200 Hz DAC stream on the Pi by a writer thread that is separate from the GUI |
| **Measured on the Pi 4** | 6 minutes with the GUI on the Classic page: 0 samples dropped, DAC tick 5.000 ms on average, receiver at 98.7–99.8 Hz with no gap over 50 ms (3 December 2026, [report](docs/hardware-validation/2026-11-15-gil-stalls/README.md)) |
| **Interfaces** | I²C, BLE GATT, MQTT over TLS, HTTP upload to PostgreSQL on request, timestamped CSV |
| **Roles** | HuyNN: hardware design (KiCad) and embedded Raspberry Pi software. VyPT: software design and UI/UX |

## How it works

```mermaid
flowchart LR
  subgraph Pi["Raspberry Pi 4"]
    UI[CustomTkinter UI] --> ENG[Signal engine<br/>100 Hz model]
    PHONE[BLE / MQTT] --> ENG
    ENG --> RING[Ring buffer] --> DACW[DAC writer thread<br/>200 Hz on the Pi]
    ENG --> CSV[(CSV recording)]
    RX[RX thread<br/>100 Hz per channel] --> UI
  end
  DACW -- "I²C 0x61" --> IR[MCP4725 IR]
  DACW -- "I²C 0x60" --> RED[MCP4725 RED]
  IR --> DRV[LED / IR driver<br/>op-amp + NPN current sink]
  RED --> DRV
  DRV -. light in a dark enclosure .-> PD[2 x OPT101]
  PD -- "A4 (IR), A0 (RED)" --> ADC[Grove Base Hat ADC<br/>I²C 0x08]
  ADC --> RX
```

The pulse is a normalized three-Gaussian shape. Heart rate, breathing, noise and the red/infrared amplitude ratio are
applied to it, and the result becomes a voltage for each DAC. The driver turns that voltage into LED current.

## Features

- **Classic / Monitor:** heart rate 10–300 bpm, respiration 1–150 breaths/min, SpO₂ target 0–100 %, noise 0–1 × AC, with
  the generated signal (TX) and the received light (RX) side by side.
- **Signal setup:** PPG, sine, triangle and square shapes; independent AC, DC and timing for IR and RED; baseline,
  amplitude and frequency modulation by breathing; periodic apnea; artefacts with a repeatable seed.
- **Recordings:** timestamped 100 Hz CSV files, played back to the LEDs with their recorded timing.
- **PPG morphology:** a processed reference pulse and two experimental neural generators (LSM-GAN and APFT-GAN), run in
  separate worker processes.
- **Receiver analysis:** heart rate, breathing rate and SpO₂ estimated from the OPT101 signals, and an automatic AC
  balance between the two optical paths.
- **MAX30102 mode:** both LEDs flicker at 1500 writes/s so that a MAX30102 sensor, which cancels steady light, can read
  the simulated pulse.
- **Phone control** over Bluetooth or the Internet with the
  [MedicalSimulator](https://github.com/halovie123/MedicalSimulator) Android app.
- English and Vietnamese interface, light and dark theme, scaling from 1024 × 600 touch panels to desktop screens.

[docs/OPERATION.md](docs/OPERATION.md) describes every page and mode. The Calibration / RX page, the pathology menu and the
fitted-Gaussian source were moved to branch `archive/full-features-2026-12-11`; see
[docs/CHANGELOG.md](docs/CHANGELOG.md).

## Specifications

| Parameter | Value |
|---|---|
| Platform | Raspberry Pi 4, Ubuntu 24.04 or 26.04 LTS (arm64); dry-run mode on any Linux PC |
| Language and UI | Python 3.10+, CustomTkinter; MAX30102 LED writer in C++ (`hw/native/`) |
| Model rate | 100 Hz |
| DAC rate | 200 Hz by default on the Pi, 1000 Hz on a desktop; `PPG_DAC_RATE_HZ` accepts 100, 200, 500 or 1000 |
| DAC | 2 × MCP4725, 12 bit; 0–3.28 V, about 0.80 mV per step |
| Receiver | OPT101 IR on A4, RED on A0, 100 Hz per channel |
| AC / DC range | 0–1500 mV each, per channel |
| Recording | 100 Hz model commands in `dataset/data_N.csv` |

500 Hz was the earlier Pi default. With the GUI and the receiver sharing the I²C bus it lost samples, so the default was
lowered to 200 Hz; the PPG content is below 10 Hz.

## Hardware

### Connections (Raspberry Pi 4, BCM numbering)

| Signal | Pi pin | Connects to |
|---|---|---|
| I²C1 SDA | GPIO2 (pin 3) | Both MCP4725 modules and the Grove Base Hat |
| I²C1 SCL | GPIO3 (pin 5) | Both MCP4725 modules and the Grove Base Hat |
| 3.3 V, GND | — | DAC modules; the 5 V LED-driver supply shares the Pi's ground |

| I²C address | Device | Channel |
|---|---|---|
| `0x61` | MCP4725 | IR |
| `0x60` | MCP4725 | RED |
| `0x08` | Grove Base Hat ADC | A4 = OPT101 IR, A0 = OPT101 RED |

This DAC assignment was measured on the assembled rig on 14 November 2026 and is the one in `config.py`. Older design
documents state the opposite.

### Boards and enclosure

| Project | Description |
|---|---|
| [hardware/led_ir_driver](hardware/led_ir_driver/README.md) | LED/IR driver, 70 × 40 mm: DAC → op-amp → NPN current sink |
| [hardware/opt101_receiver_kicad](hardware/opt101_receiver_kicad/opt101_receiver/README.md) | OPT101 receiver, 70 × 20 mm |
| [hardware/ppg_panel](hardware/ppg_panel/README.md) | Panel holding the two boards above, 70 × 60 mm with one V-score |
| [hardware/bpw34_receiver](hardware/bpw34_receiver/README.md) | BPW34 receiver, an alternative that is not on the panel |
| [firmware/esp32s3_max30102](firmware/esp32s3_max30102/README.md) | ESP32-S3 test receiver with MAX30102 and ST7789 display |
| [docs/system_3d](docs/system_3d/README.md) | Dark enclosure: parametric model, STL files, print plates and assembly |

![Assembled optical enclosure](docs/system_3d/out/preview_assembled.png)

Before you order or power anything:

- Regenerate the Gerber and drill files and check them against the board house's rules. The driver project is a restored
  version and has no current manufacturing release.
- Use 3.3 V, not 5 V, on the I²C header, and check the pin order of your MCP4725 modules.
- KiCad ERC/DRC and the mechanical collision checks passed, but they say nothing about LED current, noise or optical
  isolation on the assembled parts.
- The infrared lane has no STL files of its own: the lanes are mirror images, so each `_red` part is printed twice.

## Install and run

### On a PC, without hardware

```bash
sudo apt install python3-tk python3-venv
git clone https://github.com/nguyenhuy0426/PPG_simulator.git
cd PPG_simulator
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade -r requirements/test.txt
.venv/bin/python main.py --dry-run
```

The APFT-GAN weights (`assets/apft/generator.pt`, about 380 MB) are stored with Git LFS. Without
[Git LFS](https://git-lfs.com/) everything else still works.

### On the Raspberry Pi

```bash
./scripts/setup_rpi_ubuntu.sh --enable-i2c     # packages, virtual environment, I²C
.venv/bin/python main.py                        # hardware mode
```

| Task | Command or guide |
|---|---|
| Full setup, automatic start with the desktop | [docs/setup/RASPBERRY_PI_4_UBUNTU_24_04.md](docs/setup/RASPBERRY_PI_4_UBUNTU_24_04.md) |
| SSH, Ethernet cable and remote debugging | [docs/setup/RASPBERRY_PI_4_UBUNTU_26_04_SSH.md](docs/setup/RASPBERRY_PI_4_UBUNTU_26_04_SSH.md) |
| Desktop icon | `./scripts/install_desktop_launcher.sh` |
| systemd user service | `./scripts/install_user_service.sh --now` |
| Deploy from a laptop | `PI_HOST=user@<pi-address> scripts/deploy_and_run.sh` |
| Build the MAX30102 LED writer | `make -C hw/native` |

Only one instance runs per user; a second one exits with status 75 and names the process that holds the lock.

| Option | Effect |
|---|---|
| `--dry-run` or `PPG_DRY_RUN=1` | No hardware access |
| `--no-ble` | Do not start the Bluetooth server, which otherwise starts with the app |
| `--ble-only` | Engine and Bluetooth server without a GUI |
| `--ble-secure` | Accept Bluetooth commands only from a paired phone |
| `--no-remote` | Do not start MQTT and upload |
| `PPG_DAC_RATE_HZ=…` | DAC rate: 100, 200, 500 or 1000 |

## Remote control

- **Bluetooth:** `pip install -r requirements/ble.txt`; the server then starts with the app. The phone sends JSON commands and
  receives a 50 Hz waveform and a 5 Hz status. Contract: [docs/ble_protocol.md](docs/ble_protocol.md).
- **Internet:** the same commands over one or more MQTT brokers with TLS. `pip install -r requirements/remote.txt` and create
  `~/.config/ppg-simulator/remote.json`. Broker, database and upload API for a trial are in [`server/`](server/). Details:
  [docs/remote_mqtt.md](docs/remote_mqtt.md).
- **Database upload** happens only when the user taps *Upload to DB* for one recording.

## Repository layout

```text
main.py                 entry point
config.py               constants, addresses, rates, version
config_store.py         saved settings, validation
core/                   signal engine, recording, receiver analysis, neural workers
models/                 pulse shape, respiration, noise, limits
hw/                     DAC, ADC and MAX30102 drivers; native/ holds the C++ writer
led_driver/             LED current calculations and error budget
ui/                     CustomTkinter interface, translations
firmware/               ESP32-S3 + MAX30102 test receiver (ESP-IDF, PlatformIO)
hardware/               KiCad projects and panel
server/                 trial MQTT broker, upload API and PostgreSQL (Docker Compose)
ml/                     training and evaluation of the neural generators
assets/                 released generator weights and reference strips
scripts/                setup, deployment, checks and figure generation
requirements/           dependency sets for PC, Pi, BLE, remote, ML and tests
tests/                  pytest suite
docs/                   manuals, reports, 3D model, screenshots
```

## Tests

```bash
PPG_DRY_RUN=1 .venv/bin/python -m pytest -q
```

Result on 2026-12-23, run file by file on a PC without a display or the simulator hardware:

| Passed | Skipped | Failed |
|---|---|---|
| 1306 | 79 | 67 |

The failures come from the test environment and one incomplete test double:

| Failed | Cause |
|---|---|
| 59 | Tests that stage a Kaggle training job (`test_physiomix_v2`, `test_physigpt`, `test_physiogan_r`, `test_physiomix_ppg`, `test_psf_gan`) stop with "Stage this experiment from its dedicated branch" on `main` |
| 5 | Installer and launcher tests need a `.venv` inside the checkout |
| 2 | The prepared training data (`ml/runs/kaggle-v1/ppg_run/prepared.npz`) is kept offline |
| 1 | `TestParkDacs::test_missing_dacs_are_not_an_error`: the fake I²C object in the test has no `deinit()` |

`test_physioflow` is not in these totals: it trains a model on the CPU and did not finish within 400 seconds.

Tests that need the assembled rig are opt-in with `PPG_HW_TEST=1`. `scripts/smoke_ui.py` drives the interface and saves
screenshots; it needs a display or Xvfb.

## Status and limits

| Area | State |
|---|---|
| Electrical loop on the Pi | Measured: DAC timing, sample loss, receiver rate; both OPT101 lanes pass the rig checks, mean 75.06 bpm for 75 bpm set |
| MAX30102 reading the simulator | Measured: 114 of 115 one-second reports valid; mean heart rate 0.5–2 % low |
| Phone control | Measured on the Pi: every command applied, 10 minutes connected |
| SpO₂ | Not validated. The mapping `SpO₂ = 110 − 25 R` is an empirical example, not an optical calibration |
| Neural waveforms | Experimental. A strict real-versus-generated classifier still separates them from real PPG |
| Boards | ERC/DRC checked in KiCad; no current manufacturing release of the driver |

- The IR path saturates: at 1500 mV DC the OPT101 sits at its ceiling (about 2.4–2.5 V), so use 1300–1400 mV or less.
- A recording is a log of model commands, not proof that the DAC wrote every sample.

## Security

- No credentials are stored in the repository. `.env`, keys, broker passwords and certificates are ignored by Git;
  templates are provided for them.
- Known gaps, acceptable only on a trusted bench network: Bluetooth accepts commands from any phone in range unless `--ble-secure` is used, the trial upload
  API uses plain HTTP, all devices share one MQTT password, and the local outbox and trial database are not encrypted.
  They hold simulated signals and metadata, not patient data.

## Documentation

| Document | Contents |
|---|---|
| [docs/README.md](docs/README.md) | Index of all documents |
| [docs/OPERATION.md](docs/OPERATION.md) | Pages, modes, signal formulas and their limits |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | Dated changes with the measurements behind them |
| [docs/NEURAL_MODELS.md](docs/NEURAL_MODELS.md) | LSM-GAN, APFT-GAN and earlier models, data and evaluation |
| [docs/hardware-validation](docs/hardware-validation/README.md) | Raw records of the bench tests |
| [docs/REFERENCES.md](docs/REFERENCES.md) | Datasheets, papers and web sources |

Some dated reports are in Vietnamese.

## Authors and license

**HuyNN** (Nguyen Nhat Huy): hardware design, embedded software
**VyPT**: software design, UI/UX

Industrial University of Ho Chi Minh City (IUH). Released under the [MIT License](LICENSE).
