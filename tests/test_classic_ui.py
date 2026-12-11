"""Classic page: honest output status, setpoint stepping and layout sizing.

The Tk tests need a display (Xvfb is fine); they skip on a headless machine.
"""
import os
import time
import unittest

from models.ppg_model import CONDITION_NAMES
from ui.i18n import condition_labels
from ui.responsive import profile_for_screen

HAS_DISPLAY = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


class TestPureHelpers(unittest.TestCase):
    def test_condition_labels_follow_model_order(self):
        for language in ("en", "vi"):
            self.assertEqual(len(condition_labels(language)), len(CONDITION_NAMES))
        self.assertEqual(condition_labels("vi")[5], "Giãn mạch")
        self.assertEqual(condition_labels("fr"), condition_labels("en"))

    def test_touch_pixels_survive_widget_scaling(self):
        touch = profile_for_screen(1024, 600)
        # 0.75 widget scaling on the 7-inch panel: 12 px needs 16 logical units.
        self.assertEqual(touch.ui(12), 16)
        self.assertAlmostEqual(touch.ui(12) * touch.widget_scale, 12)
        desktop = profile_for_screen(1280, 800)
        self.assertEqual(desktop.ui(12), 15)
        qhd = profile_for_screen(2560, 1440)
        self.assertLessEqual(qhd.ui(12) * qhd.widget_scale, 12 * 1.4 + 1)


@unittest.skipUnless(HAS_DISPLAY, "needs a display server to create a Tk window")
class TestClassicPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ui.ctk_app import CTkApp
        CTkApp._maximize_to_work_area = lambda self: None
        cls.app = CTkApp(language="vi", warmup=False)
        cls.app._save_language = lambda: None
        cls.app.withdraw()
        cls.page = cls.app.frames["Pathology"]

    @classmethod
    def tearDownClass(cls):
        cls.app.on_closing()

    def test_status_never_claims_led_output_without_a_dac(self):
        from ui import theme as T
        from ui.frames import pathology_frame
        engine, dac = self.page.engine, self.page.engine.dac_manager
        saved = (pathology_frame.DRY_RUN, dac._ready, engine._running)
        try:
            pathology_frame.DRY_RUN = False
            dac._ready, engine._running = False, True
            colour, headline, detail = self.page._status()
            self.assertEqual(colour, T.ERROR)
            self.assertIn("DAC", headline)
            self.assertIn("0x60", detail)
            engine._running = False
            colour, _headline, detail = self.page._status()
            self.assertEqual(colour, T.ERROR)
            self.assertIn("0x61", detail)
        finally:
            pathology_frame.DRY_RUN, dac._ready, engine._running = saved

    def test_dac_errors_are_counted_per_run(self):
        from ui import theme as T
        from ui.frames import pathology_frame
        engine, dac = self.page.engine, self.page.engine.dac_manager
        saved = (pathology_frame.DRY_RUN, dac._ready, engine._running, dac._error_count_red)
        try:
            pathology_frame.DRY_RUN = False
            dac._ready, engine._running, dac._error_count_red = True, False, 1
            self.page._status()                      # stopped: start-up error is history
            engine._running = True
            colour, _headline, _detail = self.page._status()
            self.assertEqual(colour, T.OK)
            dac._error_count_red += 3
            colour, _headline, detail = self.page._status()
            self.assertEqual(colour, T.ERROR)
            self.assertIn("RED lỗi 3", detail)
        finally:
            pathology_frame.DRY_RUN, dac._ready, engine._running, dac._error_count_red = saved
            self.page._dac_error_base = (0, 0)

    def test_dry_run_status_is_labelled_as_simulation(self):
        from ui import theme as T
        from ui.frames import pathology_frame
        engine = self.page.engine
        saved = engine._running, pathology_frame.DRY_RUN
        try:
            engine._running, pathology_frame.DRY_RUN = True, True
            colour, headline, detail = self.page._status()
            self.assertEqual(colour, T.WARN)
            self.assertIn("mô phỏng", headline)
            self.assertIn("Dry-run", detail)
        finally:
            engine._running, pathology_frame.DRY_RUN = saved

    def test_setpoint_buttons_snap_to_the_step_grid(self):
        card = self.page.cards["spo2"]
        sent = []
        command, card.command = card.command, sent.append
        try:
            card.set(95.0)
            card._nudge(1)
            card._nudge(-1)
            card.set(95.4)
            card._nudge(1)
            card._nudge(-1)
        finally:
            card.command = command
        self.assertEqual(sent, [96.0, 94.0, 96.0, 95.0])

    def test_setpoints_are_hr_spo2_rr_and_noise_without_pi(self):
        self.assertEqual(list(self.page.cards), ["hr", "spo2", "rr", "noise"])

    def test_noise_card_sets_the_proportional_level_and_names_another_kind(self):
        engine = self.page.engine
        saved = engine.get_ppg_params()
        try:
            engine.update_noise("proportional")
            self.page.update_param("noise", 0.25)
            self.assertEqual(engine.ppg_params.noise_level, 0.25)
            self.page._paint_noise_card(engine.ppg_params)
            self.assertTrue(self.page.cards["noise"]._enabled)
            engine.update_noise("white", 0.5)
            self.page._paint_noise_card(engine.ppg_params)
            self.assertFalse(self.page.cards["noise"]._enabled)
            self.assertIn("Nhiễu trắng", self.page.cards["noise"].badge.cget("text"))
            self.assertIn("Nhiễu trắng", dict(self.page.remote_parts())["mon"]["nb"])   # the phone card shows it too
        finally:
            engine.load_parameters(saved)
            self.page._paint_noise_card(engine.ppg_params)

    def test_spo2_setpoint_hands_red_ac_back_to_the_spo2_derivation(self):
        engine = self.page.engine
        saved = engine.get_ppg_params()
        try:
            engine.update_ac_levels(40.0, 70.0)           # manual RED AC from Settings
            self.page.update_param("spo2", 90)
            self.assertEqual(engine.ppg_params.spo2, 90.0)
            self.assertIsNone(engine.ppg_params.ac_red_mv)
        finally:
            engine.load_parameters(saved)

    def test_the_page_offers_normal_only_and_no_three_gaussian_button(self):
        """This build hides the pathology menu and drops the 3-Gaussian button (archive/full-features-2026-12-11)."""
        from models.ppg_model import COND_NORMAL, COND_VASOCONSTRICTION
        page, engine = self.page, self.page.engine
        self.assertFalse(hasattr(page, "condition_menu"))
        self.assertFalse(hasattr(page, "gaussian_btn") or hasattr(page, "select_gaussian"))
        page.on_show()
        self.assertEqual(page.condition_chip.cget("text"), condition_labels(page.language)[COND_NORMAL])
        with self.assertRaises(ValueError):                 # no path selects another preset
            engine.change_condition(COND_VASOCONSTRICTION)
        self.assertEqual(engine.ppg_params.condition, COND_NORMAL)

    def test_rx_card_shows_no_samples_in_dry_run(self):
        self.app._show_frame("Pathology")
        self.app.deiconify()
        self.app.update()
        panel = self.page.rx_panel
        panel._last_update = 0.0
        panel.periodic_update()
        self.app.withdraw()
        self.assertTrue(panel.lanes)
        self.assertTrue(all(not lane.points for lane in panel.lanes))


if __name__ == "__main__":
    unittest.main()


class TestThemeAndIcons(unittest.TestCase):
    def test_every_icon_renders_for_both_modes(self):
        from ui import icons
        for name in icons.NAMES:
            light = icons._render(name, "#1E252B")
            self.assertIsNotNone(light)
            self.assertIsNotNone(light.getbbox(), name)   # something was drawn

    def test_config_theme_is_normalised(self):
        import json, tempfile
        import config_store
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.json")
            saved = config_store.CONFIG_JSON_PATH
            config_store.CONFIG_JSON_PATH = path
            try:
                for stored, expected in (("dark", "dark"), ("blur", "light"), (None, "light")):
                    with open(path, "w", encoding="utf-8") as handle:
                        json.dump({"theme": stored}, handle)
                    self.assertEqual(config_store.load_config()["theme"], expected)
            finally:
                config_store.CONFIG_JSON_PATH = saved


@unittest.skipUnless(HAS_DISPLAY, "needs a display server to create a Tk window")
class TestRailAndTheme(unittest.TestCase):
    def test_rail_navigation_theme_switch_and_collapse(self):
        from ui import theme as T
        from ui.ctk_app import CTkApp
        CTkApp._maximize_to_work_area = lambda self: None
        app = CTkApp(language="en", warmup=False)
        app._save_language = lambda: None
        saved = []
        app._save_ui_setting = lambda key, value: saved.append((key, value))
        try:
            app.update()
            rail = app.rail
            self.assertFalse(rail.expanded)
            rail.items["menu"].invoke()
            self.assertTrue(rail.expanded)
            self.assertNotIn("Calibration", rail.items)  # hidden in this build
            rail.items["Playback"].invoke()             # picking a page collapses
            self.assertFalse(rail.expanded)
            self.assertIs(app.active_frame, app.frames["Playback"])
            self.assertTrue(rail.items["Playback"].active)
            self.assertFalse(rail.items["Pathology"].active)
            app.toggle_theme()
            self.assertEqual(app.theme, T.DARK_MODE)
            self.assertTrue(T.is_dark())
            self.assertEqual(app.frames["Pathology"].trace.cget("bg"), T.DARK[1])
            self.assertEqual(saved, [("theme", "dark")])
            app.toggle_theme()
            self.assertFalse(T.is_dark())
            self.assertEqual(app.frames["Pathology"].trace.cget("bg"), T.DARK[0])
        finally:
            app.on_closing()


@unittest.skipUnless(HAS_DISPLAY, "needs a display server to create a Tk window")
class TestTouchPanelPages(unittest.TestCase):
    def test_every_page_fits_the_1024x600_panel_with_readable_plots(self):
        """Emulates the Pi panel (compact profile, 0.75 scaling); resizing a desktop window does not."""
        import time
        from unittest import mock
        from ui.ctk_app import CTkApp
        with mock.patch.object(CTkApp, "winfo_screenwidth", lambda self: 1024), \
                mock.patch.object(CTkApp, "winfo_screenheight", lambda self: 600), \
                mock.patch.object(CTkApp, "_maximize_to_work_area", lambda self: None):
            app = CTkApp(language="vi", warmup=False)
        app._save_language = lambda: None
        try:
            self.assertTrue(app.layout.compact)
            app.geometry("1024x600+0+0")

            def pump(seconds):
                end = time.monotonic() + seconds
                while time.monotonic() < end:
                    app.update()
                    time.sleep(.01)
            for name in ("Pathology", "Playback", "Neural"):
                app._show_frame(name)
                pump(.4)
                page = app.frames[name]
                bottom = app.winfo_rooty() + app.winfo_height()
                self.assertLessEqual(page.winfo_reqheight(), page.master.winfo_height(), name)
                self.assertGreaterEqual(page.rx_panel.winfo_height(), 150, name)
                self.assertLessEqual(page.rx_panel.winfo_rooty() + page.rx_panel.winfo_height(), bottom, name)
            neural = app.frames["Neural"]
            self.assertGreaterEqual(neural.trace.winfo_height(), 150)
            for widget in (neural.play_btn, neural.export_btn, neural.seek, neural.status):
                self.assertLessEqual(widget.winfo_rooty() + widget.winfo_height(), bottom)
            # The default source, Real reference, draws one lane (a GAN window draws its real sequence under it).
            self.assertEqual(len(neural.trace.lanes), 1)
            self.assertTrue(all(lane.points for lane in neural.trace.lanes))
        finally:
            app.on_closing()


@unittest.skipUnless(HAS_DISPLAY, "needs a display server to create a Tk window")
class LaneViewRedrawTest(unittest.TestCase):
    """The canvas is rebuilt only when something visible changed."""

    def setUp(self):
        import tkinter as tk
        from ui.trace_view import LaneView
        self.root = tk.Tk()
        self.view = LaneView(self.root, width=600, height=300)
        self.view.pack(fill="both", expand=True)
        self.root.update()
        self.renders = 0
        real = self.view.render

        def counted():
            self.renders += 1
            real()
        self.view.render = counted

    def tearDown(self):
        self.root.destroy()

    @staticmethod
    def lanes(n=40, shift=0.0):
        from ui.trace_view import Lane
        return [Lane("IR", "#0a0", "", [(i * 0.1 - 8 + shift, float(i)) for i in range(n)])]

    def test_identical_frames_do_not_redraw(self):
        self.view.update_lanes(self.lanes(), end_s=0.0)
        self.view.update_lanes(self.lanes(), end_s=0.0)
        self.assertEqual(self.renders, 1)

    def test_new_data_redraws(self):
        self.view.update_lanes(self.lanes(), end_s=0.0)
        self.view.update_lanes(self.lanes(shift=0.05), end_s=0.0)
        self.assertEqual(self.renders, 2)

    def test_a_slow_render_delays_the_next_one(self):
        from ui import trace_view
        self.view.update_lanes(self.lanes(), end_s=0.0)
        self.view._not_before = time.perf_counter() + 60
        self.view.update_lanes(self.lanes(shift=0.05), end_s=0.0)
        self.assertEqual(self.renders, 1)
        self.assertGreater(trace_view.RENDER_BACKOFF, 1)

    def test_long_traces_are_drawn_with_at_most_one_vertex_per_pixel(self):
        from ui.trace_view import Lane
        pts = [(i * 0.001 - 8, float(i % 50)) for i in range(8000)]
        self.view.update_lanes([Lane("IR", "#0a0", "", pts)], end_s=0.0)
        vertices = max((len(self.view.coords(i)) // 2 for i in self.view.find_all()
                        if self.view.type(i) == "line"), default=0)
        self.assertLessEqual(vertices, self.view.winfo_width())
        self.assertGreater(vertices, 100)
