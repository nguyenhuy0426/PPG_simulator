"""Small, dependency-free UI vocabulary for the application shell."""

LANGUAGE_EN = "en"
LANGUAGE_VI = "vi"
LANGUAGES = {LANGUAGE_EN: "English", LANGUAGE_VI: "Tiếng Việt"}

_TEXT = {
    LANGUAGE_EN: {
        "title": "PPG Simulator • Optical signal workstation", "workstation": "OPTICAL SIGNAL WORKSTATION",
        "simulation": "SIMULATION / NO HARDWARE", "hardware": "HARDWARE MODE",
        "classic": "Classic / Monitor", "calibration": "Calibration / RX",
        "recordings": "Recordings", "neural": "PPG morphology", "ready": "Ready",
        "research": "Research simulator", "settings": "Signal setup", "language": "Language",
        "settings_short": "Setup", "theme_dark": "Dark theme", "theme_light": "Light theme",
        "language_hint": "Choose the display language. Technical abbreviations and units remain unchanged.",
        "language_applied": "Language saved. Main navigation was updated.", "standby": "STANDBY",
        "ble": "Phone (BLE)", "ble_turn_on": "Turn on", "ble_turn_off": "Turn off", "ble_retry": "Retry",
        "ble_off": "Off", "ble_starting": "Starting…", "ble_stopping": "Stopping…",
        "ble_advertising": "Waiting for phone", "ble_connected": "Phone connected", "ble_error": "Error",
        "ble_disabled": "Disabled",
        "ble_hint_off": "Turn on so the phone can find this Pi.",
        "ble_hint_advertising": "In the phone app press SCAN and choose {name}.",
        "ble_hint_connected": "The phone can now control this simulator.",
        "ble_hint_error": "BLE is not available: {error}",
        "ble_hint_disabled": "The app was started with --no-ble.",
        "pair_short": "Phone", "pair_title": "Connect a phone",
        "pair_wait": "Preparing the code…", "pair_close": "Close",
        "pair_how": "In the phone app: tap the connect icon, then \"Scan the Pi's QR code\". The phone remembers "
                    "this Pi and reconnects by itself next time.",
        "pair_ble": "Bluetooth: {name} ({address})",
        "pair_net": "Internet: device {device} via {host}",
        "pair_no_net": "Internet: not set up on this Pi (Bluetooth only)",
        "pair_error": "No QR code: {error}",
        "running": "RUNNING", "tx_ready": "TX DAC READY", "tx_unavailable": "TX DAC UNAVAILABLE",
        # Footer
        "mode_dry_run": "DRY RUN", "mode_hardware": "HARDWARE", "mode_no_dac": "NO DAC",
        "tx_model": "TX model", "dac_target": "DAC target", "buffer": "Buffer", "lost": "Lost",
        "clipped": "Clipped",
        # Classic page
        "tx_card": "TX output signal", "rx_card": "RX received signal", "beep_on": "Beep: on", "beep_off": "Beep: off",
        "acbal_on": "AC balance: on", "acbal_off": "AC balance: off",
        "rx_options": "Receiver",
        "rx_options_hint": "AC balance trims the sent AC so the received AC matches the set AC (Classic). "
                           "Beep sounds on each received beat.",
        "record": "Record CSV", "save_record": "Save CSV", "start": "Start output", "stop": "Stop output",
        "hr": "Heart rate", "spo2": "SpO₂ target", "rr": "Respiration", "noise": "Noise", "badge_noise_kind": "{kind} in Settings",
        "red_manual": "manual", "red_follows": "from SpO₂", "red_negative": "R < 0, clamped",
        "badge_red_manual": "RED AC manual", "badge_locked": "AC/DC locked",
        "tx_idle": "Output is off", "tx_idle_sub": "Press Start output; DACs hold 0 V until then",
        "status_emitting": "Driving the LEDs.",
        "status_emitting_detail": "IR (0x{ir:02X}) and RED (0x{red:02X}) receive commands at {rate} Hz.",
        "status_dry": "Simulation running.",
        "status_dry_detail": "Dry run: no DAC is written and no LED is driven.",
        "status_no_dac": "Signal computed, DAC not responding.",
        "status_no_dac_detail": "No MCP4725 at 0x{ir:02X}/0x{red:02X}; the LEDs are not driven.",
        "status_dac_errors": "DAC write errors.",
        "status_dac_errors_detail": "IR errors {ir_err}, RED errors {red_err}; check the I²C wiring.",
        "status_calibrating": "Calibration sine running.",
        "status_clip": "30-second sequence playing.",
        "status_stopped": "Output stopped.",
        "status_stopped_detail": "DACs held at 0 V (LEDs off).",
        "status_stopped_no_dac": "No MCP4725 found at 0x{ir:02X}/0x{red:02X}; output stays off.",
        "status_max30102": "MAX30102 mode running.",
        "status_max30102_detail": "IR (0x{ir:02X}) and RED (0x{red:02X}) are driven, {rate} on/off writes/s each; OPT101 paused. "
                                  "Turn it off in Settings → MAX30102.",
        "status_max30102_armed": "MAX30102 mode is on: Run will switch both LEDs on and off and pause the OPT101s "
                                 "(Settings → MAX30102).",
        "applied": "Applied to the generator.", "csv_saved": "CSV saved in dataset/.",
        "record_needs_run": "Start output before recording.", "record_failed": "Recording could not start.",
        "gaussian_selected": "Original 3-Gaussian shape selected.",
    },
    LANGUAGE_VI: {
        "title": "Trình mô phỏng PPG • Trạm tín hiệu quang học", "workstation": "TRẠM TÍN HIỆU QUANG HỌC",
        "simulation": "MÔ PHỎNG / KHÔNG PHẦN CỨNG", "hardware": "CHẾ ĐỘ PHẦN CỨNG",
        "classic": "Cổ điển / Theo dõi", "calibration": "Hiệu chuẩn / RX",
        "recordings": "Bản ghi", "neural": "Hình thái PPG", "ready": "Sẵn sàng",
        "research": "Trình mô phỏng nghiên cứu", "settings": "Thiết lập tín hiệu", "language": "Ngôn ngữ",
        "settings_short": "Thiết lập", "theme_dark": "Giao diện tối", "theme_light": "Giao diện sáng",
        "language_hint": "Chọn ngôn ngữ hiển thị. Viết tắt kỹ thuật và đơn vị được giữ nguyên.",
        "language_applied": "Đã lưu ngôn ngữ. Thanh điều hướng đã được cập nhật.", "standby": "CHỜ",
        "ble": "Điện thoại (BLE)", "ble_turn_on": "Bật", "ble_turn_off": "Tắt", "ble_retry": "Thử lại",
        "ble_off": "Đang tắt", "ble_starting": "Đang khởi động…", "ble_stopping": "Đang dừng…",
        "ble_advertising": "Đang chờ điện thoại", "ble_connected": "Đã kết nối điện thoại", "ble_error": "Lỗi",
        "ble_disabled": "Không dùng",
        "ble_hint_off": "Bật lên để điện thoại tìm thấy Pi này.",
        "ble_hint_advertising": "Trong app trên điện thoại, bấm SCAN rồi chọn {name}.",
        "ble_hint_connected": "Điện thoại đã có thể điều khiển trình mô phỏng.",
        "ble_hint_error": "BLE không khả dụng: {error}",
        "ble_hint_disabled": "App được chạy với --no-ble.",
        "pair_short": "Điện thoại", "pair_title": "Kết nối điện thoại",
        "pair_wait": "Đang tạo mã…", "pair_close": "Đóng",
        "pair_how": "Trong app điện thoại: chạm biểu tượng kết nối, chọn \"Quét mã QR của Pi\". Điện thoại nhớ "
                    "Pi này và lần sau tự kết nối lại.",
        "pair_ble": "Bluetooth: {name} ({address})",
        "pair_net": "Internet: thiết bị {device} qua {host}",
        "pair_no_net": "Internet: Pi này chưa cài (chỉ Bluetooth)",
        "pair_error": "Không tạo được mã QR: {error}",
        "running": "ĐANG CHẠY", "tx_ready": "DAC TX SẴN SÀNG", "tx_unavailable": "DAC TX KHÔNG SẴN SÀNG",
        "mode_dry_run": "MÔ PHỎNG", "mode_hardware": "PHẦN CỨNG", "mode_no_dac": "KHÔNG CÓ DAC",
        "tx_model": "Mô hình TX", "dac_target": "DAC đích", "buffer": "Bộ đệm", "lost": "Mất mẫu",
        "clipped": "Cắt đỉnh",
        "tx_card": "Tín hiệu phát TX", "rx_card": "Tín hiệu thu RX", "beep_on": "Tiếng bíp: bật", "beep_off": "Tiếng bíp: tắt",
        "acbal_on": "Cân bằng AC: bật", "acbal_off": "Cân bằng AC: tắt",
        "rx_options": "Kênh thu",
        "rx_options_hint": "Cân bằng AC chỉnh AC phát để AC thu khớp AC đặt (Classic). "
                           "Tiếng bíp kêu theo mỗi nhịp thu được.",
        "record": "Ghi CSV", "save_record": "Lưu CSV", "start": "Phát", "stop": "Dừng phát",
        "hr": "Nhịp tim", "spo2": "SpO₂ mục tiêu", "rr": "Nhịp thở", "noise": "Nhiễu", "badge_noise_kind": "{kind} trong Settings",
        "red_manual": "đặt tay", "red_follows": "theo SpO₂", "red_negative": "R < 0, đã kẹp",
        "badge_red_manual": "Tách AC RED", "badge_locked": "Khoá AC/DC",
        "tx_idle": "Chưa phát", "tx_idle_sub": "Nhấn Phát để bắt đầu; DAC giữ 0 V cho tới lúc đó",
        "status_emitting": "Đang phát ra LED.",
        "status_emitting_detail": "IR (0x{ir:02X}) và RED (0x{red:02X}) nhận lệnh ở {rate} Hz.",
        "status_dry": "Đang chạy mô phỏng.",
        "status_dry_detail": "Dry-run: không ghi DAC, LED không được điều khiển.",
        "status_no_dac": "Đang tính tín hiệu, DAC không phản hồi.",
        "status_no_dac_detail": "Không thấy MCP4725 ở 0x{ir:02X}/0x{red:02X}; LED không được điều khiển.",
        "status_dac_errors": "Lỗi ghi DAC.",
        "status_dac_errors_detail": "IR lỗi {ir_err}, RED lỗi {red_err}; kiểm tra dây I²C.",
        "status_calibrating": "Đang phát sine hiệu chuẩn.",
        "status_clip": "Đang phát chuỗi 30 giây.",
        "status_stopped": "Đã dừng phát.",
        "status_stopped_detail": "DAC giữ 0 V (LED tắt).",
        "status_stopped_no_dac": "Không thấy MCP4725 ở 0x{ir:02X}/0x{red:02X}; đầu ra vẫn tắt.",
        "status_max30102": "Đang phát chế độ MAX30102.",
        "status_max30102_detail": "IR (0x{ir:02X}) và RED (0x{red:02X}) cùng được phát, mỗi LED bật/tắt {rate} lần/giây; OPT101 tạm dừng. "
                                  "Tắt ở Cài đặt → MAX30102.",
        "status_max30102_armed": "Chế độ MAX30102 đang bật: bấm Phát sẽ bật/tắt cả hai LED và tạm dừng OPT101 "
                                 "(Cài đặt → MAX30102).",
        "applied": "Đã áp dụng cho bộ phát.", "csv_saved": "Đã lưu CSV vào dataset/.",
        "record_needs_run": "Hãy Phát trước khi ghi.", "record_failed": "Không bắt đầu ghi được.",
        "gaussian_selected": "Đã chọn dạng 3-Gaussian gốc.",
    },
}

# Condition presets keep their model names (CONDITION_NAMES) as identifiers;
# these are display labels only, in the same order.
CONDITION_LABELS = {
    LANGUAGE_EN: ("Normal", "Arrhythmia", "Weak perfusion", "Vasoconstriction",
                  "Strong perfusion", "Vasodilation"),
    LANGUAGE_VI: ("Bình thường", "Loạn nhịp", "Tưới máu yếu", "Co mạch",
                  "Tưới máu mạnh", "Giãn mạch"),
}


def normalise_language(value):
    return value if value in LANGUAGES else LANGUAGE_EN


def text(language, key):
    language = normalise_language(language)
    return _TEXT[language].get(key, _TEXT[LANGUAGE_EN].get(key, key))


def condition_labels(language):
    return CONDITION_LABELS[normalise_language(language)]
