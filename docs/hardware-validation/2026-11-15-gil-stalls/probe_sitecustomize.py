"""Temporary timing probe for the PPG app (loaded via PYTHONPATH, never part of the repo).

Logs every 10 s to ~/.cache/ppg-tools/probe.log: RX inter-sample gaps, acquisition timing, DAC call timing,
engine Lost, per-thread CPU, CPU clock/temperature. A watchdog thread dumps every thread's stack (faulthandler,
C thread, no GIL needed) whenever it could not get the GIL back for 45 ms.
"""
import os
import sys

_ON = "/main.py" in open("/proc/self/cmdline", "rb").read().decode(errors="replace").replace("\0", " ")
if _ON and os.environ.get("PPG_PROBE", "1") != "0":
    import faulthandler
    import threading
    import time

    LOG = os.path.expanduser("~/.cache/ppg-tools/probe.log")
    DUMP = os.path.expanduser("~/.cache/ppg-tools/probe_dumps.log")
    WATCHDOG = os.environ.get("PPG_PROBE_WATCHDOG", "1") != "0"
    ARM_S = 0.045
    MAX_DUMPS = 400
    CLK = os.sysconf("SC_CLK_TCK")
    _log = open(LOG, "a", buffering=1)
    _stats = {}
    _slock = threading.Lock()

    def _bump(key, value):
        with _slock:
            if value > _stats.get(key, 0.0):
                _stats[key] = value

    def _count(key, n=1):
        with _slock:
            _stats[key] = _stats.get(key, 0) + n

    def _take():
        global _stats
        with _slock:
            out, _stats = _stats, {}
        return out

    def _read(path):
        try:
            with open(path) as f:
                return f.read().strip()
        except OSError:
            return "?"

    def _thread_cpu():
        out = {}
        for tid in os.listdir("/proc/self/task"):
            try:
                with open(f"/proc/self/task/{tid}/stat") as f:
                    fields = f.read().rsplit(")", 1)[1].split()
                out[int(tid)] = int(fields[11]) + int(fields[12])
            except (OSError, IndexError, ValueError):
                pass
        return out

    def _wrap_receiver(rx):
        orig = rx._acquire_once
        last = [None]

        def acquire_once():
            t0 = time.perf_counter()
            if last[0] is not None:
                _bump("rx_call_gap", t0 - last[0])
            last[0] = t0
            orig()
            _bump("rx_call_dur", time.perf_counter() - t0)
        rx._acquire_once = acquire_once
        adc = rx._adc
        oread = adc.read_raw

        def read_raw(ch):
            t0 = time.perf_counter()
            try:
                return oread(ch)
            finally:
                _bump("adc_read", time.perf_counter() - t0)
        adc.read_raw = read_raw

    def _wrap_dac(engine):
        dm = engine.dac_manager
        orig = dm.set_values
        last = [None]

        def set_values(*a, **k):
            t0 = time.perf_counter()
            if last[0] is not None:
                _bump("dac_gap", t0 - last[0])
            last[0] = t0
            try:
                return orig(*a, **k)
            finally:
                _bump("dac_dur", time.perf_counter() - t0)
        dm.set_values = set_values

    def _watchdog():
        f = open(DUMP, "a", buffering=1)
        dumps = 0
        while True:
            armed = WATCHDOG and dumps < MAX_DUMPS
            if armed:
                faulthandler.dump_traceback_later(ARM_S, repeat=False, file=f)
            t0 = time.perf_counter()
            time.sleep(0.005)
            late = time.perf_counter() - t0 - 0.005
            if armed:
                faulthandler.cancel_dump_traceback_later()
            _bump("wd_late", late)
            if late > 0.020:
                _count("wd_late>20")
            if late > ARM_S - 0.005:
                dumps += 1
                f.write(f"=== dump {dumps} at {time.monotonic():.3f} late {late*1000:.1f} ms\n")

    import gc
    _gc = {}            # GIL-protected only: never take a lock inside a GC callback
    _gc_t0 = [0.0]

    def _gc_cb(phase, info):
        if phase == "start":
            _gc_t0[0] = time.perf_counter()
            return
        dur = time.perf_counter() - _gc_t0[0]
        g = info["generation"]
        n, mx, tot = _gc.get(g, (0, 0.0, 0.0))
        _gc[g] = (n + 1, max(mx, dur), tot + dur)

    gc.callbacks.append(_gc_cb)
    LIGHT = os.environ.get("PPG_PROBE_LIGHT", "0") == "1"
    if os.environ.get("PPG_PROBE_SWITCH"):
        sys.setswitchinterval(float(os.environ["PPG_PROBE_SWITCH"]))
    FREEZE_AFTER = float(os.environ.get("PPG_PROBE_FREEZE", "0"))   # >0: gc.freeze() that many s after start

    def _main():
        rx = engine = None
        while rx is None or engine is None:
            time.sleep(0.5)
            m = sys.modules.get("hw.opt101_rx")
            if m and m.OPT101Receiver._instance is not None and m.OPT101Receiver._instance._adc is not None:
                rx = m.OPT101Receiver._instance
            e = sys.modules.get("core.signal_engine")
            if e and e.SignalEngine._instance is not None:
                engine = e.SignalEngine._instance
        if os.environ.get("PPG_PROBE_DACLIMIT") == "1":
            se = sys.modules["core.signal_engine"]
            base = se.FixedRateTicker

            class TimeMatchedTicker(base):
                __slots__ = ()

                def __init__(self, period_s, now, period_catch_up_limit=None):
                    if period_catch_up_limit is None:
                        period_catch_up_limit = (max(4, round(0.04 / period_s)) if os.environ.get("PPG_PROBE_DACMATCH", "1") == "1" else 4)
                    super().__init__(period_s, now, period_catch_up_limit)

                def due(self, now):
                    owed = int((now - self._next_deadline) / self._period) + 1 if now >= self._next_deadline else 0
                    ticks = base.due(self, now)
                    tag = "dac" if self._period < 0.009 else "gen"
                    if owed > ticks:
                        _count(f"{tag}_dropped_periods", owed - ticks)
                        _count(f"{tag}_resets")
                    if owed:
                        _bump(f"{tag}_max_owed", float(owed))
                    return ticks
            se.FixedRateTicker = TimeMatchedTicker
            _log.write("   DAC ticker catch-up matched to 40 ms\n")
        if os.environ.get("PPG_PROBE_NORR") == "1":
            rm = sys.modules["ui.rx_monitor"]
            from core.rx_resp_rate import RxRespRate
            rm.estimate_rx_rr = lambda *a, **k: RxRespRate(reason="unclear")
            _log.write("   RR estimate stubbed out (A/B only)\n")
        if os.environ.get("PPG_PROBE_RRTIME") == "1":
            rm = sys.modules["ui.rx_monitor"]
            orig_rr = rm.estimate_rx_rr

            def timed_rr(*a, **k):
                w0, c0 = time.perf_counter(), time.thread_time()
                try:
                    return orig_rr(*a, **k)
                finally:
                    w, c = time.perf_counter() - w0, time.thread_time() - c0
                    _log.write(f"   RR call wall={w*1000:.0f} ms cpu={c*1000:.0f} ms n={len(a[0]) if a else '?'}\n")
            rm.estimate_rx_rr = timed_rr
        if not LIGHT:
            _wrap_receiver(rx)
            _wrap_dac(engine)
            threading.Thread(target=_watchdog, daemon=True, name="GILProbe").start()
        _log.write(f"--- probe start {time.strftime('%H:%M:%S')} switchinterval={sys.getswitchinterval()} light={LIGHT} freeze_after={FREEZE_AFTER}\n")
        prev_cpu, prev_t = _thread_cpu(), time.monotonic()
        prev_lost = engine.get_stats()["dropped_samples"]
        started = time.monotonic()
        frozen = False
        _log.write(f"   objs at start={len(gc.get_objects())}\n")
        while True:
            time.sleep(10.0)
            if FREEZE_AFTER > 0 and not frozen and time.monotonic() - started >= FREEZE_AFTER:
                t0 = time.perf_counter()
                gc.collect()
                t1 = time.perf_counter()
                gc.freeze()
                frozen = True
                _log.write(f"   gc.collect {1000*(t1-t0):.0f} ms, freeze {1000*(time.perf_counter()-t1):.1f} ms, "
                           f"frozen={gc.get_freeze_count()}\n")
            gcs = dict(_gc)
            _gc.clear()
            gtxt = " ".join(f"g{g}:n={n},max={mx*1000:.1f},tot={tot*1000:.0f}" for g, (n, mx, tot) in sorted(gcs.items()))
            _log.write(f"   gc[{gtxt}] counts={gc.get_count()} thr={gc.get_threshold()} "
                       f"frozen={gc.get_freeze_count()}\n")
            now = time.monotonic()
            st = _take()
            cpu = _thread_cpu()
            names = {t.native_id: t.name for t in threading.enumerate()}
            dt = now - prev_t
            per = sorted(((cpu.get(t, 0) - prev_cpu.get(t, 0)) / CLK / dt * 100, names.get(t, str(t)))
                         for t in cpu)
            prev_cpu, prev_t = cpu, now
            gaps = []
            for ch in rx.enabled_channels:
                s = [x.timestamp for x in rx.get_samples_since(ch, now - 10.0)]
                d = [b - a for a, b in zip(s, s[1:])]
                gaps.append(f"A{ch} n={len(s)} max={max(d)*1000 if d else 0:.0f}ms >50ms={sum(x > 0.05 for x in d)}")
            stats = engine.get_stats()
            lost = stats["dropped_samples"]
            ms = {k: (f"{v*1000:.1f}" if isinstance(v, float) else str(v)) for k, v in st.items()}
            cpus = " ".join(f"{n}:{p:.0f}" for p, n in reversed(per) if p >= 0.5)
            _log.write(
                f"{time.strftime('%H:%M:%S')} RX[{'; '.join(gaps)}] lost+={lost - prev_lost} lost={lost} "
                f"fill={stats['buffer_fill']} running={engine.is_running} ms={ms} "
                f"cpu%[{cpus}] freq={_read('/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq')} "
                f"temp={_read('/sys/class/thermal/thermal_zone0/temp')} "
                f"thr={_read('/sys/devices/platform/soc/soc:firmware/get_throttled')}\n")
            prev_lost = lost
            idents = " ".join(f"{t.name}=0x{t.ident:x}" for t in threading.enumerate())
            _log.write(f"   threads {idents}\n")

    threading.Thread(target=_main, daemon=True, name="Probe").start()
