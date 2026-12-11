"""Waveform sources of the PPG morphology page (core/waveform_sources.py) and the Real reference source on the page.

Real reference is its own source in the menu and plays on the LEDs like a GAN window; the fitted three-Gaussian
source is gone (the Classic page plays the three-Gaussian shape). The Tk tests need a display and PPG_DRY_RUN=1.
Run: PPG_DRY_RUN=1 python -m pytest tests/test_waveform_sources.py -q
"""
import os
import unittest

from config import DRY_RUN
from core import waveform_sources as W
from core.waveform_clip import WaveformClip

HAS_DISPLAY = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


class SourceTest(unittest.TestCase):
    def test_the_menu_is_real_reference_then_the_two_gans(self):
        self.assertEqual([s.key for s in W.SOURCES], ["Real reference", "LSM-GAN", "APFT-GAN"])
        self.assertEqual(set(W.SOURCE_BY_KEY), {"Real reference", "LSM-GAN", "APFT-GAN"})
        self.assertNotIn("Gaussian (fitted)", W.SOURCE_BY_KEY)

    def test_the_base_class_is_abstract(self):
        with self.assertRaises(TypeError):
            W.WaveformSource()
        with self.assertRaises(TypeError):
            W.GanSource()                                   # describe() is left to each generator

    def test_real_reference_is_built_at_once_and_plays_as_a_clip(self):
        source = W.SOURCE_BY_KEY["Real reference"]
        self.assertFalse(source.generated)
        self.assertTrue(source.uses_profile)
        self.assertIsNone(source.reference_name)            # one lane: it is the reference
        preview = source.build(90.0, "No notch")
        self.assertEqual((preview.name, preview.hr_target, preview.variant),
                         ("Real reference", 90.0, "train_reference_No notch"))
        clip = WaveformClip.from_preview(preview, 1500, 45)
        self.assertEqual(clip.name, "Real reference")
        self.assertAlmostEqual(clip.duration, 30.0, delta=0.05)
        with self.assertRaises(NotImplementedError):
            source.worker_args(75.0, [70.0, 80.0])

    def test_gan_sources_run_in_the_worker(self):
        lsm, apft = W.SOURCE_BY_KEY["LSM-GAN"], W.SOURCE_BY_KEY["APFT-GAN"]
        self.assertTrue(lsm.generated and apft.generated)
        self.assertEqual(lsm.worker_args(75.0, [70.0, 80.0]), [])
        self.assertEqual(apft.worker_args(75.0, [70.0, 80.0]), ["APFT-GAN", "75", "--hr-range", "70", "80"])
        self.assertEqual((lsm.hr_control, apft.hr_control), (W.HR_NONE, W.HR_RANGE))
        self.assertEqual(lsm.reference_name, W.REFERENCE_SEQUENCE)
        with self.assertRaises(NotImplementedError):
            lsm.build(75.0, "With notch")

    def test_apft_keeps_only_a_window_of_the_same_range(self):
        from types import SimpleNamespace
        apft = W.SOURCE_BY_KEY["APFT-GAN"]
        window = SimpleNamespace(provenance={"hr_range": [70.0, 80.0]})
        self.assertTrue(apft.matches(window, 75.0, [70, 80]))
        self.assertFalse(apft.matches(window, 75.0, [70, 82]))


@unittest.skipUnless(HAS_DISPLAY and DRY_RUN, "needs a display and PPG_DRY_RUN=1")
class RealReferencePageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ui.ctk_app import CTkApp
        from ui.frames import neural_frame
        cls.copy = neural_frame.COPY
        CTkApp._maximize_to_work_area = lambda self: None
        cls.app = CTkApp(language="vi", warmup=False)
        cls.app._save_language = lambda: None
        cls.app.withdraw()
        cls.page = cls.app.frames["Neural"]
        cls.engine = cls.app.engine
        if not cls.engine.dac_manager.is_ready:            # main.py opens the (simulated) DACs at start-up
            cls.engine.dac_manager.begin()

    @classmethod
    def tearDownClass(cls):
        # The shared engine keeps the last clip after a stop; a plain start/stop clears it for the next test module.
        cls.engine.start_simulation(cls.engine.ppg_params.condition)
        cls.engine.stop_simulation()
        cls.app.on_closing()

    def setUp(self):
        self.app._show_frame("Neural")
        self.page.change_mode(self.copy["vi"]["real"])

    def tearDown(self):
        if self.engine.is_running:
            self.engine.stop_simulation()

    def test_the_menu_offers_real_reference_and_no_fitted_gaussian(self):
        t = self.copy["vi"]
        self.assertEqual(self.page.mode_menu._values, [t["real"], t["lsm"], t["apft"]])
        self.assertNotIn("fitted", t)
        self.assertEqual(self.page.mode, "Real reference")
        self.assertFalse(self.page.profile_menu._disabled)   # the notch profile applies to the real pulse

    def test_real_reference_is_drawn_as_one_lane_and_plays_on_the_leds(self):
        page, engine = self.page, self.engine
        page.seek.set(0)
        page.render()
        self.assertEqual([lane.title for lane in page.trace.lanes], [self.copy["vi"]["real"]])
        self.assertTrue(page.trace.lanes[0].points)
        self.assertEqual(str(page.play_btn.cget("state")), "normal")
        page.toggle_output()
        self.assertTrue(page._playing())
        self.assertEqual(engine.current_clip.name, "Real reference")
        page.periodic_update()
        self.assertIn("Real reference", page.status.cget("text"))
        page.toggle_output()
        self.assertFalse(engine.is_running)

    def test_the_sliders_and_the_profile_rebuild_the_window(self):
        page = self.page
        page.hr_slider.set(96)
        page.change_profile(self.copy["vi"]["no_notch"])     # rebuilds at once
        preview = page.previews["Real reference"]
        self.assertEqual((preview.hr_target, preview.variant), (96.0, "train_reference_No notch"))
        page.change_profile(self.copy["vi"]["with_notch"])

    def test_phone_requests_use_the_source_names(self):
        page = self.page
        page.remote_apply({"mode": "Gaussian (fitted)"})        # an older phone app: ignored, nothing raised
        page.remote_apply({"mode": ["Real reference"]})
        self.assertEqual(page.mode, "Real reference")
        page.remote_apply({"prof": "No notch", "hr": 88})
        page._apply_adjustment()                                # the slider change is debounced on the page
        preview = page.previews["Real reference"]
        self.assertEqual((page.profile, preview.hr_target), ("No notch", 88.0))
        page.change_profile(self.copy["vi"]["with_notch"])
        self.assertEqual(dict(page.remote_parts())["nn"]["mode"], "Real reference")


if __name__ == "__main__":
    unittest.main()
