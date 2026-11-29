"""Page switching speed: the start-up warm-up lays out the hidden pages and the Settings window out of sight.

On the Pi 4 the first showing of each page took 2.0-2.7 s and the first Settings open 7.3 s before the warm-up;
later showings 0.04-0.22 s (docs/hardware-validation/2026-11-29-system-test). Here the <Configure> events of a first
visit stand for that layout work: many without the warm-up, (almost) none with it.

The Tk tests need a display (Xvfb is fine) and PPG_DRY_RUN=1; they skip otherwise.
Run: PPG_DRY_RUN=1 python -m pytest tests/test_page_warmup.py -q
"""
import os
import time
import unittest

from config import DRY_RUN

HAS_DISPLAY = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
PAGES = ("Pathology", "Calibration", "Playback", "Neural")


def _pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        time.sleep(0.01)


def _pump_until(app, predicate, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.update()
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class _Configures:
    """Counts <Configure> events anywhere in the application while it is installed."""

    def __init__(self, app):
        self.n = 0
        app.bind_all("<Configure>", self._hit, add="+")

    def _hit(self, _event):
        self.n += 1



@unittest.skipUnless(HAS_DISPLAY and DRY_RUN, "needs a display and PPG_DRY_RUN=1")
class TestPageWarmup(unittest.TestCase):
    def _app(self, warmup):
        from ui.ctk_app import CTkApp
        CTkApp._maximize_to_work_area = lambda self: None
        app = CTkApp(language="vi", warmup=warmup)
        app._save_language = lambda: None
        app._save_ui_setting = lambda key, value: None
        app.geometry("1024x600")
        self.addCleanup(app.on_closing)
        return app

    def _first_visit_configures(self, app):
        """<Configure> events caused by showing each hidden page once."""
        counter = _Configures(app)
        counts = {}
        for name in PAGES[1:]:
            before = counter.n
            app._show_frame(name)
            _pump(app, 0.3)
            counts[name] = counter.n - before
        return counts

    def test_without_the_warm_up_the_first_visit_lays_the_page_out(self):
        app = self._app(warmup=False)
        _pump(app, 0.5)
        counts = self._first_visit_configures(app)
        # Every page relaid out its widgets on its first showing: what took 2.0-2.7 s per page on the Pi 4.
        self.assertTrue(all(n > 40 for n in counts.values()), counts)

    def test_the_warm_up_lays_out_every_page_and_the_settings_window_out_of_sight(self):
        app = self._app(warmup=True)
        self.assertTrue(_pump_until(app, lambda: app.warmup.done, 60), "warm-up did not finish")
        # Only the page on show is in the grid; the others were laid out and removed again.
        for name in PAGES:
            frame = app.frames[name]
            self.assertEqual(frame.winfo_manager(), "grid" if frame is app.active_frame else "", name)
            self.assertGreater(frame.winfo_width(), 1, name)
        window, panel = app.signal_setup_window, app.signal_setup_panel
        self.assertIsNotNone(window)
        self.assertEqual(window.state(), "withdrawn")       # laid out off screen, never shown to the user
        self.assertFalse(window.overrideredirect())          # managed by the window manager again
        self.assertFalse(app.signal_setup_visible)
        self.assertFalse(app.signal_setup_bubble.active)
        self.assertEqual(panel._unbuilt, {})                 # every Settings tab built
        counts = self._first_visit_configures(app)
        self.assertTrue(all(n <= 10 for n in counts.values()), counts)
        # Opening Settings now shows the window that is already built.
        app.open_signal_setup()
        _pump(app, 0.2)
        self.assertIs(app.signal_setup_window, window)
        self.assertTrue(app.signal_setup_visible)
        self.assertEqual(window.state(), "normal")
        app.close_signal_setup()

    def test_opening_a_page_the_warm_up_is_laying_out_shows_it_on_top_and_keeps_it(self):
        app = self._app(warmup=True)
        target = app.frames["Calibration"]
        self.assertTrue(_pump_until(app, lambda: target.winfo_manager() == "grid", 20), "Calibration never warmed")
        app._show_frame("Calibration")                      # while the warm-up step is still running
        self.assertTrue(_pump_until(app, lambda: app.warmup.done, 60))
        self.assertIs(app.active_frame, target)
        self.assertEqual(target.winfo_manager(), "grid")    # the step's end did not remove the page on show
        self.assertEqual([n for n in PAGES if app.frames[n].winfo_manager() == "grid"], ["Calibration"])

    def test_opening_settings_while_it_is_mapped_off_screen_shows_it_normally(self):
        app = self._app(warmup=True)
        ready = _pump_until(app, lambda: app.signal_setup_window is not None
                            and app.signal_setup_window.overrideredirect(), 60)
        self.assertTrue(ready, "the Settings window was never mapped off screen")
        app.open_signal_setup()
        window = app.signal_setup_window
        self.assertFalse(window.overrideredirect())
        self.assertTrue(_pump_until(app, lambda: app.warmup.done, 60))
        self.assertEqual(window.state(), "normal")          # the warm-up did not hide what the user opened
        self.assertTrue(app.signal_setup_visible)
        self.assertGreaterEqual(window.winfo_rootx(), 0)    # placed on screen, not where the warm-up had it
        app.close_signal_setup()

    def test_closing_during_the_warm_up_stops_it_cleanly(self):
        app = self._app(warmup=True)
        _pump(app, 0.7)
        app.on_closing()
        self.assertTrue(app.warmup._cancelled)


if __name__ == "__main__":
    unittest.main()
