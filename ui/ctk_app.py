import gc
import time
import tkinter as tk
import customtkinter as ctk
from comm.ble_server import ADVERTISED_NAME, BLE_ADVERTISING, BLE_CONNECTED, BLE_ERROR, BLE_OFF, BLE_STARTING, BLE_STOPPING
from comm.logger import log
from config import DRY_RUN, FIRMWARE_VERSION, FS_TIMER_HZ, MODEL_SAMPLE_RATE_PPG
from core.signal_engine import SignalEngine
from ui import theme as T
from ui.frames.pathology_frame import PathologyFrame
from ui.frames.calibration_frame import CalibrationFrame
from ui.frames.playback_frame import PlaybackFrame
from ui.frames.advanced_frame import AdvancedFrame
from ui.frames.neural_frame import NeuralFrame
from ui.responsive import profile_for_screen
from ui.i18n import LANGUAGES, normalise_language, text
from ui.nav_rail import NavRail
from ui.remote import RemoteBridge
from ui.warmup import Warmup


class CTkApp(ctk.CTk):
    # After start-up, the hidden pages and the Settings window are laid out once, out of sight (ui/warmup.py).
    WARMUP_DELAY_MS = 500

    def __init__(self, language="en", theme=T.LIGHT, ble_server=None, warmup=True):
        self.ble_server = ble_server
        self.theme = T.normalise_theme(theme)
        T.install(self.theme)
        # Match packaging/linux/ppg-simulator.desktop.in so GNOME associates
        # the running Tk window with the dashboard icon that launched it.
        super().__init__(className="PPGSimulator")
        self.layout = profile_for_screen(self.winfo_screenwidth(), self.winfo_screenheight())
        # CustomTkinter does not automatically scale widgets on Linux.  Scale
        # from the actual desktop resolution so 1024x600 touch panels stay
        # usable and Full-HD/QHD displays do not render tiny controls.
        ctk.set_widget_scaling(self.layout.widget_scale)
        T.set_layout(self.layout)
        self.language = normalise_language(language)
        self.title(text(self.language, "title"))
        self.geometry(self.layout.geometry)
        self.minsize(*self.layout.minimum_size)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        # Recording is engine-owned (one CSVLogger shared by GUI, BLE and the
        # status echo); the engine creates it lazily on the first start.
        self.engine = SignalEngine.get_instance()
        self._closing = False
        self._shutdown_requested = False
        self._tk_gc_pending = False
        # The "all" tag reaches every Tk window, so each widget destroy (the
        # Recordings list rebuild, a closed Toplevel) queues one collection.
        self.bind_all("<Destroy>", self._queue_tk_gc, add="+")
        u = self.layout.ui
        header_pad = u(14)
        # ── Navigation rail (overlays the page when expanded) ──
        self.nav_keys = (("Pathology", "classic", "monitor"), ("Calibration", "calibration", "calibration"),
                         ("Playback", "recordings", "recordings"), ("Neural", "neural", "morphology"))
        self.rail = NavRail(self, u, self._show_frame)
        for key, text_key, icon_name in self.nav_keys:
            self.rail.add_page(key, icon_name, text(self.language, text_key))
        self.rail.add_spacer()
        self.pair_item = self.rail.add("phone", "phone", text(self.language, "pair_short"), self.open_pairing)
        self.theme_item = self.rail.add("theme", "moon", "", self.toggle_theme)
        self.signal_setup_bubble = self.rail.add("settings", "sliders", text(self.language, "settings_short"),
                                                 self.toggle_signal_setup)
        self._paint_theme_item()
        self.nav_buttons = {key: self.rail.items[key] for key, _text, _icon in self.nav_keys}
        # Column 0 reserves the collapsed width; the rail itself is placed on top.
        ctk.CTkFrame(self, width=self.rail.collapsed_width, fg_color="transparent", corner_radius=0).grid(
            row=0, column=0, rowspan=3, sticky="ns")
        self.rail.place(x=0, y=0, relheight=1)
        self.bind("<Button-1>", self.rail.click_outside, add="+")

        # ── Page area ──
        # Every page is laid out to fit 1024x600 without scrolling, so one
        # plain host stretches their plots to the window height.
        self.page_host = ctk.CTkFrame(self, fg_color="transparent")
        self.page_host.grid(row=0, column=1, sticky="nsew")
        self.page_host.grid_columnconfigure(0, weight=1)
        self.page_host.grid_rowconfigure(0, weight=1)
        self.page_host.layout = self.layout
        self.page_host.language = self.language
        # AC balance (core/ac_balance.py): the Classic page shows and toggles it, the loop is ticked below.
        from core.ac_balance import from_config as ac_balance_from_config
        from hw.opt101_rx import OPT101Receiver
        self.ac_balance = ac_balance_from_config(
            self.engine, OPT101Receiver.get_instance(),
            hold=lambda: getattr(getattr(self, "frames", {}).get("Calibration"), "_spo2_run", None) is not None)
        self.page_host.ac_balance = self.ac_balance
        self.frames = {
            "Pathology": PathologyFrame(self.page_host, fg_color="transparent"),
            "Calibration": CalibrationFrame(self.page_host, fg_color="transparent"),
            "Playback": PlaybackFrame(self.page_host, fg_color="transparent"),
            "Neural": NeuralFrame(self.page_host, fg_color="transparent"),
        }
        self.page_host.frames = self.frames
        self.remote = RemoteBridge(self)
        self.signal_setup_window = None
        self.signal_setup_panel = None
        self.signal_setup_visible = False
        self._signal_setup_placed = False
        # ── Footer: output health and build ──
        footer = ctk.CTkFrame(self, corner_radius=0, fg_color=T.PANEL)
        footer.grid(row=2, column=1, sticky="ew")
        ctk.CTkFrame(self, fg_color=T.LINE, corner_radius=0, height=T.hairline()).grid(row=2, column=1, sticky="new")
        self.mode_label = T.label(footer, "", u(11), True, corner_radius=u(4), height=u(18))
        self.mode_label.pack(side="left", padx=(header_pad - u(4), u(12)), pady=u(4))
        self.footer_values = {}
        for key in ("tx_model", "dac_target", "buffer", "lost", "clipped"):
            name = T.label(footer, text(self.language, key), u(12), text_color=T.MUTED)
            name.pack(side="left", padx=(0, u(4)))
            value = T.label(footer, "", u(12), True)
            value.pack(side="left", padx=(0, u(14)))
            self.footer_values[key] = (name, value)
        self.footer_values["tx_model"][1].configure(text=f"{MODEL_SAMPLE_RATE_PPG} Hz")
        self.footer_values["dac_target"][1].configure(text=f"{FS_TIMER_HZ} Hz")
        self.clock_label = T.label(footer, "", u(12), True)
        self.clock_label.pack(side="right", padx=(0, header_pad))
        T.label(footer, f"v{FIRMWARE_VERSION}", u(12), text_color=T.MUTED).pack(side="right", padx=(0, u(14)))
        self.research_label = T.label(footer, text(self.language, "research"), u(12), text_color=T.MUTED)
        self.research_label.pack(side="right", padx=(0, u(14)))
        self._mode_shown = None
        self.active_frame = None
        self._show_frame("Pathology")
        self.rail.lift()
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        # Ask the window manager for the usable desktop area (excluding the
        # GNOME top bar).  The geometry above remains the fallback for minimal
        # window managers and Xvfb.
        self.after_idle(self._maximize_to_work_area)
        self._after_id = self.after(50, self.update_gui)
        self.warmup = None
        if warmup:
            self.warmup = Warmup(self, self._warmup_steps())
            self.warmup.start(self.WARMUP_DELAY_MS)

    def _warmup_steps(self):
        """Wait for the start-up layout; each page in rail order; build the Settings window and its other tabs
        (withdrawn); then map it once off screen and show each of its tabs there, so that its first real opening
        has nothing left to lay out (7.3 s on the Pi 4 without any warm-up, 2.7 s with the window only built)."""
        idle = (lambda: None, lambda: None)
        steps = [idle] + [self._warm_page(key) for key, _text, _icon in self.nav_keys]
        steps.append((self._warm_signal_setup, lambda: None))
        steps += [(self._warm_signal_setup_tab, lambda: None)] * 3
        steps.append((self._map_signal_setup_off_screen, lambda: None))
        steps += [(lambda i=i: self._show_signal_setup_tab(i), lambda: None) for i in (1, 2, 3)]
        steps.append((lambda: self._show_signal_setup_tab(0), self._unmap_signal_setup_off_screen))
        return steps

    def _warm_page(self, name):
        frame = self.frames[name]

        def begin():
            if frame is not self.active_frame:
                frame.grid(row=0, column=0, sticky="nsew", padx=self.layout.outer_pad, pady=self.layout.outer_pady)
                frame.lower()                    # under the page on show (and under page_host's own canvas)

        def end():
            if frame is not self.active_frame:   # the user may have opened it meanwhile
                frame.grid_forget()
        return begin, end

    def _warm_signal_setup(self):
        window = self.signal_setup_window
        if window is None or not window.winfo_exists():
            self._build_signal_setup_window()

    def _warm_signal_setup_tab(self):
        panel = self.signal_setup_panel
        if panel is not None and panel.winfo_exists() and panel._unbuilt:
            panel._build_tab(next(iter(panel._unbuilt)))

    def _off_screen_ok(self):
        window = self.signal_setup_window
        return window is not None and window.winfo_exists() and not self.signal_setup_visible

    def _map_signal_setup_off_screen(self):
        """Map the withdrawn Settings window outside the screen as an override-redirect window: X creates its
        windows and Tk lays it out, while the window manager neither places, decorates nor focuses it."""
        if not self._off_screen_ok():
            return
        window = self.signal_setup_window
        width, height = self.layout.setup_popup_size
        window.overrideredirect(True)
        window.geometry(f"{width}x{height}+{-(width + 4000)}+0")
        window.deiconify()

    def _show_signal_setup_tab(self, index):
        if not self._off_screen_ok():
            return
        names = self.signal_setup_panel.tabs._name_list
        if index < len(names):
            self.signal_setup_panel.tabs.set(names[index])

    def _unmap_signal_setup_off_screen(self):
        window = self.signal_setup_window
        if window is None or not window.winfo_exists() or not window.overrideredirect():
            return
        if not self.signal_setup_visible:
            window.withdraw()
        window.overrideredirect(False)

    def _queue_tk_gc(self, _event=None):
        """Collect destroyed widgets on the Tk thread, never on an output worker.

        CustomTkinter widgets sit in reference cycles and own objects whose
        __del__ calls Tcl (CTkFont, tkinter.Variable, PhotoImage). Left for the
        automatic collector, they are finalized on whichever thread allocates,
        rarely but possibly SignalDAC or SignalGen. _tkinter then marshals each
        Tcl call to the Tk thread and waits for it without a timeout: the DAC
        output stalls while a Tk callback runs, and a Stop pressed at that
        moment blocks in SignalEngine._stop_thread until its 2 s join fails.
        Idle time comes after the destroying callback has dropped its references.
        """
        if self._closing or self._tk_gc_pending:
            return
        self._tk_gc_pending = True
        self.after_idle(self._collect_tk_garbage)

    def _collect_tk_garbage(self):
        self._tk_gc_pending = False
        gc.collect()

    def _maximize_to_work_area(self):
        try:
            self.attributes("-zoomed", True)
        except tk.TclError:
            self.geometry(self.layout.geometry)

    def _show_frame(self, name):
        if self.active_frame is self.frames[name]:
            return
        if self.active_frame is not None:
            if hasattr(self.active_frame, "on_hide"):
                self.active_frame.on_hide()
            self.active_frame.grid_forget()
        self.active_frame = self.frames[name]
        self.active_frame.grid(row=0, column=0, sticky="nsew",
                               padx=self.layout.outer_pad, pady=self.layout.outer_pady)
        self.active_frame.tkraise()     # above a page the warm-up may still have under it
        self.rail.select(name)
        self.rail.lift()
        if hasattr(self.active_frame, "on_show"):
            self.active_frame.on_show()

    def select_pathology(self):
        self._show_frame("Pathology")

    def select_calibration(self):
        self._show_frame("Calibration")

    def select_playback(self):
        self._show_frame("Playback")

    def select_advanced(self):
        self.open_signal_setup()

    def open_signal_setup(self):
        """Open the former Signal Setup page as a non-modal floating editor.

        The window is built once (normally by the start-up warm-up, withdrawn) and then only hidden and shown
        again: building and first mapping its tabs of CustomTkinter widgets is the slowest UI operation (7.3 s on
        the Pi 4 when it happened on the first open). Showing it reloads every field from the engine.
        """
        window = self.signal_setup_window
        if window is None or not window.winfo_exists():
            window = self._build_signal_setup_window()
        if window.overrideredirect():                  # opened while the warm-up had it mapped off screen
            window.withdraw()
            window.overrideredirect(False)
        if not self.signal_setup_visible:
            if not self._signal_setup_placed:          # centred the first time; later where the user left it
                width, height = self.layout.setup_popup_size
                if self.winfo_width() <= 1:
                    self.update_idletasks()            # opened before the main window was ever laid out
                x = self.winfo_rootx() + max(0, (self.winfo_width() - width) // 2)
                y = self.winfo_rooty() + max(0, (self.winfo_height() - height) // 2)
                window.geometry(f"{width}x{height}+{x}+{y}")
                self._signal_setup_placed = True
            self.signal_setup_panel.on_show()
            self.signal_setup_panel.status.configure(text=self.signal_setup_panel.idle_status, text_color=T.MUTED)
            self.signal_setup_visible = True
            self.signal_setup_bubble.set_active(True)
        window.deiconify()
        window.lift()
        window.focus_set()
        window.after_idle(window.lift)

    def _build_signal_setup_window(self):
        """The Settings window, withdrawn: open_signal_setup() places and shows it (the warm-up builds it early)."""
        width, height = self.layout.setup_popup_size
        window = ctk.CTkToplevel(self)
        window.withdraw()
        self._signal_setup_placed = False
        window.title(text(self.language, "settings"))
        window.geometry(f"{width}x{height}")
        window.minsize(min(620, width), min(380, height))
        window.configure(fg_color=T.BG)
        window.grid_columnconfigure(0, weight=1)
        window.grid_rowconfigure(3, weight=1)
        window.transient(self)
        window.protocol("WM_DELETE_WINDOW", self.close_signal_setup)
        window.bind("<Escape>", lambda _event: self.close_signal_setup())
        language_bar = ctk.CTkFrame(window, fg_color=T.PANEL)
        language_bar.grid(row=0, column=0, sticky="ew", padx=self.layout.outer_pad, pady=(self.layout.outer_pady, 0))
        language_bar.grid_columnconfigure(2, weight=1)
        self.language_label = T.label(language_bar, text(self.language, "language"), 12, True)
        self.language_label.grid(row=0, column=0, padx=(12, 8), pady=8)
        self.language_menu = ctk.CTkOptionMenu(language_bar, values=list(LANGUAGES.values()), width=125,
                                                command=self._set_language_from_label)
        self.language_menu.set(LANGUAGES[self.language])
        self.language_menu.grid(row=0, column=1, padx=(0, 10), pady=8)
        self.language_hint = T.label(language_bar, text(self.language, "language_hint"), 10, text_color=T.MUTED, anchor="w")
        self.language_hint.grid(row=0, column=2, sticky="ew", padx=(0, 12), pady=8)
        rx_bar = ctk.CTkFrame(window, fg_color=T.PANEL)
        rx_bar.grid(row=1, column=0, sticky="ew", padx=self.layout.outer_pad, pady=(6, 0))
        rx_bar.grid_columnconfigure(3, weight=1)
        self.rx_options_label = T.label(rx_bar, text(self.language, "rx_options"), 12, True)
        self.rx_options_label.grid(row=0, column=0, padx=(12, 8), pady=8)
        self.ac_balance_button = T.outline_button(rx_bar, "", width=150, command=self._toggle_ac_balance)
        if self.ac_balance is not None:
            self.ac_balance_button.grid(row=0, column=1, padx=(0, 8), pady=8)
        self.beep_button = T.outline_button(rx_bar, "", width=140, command=self._toggle_beep)
        self.beep_button.grid(row=0, column=2, padx=(0, 10), pady=8)
        self.rx_options_hint = T.label(rx_bar, text(self.language, "rx_options_hint"), 10, text_color=T.MUTED,
                                       anchor="w", justify="left")
        self.rx_options_hint.grid(row=0, column=3, sticky="ew", padx=(0, 12), pady=8)
        self._rx_options_shown = None
        self._paint_rx_options()
        ble_bar = ctk.CTkFrame(window, fg_color=T.PANEL)
        ble_bar.grid(row=2, column=0, sticky="ew", padx=self.layout.outer_pad, pady=(6, 0))
        ble_bar.grid_columnconfigure(2, weight=1)
        self.ble_label = T.label(ble_bar, text(self.language, "ble"), 12, True)
        self.ble_label.grid(row=0, column=0, padx=(12, 8), pady=8)
        self.ble_state_label = T.label(ble_bar, "", 12, True)
        self.ble_state_label.grid(row=0, column=1, padx=(0, 10), pady=8)
        self.ble_hint = T.label(ble_bar, "", 10, text_color=T.MUTED, anchor="w", justify="left")
        self.ble_hint.grid(row=0, column=2, sticky="ew", padx=(0, 10), pady=8)
        self.ble_button = ctk.CTkButton(ble_bar, text="", width=90, command=self._toggle_ble)
        self.ble_button.grid(row=0, column=3, padx=(0, 12), pady=8)
        self._ble_shown = None
        self._paint_ble()
        self.signal_setup_window = window
        self._build_signal_setup_panel()
        self.signal_setup_visible = False
        return window

    def _build_signal_setup_panel(self):
        panel = AdvancedFrame(self.signal_setup_window, language=self.language, fg_color="transparent")
        panel.grid(row=3, column=0, sticky="nsew",
                   padx=self.layout.outer_pad, pady=self.layout.outer_pady)
        self.signal_setup_panel = panel
        return panel

    def open_pairing(self):
        """The pairing QR for the phone app (Bluetooth and, when configured, the internet link)."""
        from ui.pair_dialog import PairDialog
        if getattr(self, "_pair_dialog", None) is None:
            self._pair_dialog = PairDialog(self, ADVERTISED_NAME)
        self._pair_dialog.show()

    # ─── Phone control (BLE): the Pi advertises, the phone connects ───
    def _toggle_ble(self):
        ble = self.ble_server
        if ble is None:
            return
        enable = ble.connection_state() not in (BLE_ADVERTISING, BLE_CONNECTED)
        if ble.set_enabled(enable):
            self._save_ui_setting("ble_enabled", enable)
        self._paint_ble()

    def _paint_ble(self):
        ble = self.ble_server
        state = ble.connection_state() if ble is not None else None
        error = ble.last_error if ble is not None else ""
        shown = (state, error, self.language)
        if shown == self._ble_shown:
            return
        self._ble_shown = shown
        lang = self.language
        if state is None:
            label, hint, color = "ble_disabled", text(lang, "ble_hint_disabled"), T.MUTED
        elif state == BLE_CONNECTED:
            label, hint, color = "ble_connected", text(lang, "ble_hint_connected"), T.OK
        elif state == BLE_ADVERTISING:
            label, hint, color = "ble_advertising", text(lang, "ble_hint_advertising").format(name=ADVERTISED_NAME), T.ACCENT
        elif state == BLE_ERROR:
            label, hint, color = "ble_error", text(lang, "ble_hint_error").format(error=error), T.ERROR
        elif state == BLE_OFF:
            label, hint, color = "ble_off", text(lang, "ble_hint_off"), T.MUTED
        else:
            label, hint, color = ("ble_starting" if state == BLE_STARTING else "ble_stopping"), "", T.MUTED
        self.ble_state_label.configure(text=text(lang, label), text_color=color)
        self.ble_hint.configure(text=hint)
        button = "ble_turn_off" if state in (BLE_ADVERTISING, BLE_CONNECTED) else (
            "ble_retry" if state == BLE_ERROR else "ble_turn_on")
        self.ble_button.configure(text=text(lang, button),
                                  state="disabled" if state in (None, BLE_STARTING, BLE_STOPPING) else "normal")

    def _set_language_from_label(self, label):
        code = next((key for key, value in LANGUAGES.items() if value == label), "en")
        self.set_language(code)

    def set_language(self, language):
        """Apply and persist a shell language without touching signal parameters."""
        language = normalise_language(language)
        if language == self.language:
            return
        self.language = language
        self.title(text(language, "title"))
        self.page_host.language = language
        for key, text_key, _icon in self.nav_keys:
            self.nav_buttons[key].set_label(text(language, text_key))
        self.signal_setup_bubble.set_label(text(language, "settings_short"))
        self.pair_item.set_label(text(language, "pair_short"))
        self._paint_theme_item()
        for key, (name, _value) in self.footer_values.items():
            name.configure(text=text(language, key))
        self.research_label.configure(text=text(language, "research"))
        self._mode_shown = None
        for frame in self.frames.values():
            if hasattr(frame, "set_language"):
                frame.set_language(language)
        window = self.signal_setup_window
        if window is not None and window.winfo_exists():
            window.title(text(language, "settings"))
            self.language_label.configure(text=text(language, "language"))
            self.language_menu.set(LANGUAGES[language])
            self.language_hint.configure(text=text(language, "language_hint"))
            self.ble_label.configure(text=text(language, "ble"))
            self._paint_ble()
            self.rx_options_label.configure(text=text(language, "rx_options"))
            self.rx_options_hint.configure(text=text(language, "rx_options_hint"))
            self._paint_rx_options()
            # Tab names and every form label are built in the panel's language: rebuild it (unapplied edits on
            # the form are dropped; Apply is still required for values).
            self.signal_setup_panel.destroy()
            self._build_signal_setup_panel().on_show()
            self.signal_setup_panel.status.configure(text=text(language, "language_applied"), text_color=T.ACCENT)
        self._save_language()

    def _paint_theme_item(self):
        dark = self.theme == T.DARK_MODE
        self.theme_item.set_icon("sun" if dark else "moon")
        self.theme_item.set_label(text(self.language, "theme_light" if dark else "theme_dark"))

    def set_theme(self, theme):
        """Switch light/dark live and persist it; signal parameters are untouched."""
        theme = T.normalise_theme(theme)
        if theme == self.theme:
            return
        self.theme = theme
        T.apply_mode(theme)
        self._paint_theme_item()
        self._save_ui_setting("theme", theme)

    def toggle_theme(self):
        self.set_theme(T.LIGHT if self.theme == T.DARK_MODE else T.DARK_MODE)

    def _save_ui_setting(self, key, value):
        try:
            from config_store import load_config, save_config
            config = load_config()
            config[key] = value
            save_config(config)
        except OSError:
            log.exception(f"Could not save UI setting {key}")

    def _save_language(self):
        try:
            from config_store import load_config, save_config
            config = load_config()
            config["language"] = self.language
            save_config(config)
        except OSError:
            log.exception("Could not save UI language")

    def close_signal_setup(self, destroy=False):
        """Hide the editor (kept for the next open); destroy it only on shutdown."""
        window = self.signal_setup_window
        if window is not None and window.winfo_exists():
            if destroy:
                window.destroy()
            else:
                window.withdraw()
        if destroy or window is None or not window.winfo_exists():
            self.signal_setup_window = None
            self.signal_setup_panel = None
        self.signal_setup_visible = False
        self.signal_setup_bubble.set_active(False)

    def _toggle_ac_balance(self):
        self.frames["Pathology"].toggle_ac_balance()
        self._paint_rx_options()

    def _toggle_beep(self):
        self.frames["Pathology"].toggle_beep()
        self._paint_rx_options()

    def _paint_rx_options(self):
        """AC balance and beep switches in Settings; the beep may also change from the phone."""
        if getattr(self, "beep_button", None) is None or not self.beep_button.winfo_exists():
            return
        page = self.frames["Pathology"]
        balance = self.ac_balance is not None and self.ac_balance.enabled
        beep = bool(page.beeper.enabled)
        shown = (self.language, balance, beep)
        if shown == self._rx_options_shown:
            return
        self._rx_options_shown = shown
        self.ac_balance_button.configure(text=text(self.language, "acbal_on" if balance else "acbal_off"),
                                         text_color=T.ACCENT if balance else T.MUTED)
        self.beep_button.configure(text=text(self.language, "beep_on" if beep else "beep_off"),
                                   text_color=T.ACCENT if beep else T.MUTED)

    def toggle_signal_setup(self):
        if self.signal_setup_visible:
            self.close_signal_setup()
        else:
            self.open_signal_setup()

    def update_gui(self):
        if self._shutdown_requested:
            self.on_closing()
            return
        if self._closing:
            return
        monitor = self.frames["Pathology"]
        monitor.record_tick()
        # Phone-issued playback commands (protocol v2 "pb") are queued on the
        # engine by the bless thread and applied here on the Tk thread, even
        # while the Playback tab is hidden.
        request = self.engine.take_playback_request()
        if request is not None:
            self.frames["Playback"].handle_playback_request(*request)
        # Protocol v3: phone page requests in, page state and TX/RX samples out (ui/remote.py).
        self.remote.tick()
        try:
            self.ac_balance.tick()
        except Exception:
            log.exception("[ACBalance] tick failed")
        # BLE can mutate engine state while any tab is visible. Refresh every
        # frame, not only the active one, so returning to a tab never appears
        # to be the moment the command was received. This also advances a
        # phone-selected playback while the Pi is on another tab.
        for frame in self.frames.values():
            if hasattr(frame, "periodic_update"):
                frame.periodic_update()
        if self.signal_setup_visible:
            self.signal_setup_panel.periodic_update()
            self._paint_ble()
            self._paint_rx_options()
        stats = self.engine.get_stats()
        self._paint_mode()
        values = (("buffer", stats["buffer_fill"]), ("lost", stats["dropped_samples"]),
                  ("clipped", stats["clipped_samples"]))
        for key, value in values:
            label = self.footer_values[key][1]
            if label.cget("text") != str(value):
                label.configure(text=str(value), text_color=T.ERROR if key != "buffer" and value else T.INK)
        clock = time.strftime("%H:%M:%S")
        if self.clock_label.cget("text") != clock:
            self.clock_label.configure(text=clock)
        self._after_id = self.after(40, self.update_gui)

    def _paint_mode(self):
        """Footer chip: what the TX side is physically connected to."""
        if DRY_RUN:
            mode = ("mode_dry_run", T.WARN_INK, T.WARN_BG)
        elif self.engine.dac_manager.output_ok:
            mode = ("mode_hardware", T.OK, T.OK_BG)
        else:
            mode = ("mode_no_dac", T.ERROR, T.ERROR_BG)
        if mode != self._mode_shown:
            self._mode_shown = mode
            key, ink, fill = mode
            self.mode_label.configure(text=f"  {text(self.language, key)}  ", text_color=ink, fg_color=fill)

    def on_closing(self):
        if self._closing:
            return
        log.info("[CTkApp] Closing window")
        self._closing = True
        if getattr(self, "warmup", None) is not None:
            self.warmup.cancel()
        if hasattr(self, "_after_id"):
            self.after_cancel(self._after_id)
        if hasattr(self, "engine"):
            if getattr(self.engine, "recording", False):
                self.engine.stop_recording()
            self.engine.stop_simulation()
        self.frames["Neural"].shutdown()
        if self.signal_setup_window is not None:
            self.close_signal_setup(destroy=True)
        self.destroy()

    def request_shutdown(self):
        """Ask the Tk event loop to close safely on its next scheduled tick."""
        self._shutdown_requested = True
