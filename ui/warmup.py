"""Lay out the hidden pages and the Settings window once after start-up, out of sight.

Every page is built at start-up, but Tk lays a widget out and creates its X window only when it is first mapped.
On the Pi 4 (CustomTkinter 6.0, about 150 widgets per page) that first showing took 2.0-2.7 s per page before the
page was complete, and the first Settings open 7.3 s (1.6 s of it blocking); every later showing took 0.04-0.22 s
(docs/hardware-validation/2026-11-29-system-test, page switching). The warm-up does that first layout in the
background, one step at a time after the previous one has settled, so the user's first visit costs what a later
visit does.

A step is a pair of callables: begin() starts the work (a page is gridded under the page on show), end() undoes what
must not stay (that page is removed from the grid again). The step has settled when two idle passes in a row see no
<Configure> event anywhere in the application; MAX_STEP_S bounds a step whose layout never settles.
"""
import time

SETTLE_QUIET_PASSES = 2     # idle passes in a row without a <Configure> event
STEP_GAP_MS = 150           # breathing room for user input between two steps
MAX_STEP_S = 10.0


class Warmup:
    def __init__(self, root, steps):
        self.root = root
        self._steps = list(steps)
        self._configures = 0
        self._job = None
        self._cancelled = False
        self._step = None
        self.done = False
        root.bind_all("<Configure>", self._count, add="+")

    def _count(self, _event=None):
        self._configures += 1

    def start(self, delay_ms=0):
        self._job = self.root.after(delay_ms, self._next)

    def cancel(self):
        """Stop at once; the step in progress is undone (its end() runs)."""
        self._cancelled = True
        if self._job is not None:
            try:
                self.root.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        self._finish_step()

    def _finish_step(self):
        step, self._step = self._step, None
        if step is not None:
            step[1]()

    def _next(self):
        self._job = None
        if self._cancelled:
            return
        if not self._steps:
            self.done = True
            return
        self._step = self._steps.pop(0)
        self._step[0]()
        self._watch(time.monotonic(), self._configures, 0)

    def _watch(self, started, seen, quiet):
        if self._cancelled:
            return
        if self._configures != seen:
            seen, quiet = self._configures, 0
        else:
            quiet += 1
        if quiet < SETTLE_QUIET_PASSES and time.monotonic() - started < MAX_STEP_S:
            self._job = self.root.after(1, lambda: self._idle(started, seen, quiet))
            return
        self._finish_step()
        self._job = self.root.after(STEP_GAP_MS, self._next)

    def _idle(self, started, seen, quiet):
        self._job = self.root.after_idle(lambda: self._watch(started, seen, quiet))
