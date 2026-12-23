# Documentation index

What is in `docs/`, grouped by purpose. Dated reports are kept as written at the
time; the newest result in each group is listed first. Their links into `ml/runs/` point to training
output that is kept offline.

## Start here

| Document | Contents |
|---|---|
| [OPERATION.md](OPERATION.md) | Pages, modes, signal formulas and their limits |
| [CHANGELOG.md](CHANGELOG.md) | Dated changes with their measurements |
| [NEURAL_MODELS.md](NEURAL_MODELS.md) | Overview of the neural waveform models |

## Set up and run

| Document | Contents |
|---|---|
| [setup/RASPBERRY_PI_4_UBUNTU_24_04.md](setup/RASPBERRY_PI_4_UBUNTU_24_04.md) | Raspberry Pi 4 installation on Ubuntu 24.04 |
| [setup/RASPBERRY_PI_4_UBUNTU_26_04_SSH.md](setup/RASPBERRY_PI_4_UBUNTU_26_04_SSH.md) | Laptop-to-Pi Ethernet/SSH, deployment and remote debugging |
| [ble_protocol.md](ble_protocol.md) | BLE GATT contract with the Android app: v2 commands and status, v3 remote pages |
| [remote_mqtt.md](remote_mqtt.md) | MQTT remote control (several brokers, broker on the Pi over Tailscale), phone pairing QR, recording upload to the database on request |
| [logging/PPG_TX_RX_LOG_SCHEMA.md](logging/PPG_TX_RX_LOG_SCHEMA.md) | Paired TX/RX session log format |

## Hardware

| Document | Contents |
|---|---|
| [hardware/](hardware/) | Prototype BOM, schematic, wiring/test points, transistor identification |
| [hardware/design-audit/](hardware/design-audit/) | LED-driver design audit: base context, system audit, datasheet evidence, driver architecture, stage-1 recalculation |
| [architecture/](architecture/) | Phase 1 reference audit and master design; Phase 4 dual-DAC TX and LED driver; ISO 5807 flowchart of the Pi, phone, MQTT and database threads and two UML sequence diagrams (MQTT control, recording upload), as `luu_do_giai_thuat_va_so_do_tuan_tu.drawio` (3 pages) with PNG exports |
| [system_3d/](system_3d/README.md) | Printable optical enclosure: generator scripts, STL files, viewer |
| [opt101-a0-diagnostic-2026-10-01.md](opt101-a0-diagnostic-2026-10-01.md) | OPT101/A0 bench diagnostic protocol |
| [hardware-validation/](hardware-validation/README.md) | Raspberry Pi timing, ARM inference and TX/RX capture evidence; the 2026-11-14 IR-overload investigation; the 2026-11-23 MAX30102 bench (app MAX30102 mode); what is left of the generator check |
| [hardware/MAX30102_LED_SYNC_DESIGN.md](hardware/MAX30102_LED_SYNC_DESIGN.md) | LED gating design for a MAX30102 (not built; needed only for SpO₂ or red/IR separation) |
| [../firmware/esp32s3_max30102/README.md](../firmware/esp32s3_max30102/README.md) | ESP32-S3 + MAX30102 + ST7789 test receiver: build, serial protocol, bench results |
| [ds_linhkien/](ds_linhkien/), [whale_device/](whale_device/README.md) | Component datasheets; list of the WhaleTeq AECG100 documents that were consulted, not redistributed (see [REFERENCES.md](REFERENCES.md)) |

## Waveform models

| Document | Contents |
|---|---|
| [model-report/](model-report/README.md) | Static web report on all generators (open `index.html`) |
| [physioflow/REPORT_VI.md](physioflow/REPORT_VI.md) | PhysioFlow (rectified flow), round 10; rules in `physioflow/rules/` |
| [physiomix-v3/REPORT_VI.md](physiomix-v3/REPORT_VI.md) | PhysioMix rounds 4–9 (app model: round 9) and per-dataset realism |
| [physiomix-v2/REPORT_VI.md](physiomix-v2/REPORT_VI.md) | PhysioMix v2 benchmark, data and frozen protocol |
| [ppg_touch_sequence_output_2026-09-30.md](ppg_touch_sequence_output_2026-09-30.md) | LSM-GAN sequence output, touch controls, sequence audit |
| [ppg_neural_preview_report_2026-09-28.md](ppg_neural_preview_report_2026-09-28.md), [ppg_round2_report_2026-09-28.md](ppg_round2_report_2026-09-28.md), [ppg_gaussian_fit_2026-09-28.md](ppg_gaussian_fit_2026-09-28.md), [ppg_morphology_selection_2026-09-28.md](ppg_morphology_selection_2026-09-28.md) | Earlier neural preview, round 2, Gaussian fit and morphology selection |
| [ppg_lsm_gan_report_2026-09-26.md](ppg_lsm_gan_report_2026-09-26.md), [ppg_gan_report_2026-09-26.md](ppg_gan_report_2026-09-26.md), [ppg_architecture_sweep_report_2026-09-26.md](ppg_architecture_sweep_report_2026-09-26.md) | First LSM-GAN, cWGAN-GP and architecture sweep |
| [ppg_morphology.md](ppg_morphology.md) | Dicrotic-notch model definition and limits |

Figures and metrics for these reports sit in `gaussian-fit/`, `morphology-audit/`,
`neural-comparison/`, `round2/` and `sequence-audit/`. Older UI code is kept in
`archive/`.

## Application

| Document | Contents |
|---|---|
| [phase_reports/V5_CONTINUATION_REPORT.md](phase_reports/V5_CONTINUATION_REPORT.md) | v5 scope, evidence and remaining physical validation |
| [rx-monitor-2026-10-01.md](rx-monitor-2026-10-01.md) | Live A0/A2 RX card design notes |
| [ui/](ui/) | Screenshots referenced by the README and reports |

## Paper

| Document | Contents |
|---|---|
| [paper/](paper/README.md) | Journal manuscript (LaTeX source, compiled PDF, figures and the script that builds them from the evaluation records) |

## Third-party material

[REFERENCES.md](REFERENCES.md) lists the datasheets and manuals kept in the
repository and the literature that was removed from it.
