"""max30102_flicker.py — on/off writer of the MAX30102 mode (config.MAX30102_*).

The LED DACs (IR 0x61 and RED 0x60) are written by one process on one schedule (FlickerPair), MAX30102_WRITE_HZ
toggles a second, alternating 0 and each LED's PPG on-level, at regular times: the toggle frequency has to stay where config puts it (away from multiples of the sensor sample
rate). Bench, 23 Nov 2026, 75 bpm: a Python thread inside the app could not keep the write times regular
(interval sd 100-130 us, gaps up to 12 ms; the sensor read NO SIGNAL), while a process of its own pacing
1500 writes/s read 20/20 seconds OK. On the hardware the writer is therefore this file run as a separate
process (FlickerProcess); ThreadFlicker does the same in the engine's DAC thread for dry runs and tests.

Process protocol: stdin carries the on-levels as decimal DAC codes, one line per update with one code per DAC. A line "q" or the end
of stdin (the app exited) stops it: its LED is parked at 0 and one line "writes <n> errors <n> seconds <s>"
is printed. SIGTERM (systemd stopping the app's unit signals every process in it) ends it the same way.
Arguments: <i2c bus> <DAC address>[,<DAC address>...] <toggles per second> <peak code>.
"""
import os
import signal
import subprocess
import sys
import time

SPIN_S = 0.0002        # spin the last 200 us before a deadline: sleep alone overshoots by ~100 us
STALL_PERIODS = 4      # behind by more than this: start the schedule again instead of a burst
STOP_TIMEOUT_S = 1.0   # the process answers "q" within one write; SignalEngine joins its thread for 2 s

# The same writer compiled (hw/native/max30102_flicker.cpp, `make -C hw/native`): same arguments, protocol, schedule
# and I2C transaction, without the interpreter in the timing loop. FlickerProcess starts it when it is built and newer
# than its source, else this file; PPG_FLICKER_NATIVE=0 forces this file.
NATIVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "native")
NATIVE_BINARY = os.path.join(NATIVE_DIR, "max30102_flicker")
NATIVE_SOURCE = os.path.join(NATIVE_DIR, "max30102_flicker.cpp")


def native_writer():
    """Path of the built native writer, or None (not built, older than its source, or disabled)."""
    if os.environ.get("PPG_FLICKER_NATIVE", "1") == "0":
        return None
    try:
        if not os.access(NATIVE_BINARY, os.X_OK):
            return None
        if os.path.exists(NATIVE_SOURCE) and os.path.getmtime(NATIVE_BINARY) < os.path.getmtime(NATIVE_SOURCE):
            return None     # a stale build: the source changed since it was compiled
    except OSError:
        return None
    return NATIVE_BINARY


def run(write, read_levels, rate_hz, peak, width=1, clock=time.perf_counter, sleep=time.sleep):
    """Toggle until read_levels() returns None. read_levels() returns new rows of `width` on-levels (may be empty);
    write(codes) writes one code per DAC, in order, on every toggle: all DACs share the one schedule."""
    period = 1.0 / rate_hz
    level, off, on, toggles = (0,) * width, (0,) * width, False, 0
    deadline = clock()
    while True:
        levels = read_levels()
        if levels is None:
            break
        if levels:
            level = tuple(max(0, min(peak, int(v))) for v in levels[-1])
        wait = deadline - clock()
        if wait > SPIN_S:
            sleep(wait - SPIN_S)
        while clock() < deadline:
            pass
        deadline += period
        if clock() - deadline > STALL_PERIODS * period:
            deadline = clock() + period
        on = not on
        write(level if on else off)
        toggles += 1
    return toggles


def _stdin_levels(fd, width=1):
    """Non-blocking reader of level rows; only complete lines count, the newest row is what run() uses."""
    os.set_blocking(fd, False)
    pending = b""

    def read_levels():
        nonlocal pending
        try:
            chunk = os.read(fd, 4096)
        except BlockingIOError:
            return []
        if not chunk:
            return None
        pending += chunk
        *lines, pending = pending.split(b"\n")
        if len(pending) > 65536:
            raise ValueError("no newline in 64 KiB: not the app's protocol")
        levels = []
        for line in lines:
            line = line.strip()
            if line == b"q":
                return None
            if line:
                row = tuple(int(v) for v in line.split())
                if len(row) != width:
                    raise ValueError(f"expected {width} levels per line, got {len(row)}")
                levels.append(row)
        return levels

    return read_levels


def _terminate(signum, frame):
    raise SystemExit(0)   # unwinds through main()'s finally: DACs parked, counts printed


def main(argv):
    from smbus2 import SMBus
    signal.signal(signal.SIGTERM, _terminate)
    bus_number, rate_hz, peak = int(argv[1]), float(argv[3]), int(argv[4])
    addresses = [int(a, 0) for a in argv[2].split(",")]
    errors = 0
    started = time.monotonic()
    with SMBus(bus_number) as bus:
        def write(codes):
            nonlocal errors
            for address, code in zip(addresses, codes):
                try:   # MCP4725 fast-mode write: [0 0 PD1 PD0 D11..D8] [D7..D0], PD = 00 (normal)
                    bus.write_byte_data(address, (code >> 8) & 0x0F, code & 0xFF)
                except OSError:
                    errors += 1
        toggles = 0
        try:
            toggles = run(write, _stdin_levels(sys.stdin.fileno(), len(addresses)), rate_hz, peak, len(addresses))
        finally:
            write((0,) * len(addresses))
            print(f"writes {toggles * len(addresses)} errors {errors} seconds {time.monotonic() - started:.1f}",
                  flush=True)
    return 0


class FlickerProcess:
    """App side of the writer process. One instance per run of the MAX30102 output."""

    def __init__(self, bus_number, address, rate_hz, peak):
        """address: one DAC address, or several that the process writes on one schedule (set_level takes a code
        per address, in the same order)."""
        native = native_writer()
        self.native = native is not None
        program = [native] if native else [sys.executable, os.path.abspath(__file__)]
        addresses = address if isinstance(address, (tuple, list)) else (address,)
        self._proc = subprocess.Popen(
            [*program, str(bus_number), ",".join(hex(a) for a in addresses), str(rate_hz), str(peak)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self._last = None
        self.failed = False

    def set_level(self, code):
        """code: one int, or one per address."""
        if code == self._last or self.failed:
            return
        try:
            line = " ".join(str(int(c)) for c in code) if isinstance(code, (tuple, list)) else str(int(code))
            self._proc.stdin.write(line + "\n")
            self._proc.stdin.flush()
            self._last = code
        except (BrokenPipeError, OSError, ValueError):
            self.failed = True   # the process is gone: stop() reports it

    def service(self):
        """Nothing to do in the app thread; the process keeps its own time."""
        return False

    def stop(self):
        """Stop the process; returns (writes, errors, exit status)."""
        try:
            self._proc.stdin.write("q\n")   # communicate() flushes and closes stdin
        except (BrokenPipeError, OSError, ValueError):
            pass
        try:
            out, _ = self._proc.communicate(timeout=STOP_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            out, _ = self._proc.communicate()
        writes = errors = 0
        fields = (out or "").split()
        if len(fields) >= 4 and fields[0] == "writes":
            writes, errors = int(fields[1]), int(fields[3])
        return writes, errors, self._proc.returncode


class FlickerPair:
    """The MAX30102 output: one writer process for the LEDs, IR and RED on one schedule.

    One bus carries one transaction at a time. Two writer processes, one per LED, each waited for the other's
    transactions and shifted its own write times: both MAX30102 receivers lost the pulse, while each LED alone was
    read (bench, 4 Dec 2026). One process writes IR then RED on every toggle, so each DAC keeps a fixed offset."""

    def __init__(self, process, lanes):
        self._proc, self._lanes = process, lanes      # lanes: indices into (ir, red) that the process writes
        self.native = process.native

    @classmethod
    def start(cls, bus_number, ir_address, red_address, rate_hz, peak, leds="both"):
        """leds: "both" (the mode), or "ir" / "red" for a bench check of the light one sensor gets from the other LED
        (env PPG_MAX30102_LEDS in the engine); the LED left out is not written and stays at 0."""
        lanes = {"both": (0, 1), "ir": (0,), "red": (1,)}.get(leds)
        if lanes is None:
            raise ValueError(f"leds must be both, ir or red, not {leds!r}")
        addresses = tuple((ir_address, red_address)[i] for i in lanes)
        return cls(FlickerProcess(bus_number, addresses, rate_hz, peak), lanes)

    @property
    def failed(self):
        return self._proc.failed

    def set_levels(self, ir_code, red_code):
        codes = (ir_code, red_code)
        self._proc.set_level(tuple(codes[i] for i in self._lanes))

    def service(self):
        """Nothing to do in the app thread; the process keeps its own time."""
        return False

    def stop(self):
        """Stop the process; returns (writes summed over the DACs, errors, exit status)."""
        return self._proc.stop()


class ThreadFlicker:
    """Same output from the engine's DAC thread, without a process: dry runs and tests. Both LEDs toggle together."""

    def __init__(self, dac_manager, rate_hz, peak, ticker):
        self._dac, self._peak, self._ticker = dac_manager, peak, ticker
        self._ir_level = self._red_level = 0
        self._on, self.writes = False, 0
        self.failed = False

    def set_levels(self, ir_code, red_code):
        self._ir_level = max(0, min(self._peak, int(ir_code)))
        self._red_level = max(0, min(self._peak, int(red_code)))

    def service(self):
        """Write one toggle if it is due; returns True when it wrote."""
        if not self._ticker.due(time.perf_counter()):
            return False
        self._on = not self._on
        self._dac.set_values(self._ir_level if self._on else 0, self._red_level if self._on else 0)
        self.writes += 2
        return True

    def stop(self):
        return self.writes, 0, 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
