"""Measurement probe for the PPG app (loaded only through PYTHONPATH by tools/run_app.sh; never part of the app).

Always (negligible cost): every 30 s, writes the Python thread map {native_id: name} to ~/.cache/ppg-perf/threads.json
and one line of gc counters, object count and RSS to ~/.cache/ppg-perf/probe.log.

PPG_PERF_SAMPLE_HZ=<hz>: stack sampler. A daemon thread reads sys._current_frames() at that rate and counts, per thread
name, the innermost app frame (file:function) and the whole leaf frame; the counts go to ~/.cache/ppg-perf/stacks.json
every 60 s. It takes the GIL for each sample, so it perturbs timing: profile runs only.

PPG_PERF_TRACEMALLOC=<s>: tracemalloc with 1 frame from start; every <s> seconds the 25 source lines whose allocated
size grew the most since the first snapshot go to probe.log. Slows allocation: leak-hunt runs only.

PPG_PERF_DACTIME=1: time stamp each DAC tick (a sample taken from the ring by SignalEngine._pop_dac_sample, Classic and
MAX30102 mode alike); every 30 s the interval statistics and the engine's ring counters go to probe.log.

PPG_PERF_RXTIME=1: every 30 s, per OPT101 lane, the reads of the last 30 s from the app's own receiver buffers: count,
rate, gaps over 50 ms, longest gap, and the receiver's error / invalid / saturated counters and status.
PPG_PERF_PAGETIME=1: time every page switch (CTkApp._show_frame): the call itself, and the time until the window has
settled (no <Configure> event for two idle passes in a row), with the Configure count; a cProfile of the Tk thread over
that span is written to ~/.cache/ppg-perf/pages.prof.txt (top 30 by cumulative time per switch).
"""
import os
import sys

_CMD = open("/proc/self/cmdline", "rb").read().decode(errors="replace").replace("\0", " ")
if "/main.py" in _CMD and os.environ.get("PPG_PERF_PROBE", "1") != "0":
    import gc
    import json
    import threading
    import time
    from collections import Counter

    _T_LOAD = time.monotonic()
    DIR = os.path.expanduser("~/.cache/ppg-perf")
    os.makedirs(DIR, exist_ok=True)
    _log = open(os.path.join(DIR, "probe.log"), "a", buffering=1)
    SAMPLE_HZ = float(os.environ.get("PPG_PERF_SAMPLE_HZ", "0"))
    TRACE_S = float(os.environ.get("PPG_PERF_TRACEMALLOC", "0"))
    APP_ROOT = os.path.dirname(os.path.abspath(sys.argv[0])) if sys.argv and sys.argv[0] else ""
    if TRACE_S > 0:
        import tracemalloc
        tracemalloc.start(1)

    def _rss_kb():
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
        return -1

    def _names():
        return {str(t.native_id): t.name for t in threading.enumerate() if t.native_id is not None}

    _stacks = {}
    _slock = threading.Lock()

    def _sampler():
        period = 1.0 / SAMPLE_HZ
        me = threading.get_ident()
        names = {}
        nxt = time.perf_counter()
        n = 0
        while True:
            nxt += period
            time.sleep(max(0.0, nxt - time.perf_counter()))
            if n % 200 == 0:
                names = {t.ident: t.name for t in threading.enumerate()}
            n += 1
            frames = sys._current_frames()
            with _slock:
                for ident, frame in frames.items():
                    if ident == me:
                        continue
                    name = names.get(ident, str(ident))
                    leaf = f"{os.path.basename(frame.f_code.co_filename)}:{frame.f_code.co_name}"
                    app = None
                    f = frame
                    while f is not None:
                        fn = f.f_code.co_filename
                        if APP_ROOT and fn.startswith(APP_ROOT) and "/.venv/" not in fn:
                            app = f"{os.path.relpath(fn, APP_ROOT)}:{f.f_code.co_name}:{f.f_lineno}"
                            break
                        f = f.f_back
                    d = _stacks.setdefault(name, {"n": 0, "leaf": Counter(), "app": Counter()})
                    d["n"] += 1
                    d["leaf"][leaf] += 1
                    d["app"][app or "-"] += 1
            del frames

    def _dump_stacks():
        with _slock:
            out = {k: {"n": v["n"], "leaf": v["leaf"].most_common(15), "app": v["app"].most_common(25)}
                   for k, v in _stacks.items()}
        tmp = os.path.join(DIR, "stacks.json.tmp")
        with open(tmp, "w") as f:
            json.dump({"hz": SAMPLE_HZ, "t": time.time(), "threads": out}, f)
        os.replace(tmp, os.path.join(DIR, "stacks.json"))

    DACTIME = os.environ.get("PPG_PERF_DACTIME", "0") == "1"
    _dac_t = []          # perf_counter of each DAC tick that took a sample from the ring (SignalDAC thread only)

    def _wrap_dac_ticks():
        """PPG_PERF_DACTIME=1: time stamp every successful SignalEngine._pop_dac_sample (one per DAC tick, both modes)."""
        while True:
            m = sys.modules.get("core.signal_engine")
            if m and m.SignalEngine._instance is not None:
                engine = m.SignalEngine._instance
                break
            time.sleep(0.5)
        orig = engine._pop_dac_sample
        append, clock = _dac_t.append, time.perf_counter

        def pop():
            s = orig()
            if s is not None:
                append(clock())
            return s
        engine._pop_dac_sample = pop
        return engine

    def _dac_report(engine):
        stamps = list(_dac_t)
        del _dac_t[:len(stamps)]
        if len(stamps) < 3:
            return
        d = [b - a for a, b in zip(stamps, stamps[1:])]
        d.sort()
        n = len(d)
        mean = sum(d) / n
        sd = (sum((x - mean) ** 2 for x in d) / n) ** 0.5
        st = engine.get_stats()
        _log.write(json.dumps({"t": round(time.time(), 1), "dac_ticks": len(stamps), "mean_ms": round(mean * 1e3, 4),
                               "sd_ms": round(sd * 1e3, 4), "p50_ms": round(d[n // 2] * 1e3, 4),
                               "p99_ms": round(d[int(n * .99)] * 1e3, 4), "max_ms": round(d[-1] * 1e3, 3),
                               "over_2p": sum(1 for x in d if x > 2 * mean), "stats": st}) + "\n")

    RXTIME = os.environ.get("PPG_PERF_RXTIME", "0") == "1"

    def _rx_report():
        m = sys.modules.get("hw.opt101_rx")
        rx = m.OPT101Receiver._instance if m else None
        if rx is None:
            return
        now = time.monotonic()
        out = {"t": round(time.time(), 1), "rx_running": rx.is_running}
        for name, ch in (("IR", 4), ("RED", 0)):
            ts = [s.timestamp for s in rx.get_samples_since(ch, now - 30.0)]
            gaps = [b - a for a, b in zip(ts, ts[1:])]
            out[name] = {"n": len(ts), "rate_hz": round((len(ts) - 1) / (ts[-1] - ts[0]), 2) if len(ts) > 2 else None,
                         "gaps_over_50ms": sum(1 for g in gaps if g > 0.05),
                         "max_gap_ms": round(max(gaps) * 1000, 1) if gaps else None,
                         "errors": rx.error_count(ch), "invalid": rx.invalid_count(ch),
                         "saturated": rx.saturation_count(ch), "status": rx.channel_status(ch)}
        _log.write(json.dumps(out) + "\n")

    PAGETIME = os.environ.get("PPG_PERF_PAGETIME", "0") == "1"

    def _wrap_pages():
        """PPG_PERF_PAGETIME=1: patch CTkApp._show_frame before the app class is used (runs at import of ui.ctk_app)."""
        import cProfile
        import io
        import pstats
        from ui import ctk_app
        original = ctk_app.CTkApp._show_frame
        prof_out = open(os.path.join(DIR, "pages.prof.txt"), "a", buffering=1)
        state = {"configures": 0, "bound": False}

        def show(self, name):
            if not state["bound"]:
                self.bind_all("<Configure>", lambda _e: state.__setitem__("configures", state["configures"] + 1),
                              add="+")
                state["bound"] = True
            if self.active_frame is self.frames.get(name):
                return original(self, name)
            prev = next((k for k, v in self.frames.items() if v is self.active_frame), None)
            prof = cProfile.Profile()
            t0 = time.perf_counter()
            cpu0, pcpu0 = time.thread_time(), time.process_time()
            c0 = state["configures"]
            prof.enable()
            original(self, name)
            t_call = time.perf_counter() - t0
            seen = {"c": state["configures"], "quiet": 0, "last": time.perf_counter()}

            def check():
                now = time.perf_counter()
                if state["configures"] != seen["c"]:
                    seen.update(c=state["configures"], quiet=0, last=now)
                else:
                    seen["quiet"] += 1
                if seen["quiet"] < 2 and now - t0 < 10:
                    self.after(1, lambda: self.after_idle(check))
                    return
                prof.disable()
                settle = seen["last"] - t0
                _log.write(json.dumps({"t": round(time.time(), 1), "page_switch": f"{prev}->{name}",
                                       "call_ms": round(t_call * 1e3, 1), "settle_ms": round(settle * 1e3, 1),
                                       "configures": state["configures"] - c0,
                                       "tk_cpu_ms": round((time.thread_time() - cpu0) * 1e3, 1),
                                       "process_cpu_ms": round((time.process_time() - pcpu0) * 1e3, 1),
                                       "wall_ms": round((time.perf_counter() - t0) * 1e3, 1)}) + "\n")
                buf = io.StringIO()
                pstats.Stats(prof, stream=buf).sort_stats("cumulative").print_stats(30)
                prof_out.write(f"=== {prev}->{name} call {t_call * 1e3:.1f} ms settle {settle * 1e3:.1f} ms\n")
                prof_out.write(buf.getvalue())

            self.after_idle(check)

        ctk_app.CTkApp._show_frame = show
        opener = ctk_app.CTkApp.open_signal_setup

        def open_setup(self):
            t0 = time.perf_counter()
            cpu0 = time.thread_time()
            opener(self)
            t_call = time.perf_counter() - t0
            seen = {"c": state["configures"], "quiet": 0, "last": time.perf_counter()}

            def check():
                now = time.perf_counter()
                if state["configures"] != seen["c"]:
                    seen.update(c=state["configures"], quiet=0, last=now)
                else:
                    seen["quiet"] += 1
                if seen["quiet"] < 2 and now - t0 < 10:
                    self.after(1, lambda: self.after_idle(check))
                    return
                _log.write(json.dumps({"t": round(time.time(), 1), "open_signal_setup": True,
                                       "call_ms": round(t_call * 1e3, 1),
                                       "settle_ms": round((seen["last"] - t0) * 1e3, 1),
                                       "tk_cpu_ms": round((time.thread_time() - cpu0) * 1e3, 1)}) + "\n")
            self.after_idle(check)

        ctk_app.CTkApp.open_signal_setup = open_setup
        warmup = sys.modules.get("ui.warmup")
        if warmup is not None:
            step_next = warmup.Warmup._next

            def logged_next(self):
                left = len(self._steps)
                step_next(self)
                _log.write(json.dumps({"t": round(time.time(), 1), "warmup_steps_left": left,
                                       "since_start_s": round(time.monotonic() - _T_LOAD, 2),
                                       "done": self.done}) + "\n")
            warmup.Warmup._next = logged_next

    if PAGETIME:
        import importlib.abc
        import importlib.machinery

        class _PageHook(importlib.abc.MetaPathFinder):
            """Patch ui.ctk_app right after it is imported, before main.py builds the window."""
            def find_spec(self, fullname, path, target=None):
                if fullname != "ui.ctk_app":
                    return None
                sys.meta_path.remove(self)
                spec = importlib.machinery.PathFinder.find_spec(fullname, path)
                loader = spec.loader
                exec_module = loader.exec_module

                def run(module):
                    exec_module(module)
                    sys.modules[fullname] = module
                    _wrap_pages()
                loader.exec_module = run
                return spec

        sys.meta_path.insert(0, _PageHook())

    def _main():
        time.sleep(5)
        dac_engine = _wrap_dac_ticks() if DACTIME else None
        base = tracemalloc.take_snapshot() if TRACE_S > 0 else None
        last_trace = time.monotonic()
        _log.write(f"--- probe {time.strftime('%Y-%m-%d %H:%M:%S')} pid={os.getpid()} sample_hz={SAMPLE_HZ} "
                   f"tracemalloc={TRACE_S}\n")
        if SAMPLE_HZ > 0:
            threading.Thread(target=_sampler, daemon=True, name="PerfSampler").start()
        tick = 0
        while True:
            names = _names()
            tmp = os.path.join(DIR, "threads.json.tmp")
            with open(tmp, "w") as f:
                json.dump(names, f)
            os.replace(tmp, os.path.join(DIR, "threads.json"))
            if tick % 2 == 0:
                c = gc.get_count()
                st = gc.get_stats()
                _log.write(json.dumps({"t": round(time.time(), 1), "rss_kb": _rss_kb(), "objs": len(gc.get_objects()),
                                       "gc_count": c, "collections": [s["collections"] for s in st],
                                       "threads": len(names)}) + "\n")
            if SAMPLE_HZ > 0:
                _dump_stacks()
            if dac_engine is not None:
                _dac_report(dac_engine)
            if RXTIME:
                _rx_report()
            if base is not None and time.monotonic() - last_trace >= TRACE_S:
                last_trace = time.monotonic()
                snap = tracemalloc.take_snapshot()
                top = snap.compare_to(base, "lineno")[:25]
                cur, peak = tracemalloc.get_traced_memory()
                _log.write(f"=== tracemalloc {time.strftime('%H:%M:%S')} traced={cur//1024} KiB peak={peak//1024} KiB\n")
                for s in top:
                    _log.write(f"   {s.size_diff/1024:+9.1f} KiB {s.count_diff:+7d} blk  {s.traceback}\n")
            tick += 1
            time.sleep(30)

    threading.Thread(target=_main, daemon=True, name="PerfProbe").start()
