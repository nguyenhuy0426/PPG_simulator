"""The MAX30102 switch in Settings, how the Classic page and the RX lanes report that mode, and output ownership
across pages (one page's output is never stopped or claimed by another).

The Tk tests need a display (Xvfb is fine) and PPG_DRY_RUN=1 (outputs run with simulated DACs); they skip otherwise.
Run: PPG_DRY_RUN=1 python -m pytest tests/test_ui_modes.py -q
"""
import math
import os
import unittest
from types import SimpleNamespace
from unittest import mock

from config import DRY_RUN

HAS_DISPLAY = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _clip(name="foreign"):
    from core.waveform_clip import WaveformClip
    rows = tuple((i / 40, 1.2 + 0.05 * math.sin(2 * math.pi * 1.25 * i / 40),
                  1.2 + 0.03 * math.sin(2 * math.pi * 1.25 * i / 40)) for i in range(1200))
    return WaveformClip(rows, 40.0, name)


class TestRxPausedLane(unittest.TestCase):
    def test_a_receiver_stopped_by_the_max30102_output_reads_paused_not_stale(self):
        from ui.rx_monitor import channel_view
        sample = SimpleNamespace(timestamp=99.0, raw=1000, saturated=False)
        receiver = SimpleNamespace(channel_status=lambda ch: "ok", is_simulated=False, is_running=False,
                                   is_stale=lambda ch, now=None: True, get_samples=lambda ch: [sample])
        self.assertEqual(channel_view(receiver, 4, 100.0, 8.0), ("paused", ()))
        receiver.is_running = True
        status, samples = channel_view(receiver, 4, 100.0, 8.0)
        self.assertEqual(status, "stale")
        self.assertEqual(samples, [sample])


@unittest.skipUnless(HAS_DISPLAY and DRY_RUN, "needs a display and PPG_DRY_RUN=1")
class TestModesAcrossPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ui.ctk_app import CTkApp
        CTkApp._maximize_to_work_area = lambda self: None
        cls.app = CTkApp(language="vi", warmup=False)
        cls.app._save_language = lambda: None
        cls.app._save_ui_setting = lambda key, value: None
        cls.engine = cls.app.engine

    @classmethod
    def tearDownClass(cls):
        cls.app.on_closing()

    def setUp(self):
        self.engine.stop_simulation()
        self.engine.set_max30102_mode(False)
        self.app._show_frame("Pathology")

    def tearDown(self):
        self.engine.stop_simulation()
        self.engine.set_max30102_mode(False)
        # The engine keeps the last clip after a stop (current_clip); later test modules fake engine._running and
        # would read that as a clip still playing.
        self.engine._waveform_clip = None

    def _settings_max30102(self):
        app = self.app
        app.open_signal_setup()
        panel = app.signal_setup_panel
        name = panel.t["tab_max30102"]
        panel.tabs.set(name)
        panel._build_tab(name)
        app.update()
        return panel

    def _tick(self, panel, value):
        panel.max30102_var.set(value)
        panel.on_toggle_max30102()           # what a click on the box runs

    def test_the_max30102_box_is_the_switch_no_apply_step(self):
        saved = []
        with mock.patch("config_store.load_config", return_value={"heart_rate": 75.0}), \
                mock.patch("config_store.save_config", side_effect=lambda c: saved.append(dict(c)) or True):
            panel = self._settings_max30102()
            texts = [w.cget("text") for w in panel._footer.winfo_children() if hasattr(w, "cget")]
            self.assertFalse(any("MAX30102" in t for t in texts), texts)      # no "Apply MAX30102 mode" button
            self._tick(panel, True)
            self.assertTrue(self.engine.max30102_mode)
            self.assertEqual(saved[-1]["max30102_mode"], True)
            self.assertIn("ĐANG BẬT", panel.max30102_state.cget("text"))
            self._tick(panel, False)
            self.assertFalse(self.engine.max30102_mode)
            self.assertEqual(saved[-1]["max30102_mode"], False)
            self.assertIn("ĐANG TẮT", panel.max30102_state.cget("text"))
            self.assertEqual(saved[-1]["heart_rate"], 75.0)                     # the rest of the config kept
        self.app.close_signal_setup()

    def test_ac_balance_and_beep_are_switched_in_settings_not_on_the_classic_page(self):
        app = self.app
        page = app.frames["Pathology"]
        self.assertFalse(hasattr(page, "balance_btn") or hasattr(page, "beep_btn"))
        saved = []
        beep0, balance0 = page.beeper.enabled, app.ac_balance.enabled
        with mock.patch("config_store.load_config", return_value={}), \
                mock.patch("config_store.save_config", side_effect=lambda c: saved.append(dict(c)) or True):
            app.open_signal_setup()
            app.update()
            self.assertTrue(app.beep_button.winfo_ismapped() and app.ac_balance_button.winfo_ismapped())
            app.beep_button.invoke()
            self.assertEqual(page.beeper.enabled, not beep0)
            self.assertEqual(saved[-1]["beep_enabled"], not beep0)
            self.assertIn("bật" if not beep0 else "tắt", app.beep_button.cget("text"))
            app.ac_balance_button.invoke()
            self.assertEqual(app.ac_balance.enabled, not balance0)
            self.assertIn("bật" if not balance0 else "tắt", app.ac_balance_button.cget("text"))
            page.toggle_beep()                              # the phone's beep request, Settings follows it
            app.update_gui()
            self.assertIn("bật" if beep0 else "tắt", app.beep_button.cget("text"))
            app.ac_balance_button.invoke()                  # back as it was
        app.close_signal_setup()
        self.assertEqual((page.beeper.enabled, app.ac_balance.enabled), (beep0, balance0))

    def test_the_box_follows_the_engine_when_the_mode_changes_elsewhere(self):
        panel = self._settings_max30102()
        self.engine.set_max30102_mode(True)
        panel.periodic_update()
        self.assertTrue(panel.max30102_var.get())
        self.engine.set_max30102_mode(False)
        panel.periodic_update()
        self.assertFalse(panel.max30102_var.get())
        self.app.close_signal_setup()

    def test_classic_status_names_the_max30102_mode_before_and_during_output(self):
        from ui.frames import pathology_frame
        page = self.app.frames["Pathology"]
        self.engine.set_max30102_mode(True)
        _colour, headline, detail = page._status()
        self.assertIn("MAX30102", detail)                   # stopped: Run will drive RED only
        with mock.patch.object(pathology_frame, "DRY_RUN", False), \
                mock.patch.object(type(self.engine.dac_manager), "is_ready", new_callable=mock.PropertyMock,
                                  return_value=True):
            self.engine.start_simulation(self.engine.ppg_params.condition)
            _colour, headline, detail = page._status()
            self.assertIn("MAX30102", headline)
            self.assertIn("OPT101", detail)
            self.engine.set_max30102_mode(False)
            _colour, headline, detail = page._status()
            self.assertNotIn("MAX30102", headline + detail)
            self.assertIn("0x61", detail)                   # both channels again

    def test_visiting_the_neural_page_leaves_a_recording_playing(self):
        app, engine = self.app, self.engine
        foreign = _clip("recording")
        engine.start_waveform(foreign)                      # as the Recordings page does
        neural = app.frames["Neural"]
        app._show_frame("Neural")
        app.update()
        self.assertFalse(neural._playing())
        neural.periodic_update()
        app._show_frame("Playback")                         # Neural.on_hide used to stop any clip
        self.assertTrue(engine.is_waveform_playing)
        self.assertIs(engine.current_clip, foreign)

    def test_leaving_the_neural_page_stops_its_own_clip(self):
        app, engine = self.app, self.engine
        neural = app.frames["Neural"]
        app._show_frame("Neural")
        neural._own_clip = _clip("neural")
        engine.start_waveform(neural._own_clip)
        self.assertTrue(neural._playing())
        app._show_frame("Pathology")
        self.assertFalse(engine.is_running)

    def test_each_start_replaces_the_previous_output_with_one_writer(self):
        import threading
        engine, cal = self.engine, self.app.frames["Calibration"]
        engine.start_simulation(engine.ppg_params.condition)
        engine.start_waveform(_clip())
        self.assertTrue(engine.is_waveform_playing and not engine.is_calibrating)
        self.app._show_frame("Calibration")
        cal.toggle()                                        # Calibration start replaces the clip
        self.assertTrue(engine.is_calibrating and not engine.is_waveform_playing)
        writers = [t for t in threading.enumerate() if t.name in ("SignalGen", "SignalDAC")]
        self.assertEqual(sorted(t.name for t in writers), ["SignalDAC", "SignalGen"])
        self.app._show_frame("Pathology")                   # leaving Calibration stops its output
        self.assertFalse(engine.is_running)
        self.assertFalse(engine.is_calibrating)


if __name__ == "__main__":
    unittest.main()
