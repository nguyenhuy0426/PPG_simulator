# Danh sách chức năng của PPG Simulator trên nhánh main, bản chốt (11/12/2026)

Rà từ mã nguồn của `main` bản chốt (giao diện, cài đặt, CLI, biến môi trường, BLE/MQTT, script). Cột **Loại**: *Người dùng* = có nút trên màn hình; *Kỹ thuật* = có trên màn hình nhưng dành cho đo đạc, hiệu chuẩn; *Ẩn* = không có nút, chỉ bật bằng tham số dòng lệnh, biến môi trường hoặc tệp cấu hình; *Tự động* = chạy nền, không có nút.

## 0. Thay đổi của bản chốt so với `71814237`

Các chức năng bị ẩn hoặc xoá vẫn chạy đầy đủ trên nhánh **`archive/full-features-2026-12-11`** (main tại `d397978a`, trước khi ẩn).

| Thay đổi | Trên main (bản chốt) | Nhánh lưu trữ |
|---|---|---|
| Trang Calibration / RX | **Ẩn**: không có trên thanh bên, `--page`, điện thoại (`view: calibration`, `cal` bị bỏ qua) | Đầy đủ |
| Menu tình trạng (Classic) | **Ẩn**: thay bằng nhãn cố định **Normal**; engine, lệnh BLE `condition` và `config.json` chỉ nhận Normal | Menu 6 tình trạng |
| Nút 3-Gaussian (Classic) | **Xoá**; lệnh `gauss` từ điện thoại bị bỏ qua. Dạng sóng 3-Gaussian vẫn là mặc định và chọn lại được trong Cài đặt → Amplitude & shape | Có nút |
| Nguồn "Fitted Gaussian" (PPG morphology) | **Xoá** (3-Gaussian đã có ở trang Classic) | Có |
| Nguồn "Real reference" (PPG morphology) | **Nguồn riêng** trong menu: thanh HR, có / không notch, DC, AC; **phát được ra LED** | Chỉ là đường so sánh |
| Firmware ESP32-S3 | Bản **hai cảm biến** MAX30102 (GPIO4/5) | Có |

## 1. Raspberry Pi 4 đang chạy bản nào

| Mục | Kết quả kiểm tra |
|---|---|
| Thư mục app | `~/final_project/PPG_simulator_raspi`, là bản chép bằng rsync, **không có git**, nên không có "nhánh" theo nghĩa git |
| So với main | Cài bản chốt ngày 11/12 bằng rsync. Băm SHA-256 của 1923 tệp được git theo dõi **trùng main `dcf77f03`**, trừ `config.json` (cố ý giữ cài đặt riêng của Pi). Đã xoá `ui/frames/calibration_frame.py` và `tests/test_calibration_frame.py` trên Pi. `server/secrets/`, `server/.env` và tệp mật khẩu Mosquitto của Pi không bị ghi đè |
| Bộ ghi C++ | `hw/native/max30102_flicker` dựng ngày 04/12 00:55 từ mã nguồn hiện tại của main |
| Trạng thái | App bản chốt **đang chạy** (unit tạm `ppg-simulator`, mở bằng `run_app.sh`). Đã kiểm tra trên Pi qua chính app: lệnh `view: calibration`, `cal`, `gauss` bị bỏ qua, `condition: 3` giữ Normal, trang PPG morphology chọn Real reference và phát ra LED (OPT101 thu sóng PPG ~105 mV p-p IR), không có lỗi trong journal. Không có user service cài sẵn: sau khi khởi động lại Pi, mở app bằng biểu tượng desktop |
| Tệp thừa trên Pi (không có trong main) | `pi_led_ppg.py`, `pi_red_flicker.py` (script bench cũ ở thư mục gốc), `bench/esp32s3_max30100_hr/pi_red_lane.py`, thư mục `.kilo/` (worktree của công cụ khác), `server/secrets/` (mật khẩu, token cục bộ: cần giữ, không đưa vào git) |

## 2. Thanh điều hướng và khung chung

| Chức năng | Loại | Mô tả |
|---|---|---|
| 3 trang trên thanh bên | Người dùng | Classic / Monitor, Recordings, PPG morphology (danh sách ở `ui/pages.py`) |
| Nút Phone (biểu tượng điện thoại) | Người dùng | Mở hộp "Connect a phone": mã QR để app Android quét, thông tin Bluetooth (tên, địa chỉ) và Internet (device id, broker); bật / tắt / thử lại BLE |
| Nút giao diện tối / sáng | Người dùng | Đổi theme, lưu vào `config.json` |
| Nút Setup | Người dùng | Mở cửa sổ Cài đặt (mục 4) |
| Dòng trạng thái | Người dùng | Đang phát, dry run, không thấy DAC, lỗi ghi DAC, đang hiệu chuẩn, đang phát clip, chế độ MAX30102 sắp chạy / đang chạy |
| Chân trang | Người dùng | Chế độ HARDWARE / DRY RUN / NO DAC, TX model 100 Hz, DAC target 200 Hz, Buffer, Lost, Clipped, phiên bản, đồng hồ |

## 3. Ba trang

### 3.1 Classic / Monitor

| Chức năng | Loại | Mô tả |
|---|---|---|
| Start output / Stop output | Người dùng | Bắt đầu, dừng phát ra hai LED |
| Record CSV / Save CSV | Người dùng | Ghi lệnh TX 100 Hz vào `dataset/` (phải đang phát) |
| Nhãn tình trạng | Người dùng | Chỉ hiển thị **Normal** (không chọn được tình trạng khác) |
| Thẻ HR, SpO₂ target, Respiration, Noise | Người dùng | Nút −/+ và thanh trượt: HR 10–300 bpm, SpO₂ 0–100 %, nhịp thở 1–150 lần/phút, nhiễu 0–1 |
| Nhãn trên thẻ | Người dùng | "RED AC manual", "AC/DC locked", loại nhiễu đang chọn trong Cài đặt |
| Khung TX | Người dùng | Đồ thị IR/RED, AC, DC, hệ số DAC AC |
| Khung RX | Người dùng | Tín hiệu A4 (IR) và A0 (RED) của hai OPT101; nhịp RX, nhịp thở RX, SpO₂ RX (kèm trạng thái đã / chưa hiệu chuẩn); báo tạm dừng khi ở chế độ MAX30102 |

### 3.2 Calibration / RX: đã ẩn

Chỉ có trên nhánh `archive/full-features-2026-12-11` (tín hiệu thử sin, đối chiếu TX–RX, SpO₂ calibration). Không có trang này thì không tạo được fit SpO₂ RX mới; làn RX dùng fit đã lưu, hoặc hệ số A, B của bộ phát và ghi *chưa hiệu chuẩn*.

### 3.3 Recordings

| Chức năng | Loại | Mô tả |
|---|---|---|
| Danh sách bản ghi | Người dùng | Chọn bản ghi; thông tin HR, SpO₂, nhịp thở, tình trạng, số mẫu |
| Play / Pause / Replay | Người dùng | Phát lại lệnh DAC ra LED (thay cho Classic) |
| Upload to DB | Người dùng | Chạm hai lần để gửi đúng tệp đó lên PostgreSQL (chỉ khi có cấu hình) |
| Delete | Người dùng | Chạm hai lần để xoá |
| RX trực tiếp | Người dùng | Đồ thị OPT101 bên phải (không thuộc bản ghi) |

### 3.4 PPG morphology (Neural)

| Chức năng | Loại | Mô tả |
|---|---|---|
| Nguồn dạng sóng | Người dùng | **Real reference** (nhịp train thật đã xử lý, chỉnh HR, có / không notch, phát ra LED), LSM-GAN (thử nghiệm), APFT-GAN (~1 phút sinh) |
| New sequence | Người dùng | Sinh cửa sổ 30 s mới |
| Thanh trượt | Người dùng | HR yêu cầu, HR min / max (APFT: 60–100 bpm), DC, AC IR |
| Play LED · 30 s, Position, Stop output | Người dùng | Phát clip ra LED, tua, dừng |
| Export CSV | Người dùng | Gửi cửa sổ sang điện thoại |
| Save to Recordings | Người dùng | Lưu cửa sổ thành bản ghi trên Pi |

## 4. Cửa sổ Cài đặt (Signal setup)

| Nhóm | Chức năng | Loại |
|---|---|---|
| Ngôn ngữ | English / Tiếng Việt | Người dùng |
| Kênh thu | **AC balance** bật/tắt (tự chỉnh AC gửi để AC thu bằng AC đặt); **Beep** bật/tắt (tiếng bíp mỗi nhịp thu) | Kỹ thuật / Người dùng |
| Tab Amplitude & shape | Dạng sóng (PPG, sine, triangle, square); cực tính (AC trên / dưới DC); DC IR/RED; AC IR/RED (RED "Auto" = theo SpO₂); output DC offset; AC gain; độ lõm notch; SpO₂ target; giữ AC khi đổi DC, giữ DC khi đổi AC/DC; thời điểm SP / DN / DP từng kênh (ms); nút Apply | Kỹ thuật |
| Tab Respiration | Nhịp thở, tỉ lệ hít:thở 1:N, biến thiên IR/RED %, điều biến baseline / biên độ / tần số (RSA), ngưng thở định kỳ (thời lượng, chu kỳ); Dynamics: HR đổi biên độ, SpO₂ đổi notch, biến thiên nhịp / loạn nhịp | Kỹ thuật |
| Tab Noise & calibration | Loại nhiễu (none, proportional, white, sine, powerline, motion), biên độ, tần số, seed, mức nhiễu tỉ lệ; hệ số SpO₂ A, B (SpO₂ = A − B·R) | Kỹ thuật |
| Tab MAX30102 | Ô bật chế độ MAX30102: hai LED chớp 1500 lần/s, DC 600 mV, IR AC 300 mV, RED AC theo SpO₂; OPT101 tạm dừng | Kỹ thuật |

## 5. Kết nối và điều khiển từ xa

| Chức năng | Loại | Mô tả |
|---|---|---|
| BLE GATT "MedicalSimulatorRPi" | Người dùng | Sóng 50 Hz, trạng thái 5 Hz; điện thoại gửi lệnh `hr`, `spo2`, `rr`, `noise`, `pi`, `condition`, `dc_ir_mv`, `dc_red_mv`, `ac_ir_mv`, `ac_red_mv`, `run`, `record`, `record_file`, `pb`, `pb_file`; yêu cầu trang `view` (`monitor`, `recordings`, `neural`), `beep`, `nn`, `rec`. `condition` khác 0, `gauss`, `cal`, `view: calibration` bị bỏ qua |
| BLE không cần ghép đôi | Ẩn (mặc định) | Mặc định nhận lệnh từ mọi thiết bị; `--ble-secure` chỉ nhận từ điện thoại đã ghép đôi |
| MQTT remote | Ẩn (tệp cấu hình) | Nhiều broker cùng lúc (Mosquitto trên Pi qua Tailscale, EMQX đám mây), cùng bộ lệnh như BLE, có luồng sóng và giao diện cho điện thoại; cấu hình `~/.config/ppg-simulator/remote.json` hoặc `PPG_MQTT_*` |
| Upload bản ghi | Ẩn (tệp cấu hình) | Gửi lên API (`server/api`, PostgreSQL) bằng token, chỉ khi người dùng chạm; hiện dùng HTTP thường |
| Ghép đôi bằng QR | Người dùng | Trong hộp Phone |
| App Android MedicalSimulator | Người dùng | Repo riêng; tự nối lại BLE (nhánh `fix/ble-auto-reconnect`, chưa push) |

## 6. Tham số dòng lệnh (`main.py`)

| Tham số | Tác dụng |
|---|---|
| `--dry-run` | Chạy không phần cứng |
| `--no-ble` | Tắt BLE |
| `--ble` | Cờ cũ, không còn tác dụng (BLE bật mặc định) |
| `--ble-only` | Chạy không giao diện: engine + BLE |
| `--ble-secure` / `--no-ble-secure` | Chỉ nhận lệnh BLE qua liên kết đã ghép đôi / nhận từ mọi thiết bị |
| `--no-remote` | Không chạy MQTT và upload dù có cấu hình |
| `--page Pathology/Playback/Neural` | Trang mở đầu |
| (mặc định) | Mỗi người dùng chỉ một phiên app; phiên thứ hai thoát với mã 75 |

## 7. Tính năng ẩn: biến môi trường

| Biến | Tác dụng |
|---|---|
| `PPG_DRY_RUN=1` | Như `--dry-run` |
| `PPG_LOG_ENABLED=0` | Tắt log |
| `PPG_DAC_RATE_HZ` | Tốc độ ghi DAC 100 / 200 / 500 / 1000 Hz (Pi mặc định 200) |
| `PPG_BLE_WAVEFORM_RATE`, `PPG_BLE_STATUS_RATE` | Tốc độ gửi sóng / trạng thái qua BLE |
| `PPG_BLE_CMD_FILE` | **Cổng gỡ lỗi**: mọi lần ghi tệp JSON này được áp dụng như lệnh của điện thoại |
| `PPG_BLE_EXTERNAL_ADV` | Quảng bá BLE bằng tiến trình ngoài (lỗi BlueZ trên một số kernel) |
| `PPG_FLICKER_NATIVE=0` | Dùng bộ ghi Python thay cho C++ |
| `PPG_MAX30102_LEDS` | `both` / `ir` / `red`: chỉ chớp một LED (kiểm tra lọt sáng) |
| `PPG_MAX30102_WRITE_HZ` | Tốc độ chớp 500–2000 lần/s (mặc định 1500) |
| `PPG_REMOTE_CONFIG`, `PPG_DEVICE_ID` | Đường dẫn tệp cấu hình từ xa, tên thiết bị |
| `PPG_MQTT_HOST`, `_PORT`, `_TLS`, `_USERNAME`, `_PASSWORD`, `_CA_FILE`, `_CERT_FILE`, `_KEY_FILE` | Cấu hình broker MQTT |
| `PPG_SYNC_URL`, `PPG_SYNC_TOKEN`, `PPG_SYNC_CA_FILE` | Cấu hình upload |
| `PPG_APP_LOCK_FD` | Nội bộ (khoá một phiên) |

## 8. Chạy nền tự động (không có nút)

| Chức năng | Mô tả |
|---|---|
| Dàn sẵn trang | 30–40 s sau khởi động dàn layout các trang ẩn và cửa sổ Cài đặt |
| Chống mất mẫu | Đóng băng GC, GIL 0,5 ms, bù trễ 40 ms cho luồng DAC |
| Cân bằng AC vòng kín | Mỗi 10 s so AC TX–RX (khi bật AC balance) |
| Ước lượng RX | Nhịp, nhịp thở, SpO₂ từ OPT101 |
| Tiếng bíp | Một luồng `aplay`, 880 Hz mỗi nhịp thu |
| An toàn đầu ra | Đưa DAC về 0 V khi dừng hoặc thoát |
| MAX30102 | Tạm dừng OPT101; một tiến trình C++ ghi hai DAC |
| Lưu cấu hình | Lưu `config.json` khi thoát |
| BLE / MQTT | Chỉ gửi notify khi có điện thoại đăng ký; tự nối lại MQTT |

## 9. Khoá trong `config.json`

`language`, `theme`, `ble_enabled`, `condition`, `heart_rate`, `perfusion_index`, `spo2`, `resp_rate`, `noise_level`, `dicrotic_notch`, `amplification`, `edit_mode`, `spo2_coeff_a`, `spo2_coeff_b`, `dc_ir_mv`, `dc_red_mv`, `ac_polarity`, `max30102_mode`, `waveform`, `ac_ir_mv`, `ac_red_mv`, `output_dc_offset_mv`, `lock_ac`, `lock_dc`, thời điểm `sp/dn/dp_ms_ir/red`, các khoá hô hấp, ngưng thở, nhiễu, `hr_amplitude_enabled`, `spo2_coupling_enabled`, `variability_enabled`, và các khoá giữ nguyên khi lưu: `calib_tolerance_mv`, `rx_spo2_calibration`, `beep_enabled`, `ac_balance_enabled`, `ac_gain_table`.

## 10. Script và công cụ (không thuộc giao diện)

| Nhóm | Tệp |
|---|---|
| Cài đặt, chạy | `scripts/setup_rpi_ubuntu24.sh`, `setup_laptop_venv.sh`, `install_desktop_launcher.sh`, `install_user_service.sh`, `launch_ppg_simulator.sh`, `deploy_and_run.sh`, `make -C hw/native` |
| Kiểm tra | `verify_rpi_env.py`, `verify_laptop_env.py`, `system_check_hw.py`, `smoke_ui.py`, `smoke_neural_ui.py`, `smoke_rx_monitor.py`, `measure_ui_load.py`, `verify_waveform_hardware.py`, `park_dacs.py` |
| Máy chủ | `server/pi_broker/` (Mosquitto trên Pi), `server/api/` + `docker-compose.yml` (API, PostgreSQL, Mosquitto) |
| Firmware ESP32-S3 | `firmware/esp32s3_max30102`: bản **hai cảm biến** (đưa lên main ngày 11/12, build thành công, chưa nạp lại). Khi chạy cả hai LED cần gửi `sr 3`, `avg 2`. Lệnh serial: `led`, `range`, `sr`, `avg`, `stream`, `ch`, `rd`, `info` |
| Báo cáo, ML | `ml/`, các script `build_*`, `generate_*`, `apft_*`: không chạy cùng app |
