"""The pages this build shows (ui/pages.py), the phone link's page names and the Normal-only condition.

Branch archive/full-features-2026-12-11 keeps the Calibration / RX page, the pathology menu and the 3-Gaussian
button; here they must not be reachable from the rail, --page, the phone or config.json.
"""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace

from comm import ble_remote
from models.ppg_model import COND_NORMAL, COND_VASOCONSTRICTION, PPGParameters, SELECTABLE_CONDITIONS

ROOT = Path(__file__).resolve().parents[1]


def _page_choices():
    """The --page choices of main.py, read from its source (importing main.py would start the app)."""
    tree = ast.parse((ROOT / "main.py").read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and getattr(node.args[0], "value", None) == "--page":
            choices = next(k.value for k in node.keywords if k.arg == "choices")
            return tuple(ast.literal_eval(choices))
    raise AssertionError("--page not found in main.py")


class PageListTest(unittest.TestCase):
    def test_the_rail_the_phone_and_the_cli_name_the_same_pages(self):
        from ui.pages import PAGE_KEYS, PAGES
        self.assertEqual(PAGE_KEYS, ("Pathology", "Playback", "Neural"))
        self.assertEqual({page.view: page.key for page in PAGES}, ble_remote.VIEWS)
        self.assertEqual(_page_choices(), PAGE_KEYS)

    def test_calibration_is_not_a_page_of_this_build(self):
        from ui.pages import PAGE_KEYS
        self.assertNotIn("Calibration", PAGE_KEYS)
        self.assertFalse((ROOT / "ui" / "frames" / "calibration_frame.py").exists())


class RemoteBridgeTest(unittest.TestCase):
    """A request for a page the app does not have is skipped, never raised into the Tk tick (update_gui would stop
    rescheduling itself and the window would freeze)."""

    def _app(self, frames):
        shown = []
        return SimpleNamespace(frames=frames, _show_frame=shown.append, shown=shown)

    def test_a_request_for_a_missing_page_is_skipped(self):
        from ui.remote import RemoteBridge
        app = self._app({"Pathology": SimpleNamespace()})
        bridge = RemoteBridge(app, receiver=SimpleNamespace())
        bridge.apply({"view": "calibration"})
        bridge.apply({"cal": {"run": True}, "gauss": True})
        bridge.apply({"nn": {"play": True}})                # no Neural frame in this fake app
        self.assertEqual(app.shown, [])

    def test_a_request_for_a_present_page_reaches_it(self):
        from ui.remote import RemoteBridge
        received = []
        neural = SimpleNamespace(remote_apply=received.append)
        app = self._app({"Neural": neural})
        RemoteBridge(app, receiver=SimpleNamespace()).apply({"view": "neural", "nn": {"seek": 3}})
        self.assertEqual(app.shown, ["Neural"])
        self.assertEqual(received, [{"seek": 3}])


class NormalOnlyTest(unittest.TestCase):
    def test_normal_is_the_only_selectable_condition(self):
        self.assertEqual(SELECTABLE_CONDITIONS, (COND_NORMAL,))

    def test_a_saved_pathology_preset_loads_as_normal(self):
        from config_store import apply_config_to_params
        params = PPGParameters()
        apply_config_to_params({"condition": COND_VASOCONSTRICTION}, params)
        self.assertEqual(params.condition, COND_NORMAL)

    def test_the_engine_refuses_another_preset_and_starts_normal(self):
        from core.signal_engine import SignalEngine
        engine = SignalEngine.get_instance()
        with self.assertRaises(ValueError):
            engine.change_condition(COND_VASOCONSTRICTION)
        self.assertEqual(engine.ppg_params.condition, COND_NORMAL)


if __name__ == "__main__":
    unittest.main()
