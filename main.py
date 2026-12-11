#!/usr/bin/env python3
"""
main.py — PPG Signal Simulator for Raspberry Pi 4 (CustomTkinter GUI)

Usage:
    python3 main.py                        # Normal mode + BLE (requires RPi hardware)
    python3 main.py --dry-run              # Dry-run + BLE (no hardware, simulated I/O)
    python3 main.py --no-ble               # Diagnostic GUI mode without BLE
    python3 main.py --dry-run --ble-only   # Headless: engine + BLE, no GUI (testing/CI)
    python3 main.py --ble-secure           # BLE commands only from a paired phone
"""

import sys
import os
import argparse
import signal
import time

# Parse --dry-run before importing config
parser = argparse.ArgumentParser(description="PPG Signal Simulator for Raspberry Pi 4")
parser.add_argument("--dry-run", action="store_true", help="Run without hardware (simulated I/O)")
parser.add_argument("--ble", action="store_true",
                    help="Deprecated compatibility flag; BLE starts by default")
parser.add_argument("--no-ble", action="store_true",
                    help="Disable the BLE GATT server (diagnostics only)")
parser.add_argument("--ble-only", action="store_true",
                    help="Headless mode: engine + BLE server, no GUI (Ctrl+C to stop)")
# None keeps comm.ble_server.SECURE_WRITES_DEFAULT (currently off).
parser.add_argument("--ble-secure", action=argparse.BooleanOptionalAction, default=None,
                    help="Accept BLE command writes only over an encrypted link, i.e. from "
                         "a phone that has paired with the Pi (docs/ble_protocol.md); "
                         "--no-ble-secure accepts them from any central (current default)")
parser.add_argument("--no-remote", action="store_true",
                    help="Do not start the MQTT remote or the recording upload even when "
                         "~/.config/ppg-simulator/remote.json configures them")
# The pages of ui/pages.py (not imported here: PPG_DRY_RUN must be set before the UI modules load).
parser.add_argument("--page", choices=("Pathology", "Playback", "Neural"),
                    default="Pathology", help="Initial GUI page; output stays off")
args = parser.parse_args()

# One instance per user, in every mode: a dry run still starts the BLE server
# and saves config.json.  Taken before the hardware, BLE and config modules load.
import instance_lock
try:
    instance_lock.acquire()
except instance_lock.AlreadyRunning as exc:
    print(f"ERROR: {exc}. Close it first, or stop it with: "
          "systemctl --user stop ppg-simulator", file=sys.stderr)
    sys.exit(instance_lock.EXIT_ALREADY_RUNNING)

if args.dry_run:
    os.environ["PPG_DRY_RUN"] = "1"

from config import DEVICE_NAME, FIRMWARE_VERSION, FIRMWARE_DATE, DRY_RUN
from comm.logger import log
from config_store import (load_config, save_config, config_from_ppg_params, apply_config_to_params,
                          PRESERVED_KEYS)
from core.interpreter_tuning import freeze_startup_objects, tune_gil_for_io_threads
from core.signal_engine import SignalEngine
from hw.opt101_rx import OPT101Receiver
from ui.ctk_app import CTkApp


def start_ble(engine, enabled=True, secure_writes=None):
    """Create the BLE GATT server and start it if enabled.

    Returns None only when the code cannot be loaded. A failed start keeps the
    server object: Settings shows the error and can retry it.
    secure_writes=None keeps comm.ble_server.SECURE_WRITES_DEFAULT.
    """
    try:
        from comm.ble_server import BleServer
    except ImportError as exc:
        log.error(f"BLE unavailable ({exc}) — install with: pip install -r requirements/ble.txt")
        return None
    ble = BleServer(engine, secure_writes=secure_writes)
    if enabled:
        try:
            ble.start()
        except RuntimeError as exc:
            log.error(f"BLE unavailable: {exc}")
    return ble


def start_internet_links(engine):
    """MQTT remote control and recording upload (docs/remote_mqtt.md); each is None unless configured."""
    if args.no_remote:
        return None, None
    from pathlib import Path
    from comm.mqtt_remote import start_mqtt
    from comm.record_sync import start_sync
    mqtt = start_mqtt(engine)
    sync = start_sync(Path(__file__).resolve().parent / "dataset")
    return mqtt, sync


def stop_internet_links(mqtt, sync):
    from comm.record_sync import stop_sync
    if mqtt is not None:
        mqtt.stop()
    stop_sync(sync)


def save_current_config(engine, language="en", theme="light"):
    try:
        p = engine.params_for_save()   # MAX30102 mode: the user's amplitude, not the preset
        cfg = config_from_ppg_params(p)
        cfg["condition"] = p.condition
        cfg["max30102_mode"] = engine.max30102_mode
        # Settings written directly by the pages (BLE switch, Calibration tolerance).
        saved = load_config()
        cfg["ble_enabled"] = saved.get("ble_enabled", True)
        for key in PRESERVED_KEYS:
            if key in saved:
                cfg[key] = saved[key]
        from ui.i18n import normalise_language
        cfg["language"] = normalise_language(language)
        cfg["theme"] = theme if theme in ("light", "dark") else "light"
        save_config(cfg)
    except Exception as e:
        log.error(f"Failed to save config: {e}")


def main():
    log.info("=" * 50)
    log.info(f"  {DEVICE_NAME} v{FIRMWARE_VERSION}")
    log.info(f"  {FIRMWARE_DATE}")
    log.info(f"  Mode: {'DRY-RUN' if DRY_RUN else 'HARDWARE'}")
    config = load_config()
    log.info("  RX: one OPT101 per LED (IR and RED lanes)")
    log.info("=" * 50)
    tune_gil_for_io_threads()   # before the RX and DAC threads start

    engine = SignalEngine.get_instance()
    engine.begin()

    # Phase 5: OPT101 RX acquisition (Grove ADC 0x08, pins from config.py).
    # RX failure must not block TX/UI — the app degrades to TX-only.
    rx = OPT101Receiver.get_instance()
    if rx.begin():
        rx.start()
    else:
        log.error("RX unavailable — continuing TX-only (no OPT101 acquisition)")
    p = engine.get_ppg_params()
    apply_config_to_params(config, p)
    engine.load_parameters(p)
    engine.set_max30102_mode(config.get("max30102_mode") is True)

    # BLE remote control starts with every normal Pi app launch.  --no-ble is
    # retained only as a recovery/diagnostic escape hatch; --ble remains a
    # harmless compatibility flag for existing launchers.
    ble_server = None
    if not args.no_ble or args.ble_only:
        ble_server = start_ble(engine, args.ble_only or config.get("ble_enabled", True),
                              secure_writes=args.ble_secure)
    mqtt_remote, record_sync = start_internet_links(engine)

    # ─── Headless BLE mode: no GUI, run until interrupted ────────────────────
    if args.ble_only:
        if ble_server is None or ble_server.last_error:
            stop_internet_links(mqtt_remote, record_sync)
            rx.shutdown()
            engine.shutdown()
            sys.exit(1)
        log.info("Headless BLE mode — simulation auto-starts, press Ctrl+C to stop")
        try:
            engine.start_simulation(engine.get_ppg_params().condition)
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            log.info("Interrupted by user")
        finally:
            if ble_server is not None:
                ble_server.stop()
            stop_internet_links(mqtt_remote, record_sync)
            save_current_config(engine, config.get("language", "en"), config.get("theme", "light"))
            rx.shutdown()
            engine.shutdown()
            log.info("Shutdown complete.")
        return

    # ─── Normal GUI mode (BLE enabled by default) ─────────────────────────────
    # Simulation will be started manually via the GUI
    from hw.beeper import HeartBeeper
    beeper = HeartBeeper.get_instance()
    beeper.set_enabled(config.get("beep_enabled", True))
    beeper.start()

    # Initialize UI
    app = CTkApp(language=config.get("language", "en"), theme=config.get("theme", "light"),
                 ble_server=ble_server)
    app.mqtt_remote = mqtt_remote     # ui/remote.py serves the phone on every link it finds on the app
    app._show_frame(args.page)
    frozen, took_s = freeze_startup_objects()    # the GUI is built: later full GC passes skip it
    log.info(f"GC: {frozen} start-up objects frozen ({took_s * 1000:.0f} ms, output still off)")

    # Do not let SIGINT/SIGTERM raise KeyboardInterrupt in the middle of a Tk
    # widget callback.  The handler only flips a Python flag; the regular 40 ms
    # UI tick then performs the same orderly shutdown as the window close button.
    def request_gui_shutdown(_signum, _frame):
        app.request_shutdown()

    signal.signal(signal.SIGINT, request_gui_shutdown)
    signal.signal(signal.SIGTERM, request_gui_shutdown)

    try:
        app.mainloop()
    except KeyboardInterrupt:
        log.info("Interrupted by user")
    finally:
        if ble_server is not None:
            ble_server.stop()
        stop_internet_links(mqtt_remote, record_sync)
        save_current_config(engine, app.language, app.theme)
        beeper.stop()
        rx.shutdown()
        engine.shutdown()
        log.info("Shutdown complete.")


if __name__ == "__main__":
    main()
