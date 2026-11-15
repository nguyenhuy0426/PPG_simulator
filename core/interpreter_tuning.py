"""CPython settings that keep the real-time I/O threads (OPT101Rx, SignalDAC) on schedule beside the Tk GUI.

All app threads share one GIL. Two interpreter defaults starved the I/O threads on the Pi 4 with the GUI on the
Classic page (measured 2026-11-15, HR 91, pulse tone on; docs/hardware-validation/2026-11-15-gil-stalls):

* Every I2C syscall releases the GIL, and getting it back while a CPU-bound thread (the Tk thread, the RX
  respiratory-rate worker) runs waits up to one switch interval, 5 ms by default. One DAC sample is four such
  syscalls (I2C_SLAVE ioctl + write per MCP4725), one RX tick four more. RX ran at ~86 Hz instead of 100 and
  the DAC fell behind its 200 Hz ticks until the ring overflowed (engine "Lost"). At 0.5 ms RX reads 96-100 Hz.
* A full (generation 2) collection of the cyclic GC holds the GIL for its whole pass: 47-86 ms over the
  ~43 000 objects that exist after the GUI is built, 1-3 times per 10 s, triggered by whichever thread
  allocates (mostly the Tk thread drawing traces). Those were the RX holes over 50 ms. Freezing the start-up
  objects (one 44 ms pass, output still off) leaves later full collections only the newer ones: 8-26 ms.
"""
import gc
import sys
import time

GIL_SWITCH_INTERVAL_S = 0.0005


def tune_gil_for_io_threads():
    """Let a thread returning from an I2C syscall get the GIL back within ~0.5 ms instead of ~5 ms."""
    sys.setswitchinterval(GIL_SWITCH_INTERVAL_S)


def freeze_startup_objects():
    """Collect once, then move every surviving object to the permanent generation that later collections skip.

    Call after start-up has built its long-lived objects (engine, receiver, GUI). Frozen objects are never
    collected: one that becomes cyclic garbage later stays allocated, which is acceptable for widgets built once.
    Returns (objects frozen, seconds the one-off collection held the GIL).
    """
    start = time.perf_counter()
    gc.collect()
    gc.freeze()
    return gc.get_freeze_count(), time.perf_counter() - start
