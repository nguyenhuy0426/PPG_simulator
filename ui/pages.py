"""The pages of the app, in rail order: the one list the window, its start-up warm-up and --page read.

A page that is not listed is not built, not on the rail and not reachable from the phone (comm/ble_remote.VIEWS
names the same pages for the BLE link). The Calibration / RX page is not listed in this build; it is kept with
the other hidden features on branch archive/full-features-2026-12-11.
"""
from dataclasses import dataclass

from ui.frames.neural_frame import NeuralFrame
from ui.frames.pathology_frame import PathologyFrame
from ui.frames.playback_frame import PlaybackFrame


@dataclass(frozen=True)
class PageSpec:
    """One page: its key in CTkApp.frames, its name on the phone link, its rail label and icon, and its frame."""
    key: str
    view: str
    label_key: str
    icon: str
    frame_class: type

    def build(self, master):
        return self.frame_class(master, fg_color="transparent")


PAGES = (
    PageSpec("Pathology", "monitor", "classic", "monitor", PathologyFrame),
    PageSpec("Playback", "recordings", "recordings", "recordings", PlaybackFrame),
    PageSpec("Neural", "neural", "neural", "morphology", NeuralFrame),
)
PAGE_KEYS = tuple(page.key for page in PAGES)
