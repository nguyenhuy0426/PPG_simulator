# Tài nguyên, bảo mật và tối ưu của app trên Raspberry Pi 4 (29/11/2026)

Nhánh `claude/pi4-perf-security-1f4895`, cắt từ `a668e004` (= `feature/remove-psf` + bản thảo RBE). Đây là phép đo kỹ
thuật của một bộ mô phỏng nghiên cứu, không phải thiết bị y tế.

## Tóm tắt

- **RAM:** app GUI dùng ~75 MB RSS (PSS ~60 MB, USS ~57 MB), 13–17 luồng, 23–29 fd (đỉnh tạm 35 khi bộ ghi khởi
  động). Bộ ghi MAX30102 thêm 11,4 MB (Python) hoặc 2,8 MB (C++). Worker model là tiến trình riêng: LSM-GAN 220 MB, APFT-GAN ~650 MB (sampler gốc 970 MB),
  trả lại hết khi xong.
- **CPU từng nhân (trước):** nghỉ 19–23 % mỗi nhân, MAX30102 35–37 %, Classic 35–38 %; app 42 % một nhân khi nghỉ,
  46 % ở MAX30102 (cộng 42 % của bộ ghi), 69 % ở Classic. Sinh model: một nhân 100 %, ba nhân kia 25–38 %. Nhiệt độ
  62–76 °C, **không throttle** trong mọi lần đo.
- **Leak:** không thấy. Chạy 30,8 phút: +0,67 MB/giờ rồi bão hòa (tiến trình 12,9 h chỉ lớn hơn ~1 MB), số object
  Python, luồng, fd phẳng. Bản nhánh chạy 29,8 phút: +0,37 MB/giờ, object 50 312 → 50 298, bộ ghi C++ 2,8 MB không
  đổi. Không có số đo nào cho thấy cần `MALLOC_ARENA_MAX`.
- **Đã tối ưu (5 commit, tín hiệu trùng bit):** BLE thôi notify khi không có ai đăng ký (−4,5 đến −5,2 điểm % một
  nhân), `SignalDAC` thôi thức 2000 lần/s (−6,5 điểm ở MAX30102, −3,6 ở Classic), bộ ghi MAX30102 viết lại bằng
  **C++** (−11,5 điểm, −8,6 MB RSS), checksum model băm theo khối, APFT nạp bằng `mmap` (−384 MB bộ nhớ ẩn danh). Kết quả: app + bộ ghi ở MAX30102 **89 → 66 % một nhân**;
  app nghỉ **42 → 36 %**; Classic **69 → 61 %**.
- **Giữ nguyên tín hiệu:** chuỗi mã DAC trùng bit (mọi điều kiện, cả hai chế độ, x86_64 và Pi), hash đầu ra LSM/APFT
  trùng, thời điểm tick DAC không đổi, MAX30102 thật đọc `OK` 61/61 với bộ ghi C++ (HR 73,6 bpm, đặt 75).
- **Chưa chữa (đã có bản sửa chờ duyệt):** với GUI, ring TX tràn sau ~3 phút Classic và ~37 phút MAX30102 vì luồng DAC
  chờ GIL và GC. Ghép thử commit `41854016` của nhánh `claude/goofy-hodgkin-eaab4d` thì ring đứng yên (mục 6.5).
- **Bảo mật:** không có secret trong repo hay lịch sử git. Mức Cao: BLE nhận lệnh từ bất kỳ thiết bị nào, không cần
  ghép đôi. Mức Trung bình: upload qua HTTP, dùng chung mật khẩu MQTT, khóa CA nằm trên Pi, SSH cho đăng nhập mật khẩu.
  **Database chưa mã hóa** (SQLite outbox trên Pi, PostgreSQL trên server thử). Chi tiết ở mục 7.
- **Hệ thống:** overlay `w1-gpio` (không dùng) làm luồng kernel tốn 9,5–18,8 % một nhân; nên gỡ (cần `sudo` + khởi
  động lại, chưa làm).

## 1. Mức kiểm chứng của từng kết quả

| Ký hiệu | Nghĩa |
|---|---|
| **[Pi]** | Chạy thật trên Raspberry Pi 4 (Ubuntu 24.04, kernel 6.8.0-1068-raspi, Python 3.12.3, torch 2.5.1), app có GUI |
| **[Pi+HW]** | Như [Pi], kèm đầu thu thật: ESP32-S3 + MAX30102 (`firmware/esp32s3_max30102` đang chạy sẵn, không nạp lại), đọc báo cáo `R,` qua USB serial của laptop |
| **[host]** | Test hoặc script chạy trên laptop x86_64 (dry-run, không phần cứng) |
| **[đọc mã]** | Suy ra từ mã nguồn hoặc cấu hình, chưa đo |

Không có phép đo nào ở đây đo điện áp DAC, dòng LED hay đường quang. "Tín hiệu không đổi" được kiểm bằng chuỗi mã DAC
(trùng bit) và hash đầu ra model, cộng với đầu thu MAX30102 thật cho bộ ghi nhấp nháy.

## 2. Trạng thái Pi lúc bắt đầu

- `~/final_project/PPG_simulator_raspi` trên Pi là bản rsync, file `.git` của nó trỏ tới một worktree trên laptop nên
  `git` không chạy được ở đó. Đối chiếu hash blob từng file: **79/79 file nguồn của app trùng `adc55712`/`a668e004`**.
  Chỉ `config.json` khác (cấu hình của người dùng). Còn thừa `core/interpreter_tuning.py` và `tests/test_gil_stalls.py`
  (của phiên GIL ngày 15/11), nhưng `main.py` trên Pi không import chúng.
- App chạy dưới unit tạm `ppg-simulator.service` (systemd-run, `PYTHONNOUSERSITE=1 PYTHONUNBUFFERED=1`). Lúc bắt đầu
  app đã chạy 12,9 h, ở trang Neural, đầu ra tắt, RX OPT101 đang thu. MAX30102 mode bật trong `config.json`.
- `vcgencmd` báo `Can't open device file: /dev/vcio` (user `huy` không thuộc nhóm `video`). Nhiệt độ lấy từ
  `/sys/class/thermal/thermal_zone0/temp`, cờ throttle từ `/sys/devices/platform/soc/soc:firmware/get_throttled`
  (cùng giá trị `vcgencmd get_throttled` đọc). Cờ throttle luôn là `0` trong mọi lần đo dưới đây.
- Công cụ: có `mpstat`, `pidstat`, `gcc`/`g++` 13.3 (aarch64). Không có `py-spy`, `perf`, `valgrind`, `gitleaks`. Vì
  vậy profile dùng một bộ lấy mẫu stack viết bằng thư viện chuẩn (`tools/probe/sitecustomize.py`). Không tải hay cài
  thêm công cụ nào.
- `config.json` chính được sao lưu trước khi đo (`~/.cache/ppg-perf/config.json.before-perf-20261129`). Lúc kết thúc,
  app chính chạy lại từ thư mục chính với đúng môi trường cũ, trang Neural (khác duy nhất: thêm `--page Neural` trên
  dòng lệnh, lúc đầu trang này được chọn bằng tay). Hash `config.json` trước và sau trùng nhau.

## 3. Cách đo

Mọi script nằm trong `tools/`, dữ liệu thô trong `raw/`. Lệnh chạy trên Pi từ thư mục app tương ứng.

| Script | Việc |
|---|---|
| `tools/measure.sh NAME SECONDS` | Chạy song song `tools/sampler.py`, `mpstat -P ALL 1`, `pidstat -t -u -r -h 1` trên app đang chạy |
| `tools/sampler.py` | Mỗi giây: CPU từng nhân (`/proc/stat`); CPU từng luồng của app và **mọi tiến trình con** (bộ ghi MAX30102, `aplay` của tiếng bíp); số luồng, số fd. Mỗi 5 s: Rss/Pss/USS từ `/proc/<pid>/smaps_rollup`. Nhiệt độ, xung CPU0, cờ throttle |
| `tools/probe/sitecustomize.py` | Chỉ nạp qua `PYTHONPATH` khi đo, không thuộc app. Ghi bảng tên luồng Python ↔ TID mỗi 30 s, số object và số lần GC. Tùy chọn: lấy mẫu stack 100 Hz (`PPG_PERF_SAMPLE_HZ`), `tracemalloc` (`PPG_PERF_TRACEMALLOC`), đóng dấu thời gian từng tick DAC (`PPG_PERF_DACTIME`: bọc `SignalEngine._pop_dac_sample`, cả Classic lẫn MAX30102) |
| `tools/run_app.sh` | Khởi động lại app thành unit `ppg-simulator` như `scripts/deploy_and_run.sh`; dừng bản đang chạy bằng `systemctl --user stop` (SIGTERM đúng PID chính, app tự tắt và đỗ DAC về 0 V), không dùng `pkill -f` |
| `tools/ui.sh` | Chụp cửa sổ app, bấm nút qua XTEST (dùng biến X của chính tiến trình app) |
| `tools/model_bench.py` | Gọi đúng lệnh worker GUI gọi (`python -m core.sequence_worker`, `OMP_NUM_THREADS=1`) với seed cố định; đo thời gian, RAM đỉnh (`wait4` → `ru_maxrss`), SHA-256 của mẫu đầu ra. Lần "nguội" xóa torch và model khỏi page cache bằng `posix_fadvise(DONTNEED)` (không cần root). Tách pha: import torch / checksum / nạp / suy luận |
| `tools/flicker_bench.py` | App phải **dừng** (script từ chối chạy nếu unit đang active). Chạy bộ ghi Python và bộ ghi C++ trên bus thật, cấp mức 200 Hz qua stdin như `SignalEngine`, đóng dấu thời gian sau mỗi lần ghi I2C |
| `tools/golden_outputs.py` | Dry-run, không I2C: chạy engine từng tick như luồng sinh và rút ring như luồng DAC; SHA-256 chuỗi mã DAC cho mọi điều kiện Classic, MAX30102 mode, clip, calibration và lịch của bộ ghi nhấp nháy (đồng hồ giả) |
| `tools/esp_reports.py` | Tóm tắt báo cáo `R,` 1 lần/giây của ESP32-S3 + MAX30102 (bỏ cảm biến thứ hai `s2`, không đặt ở LED) |
| `tools/deploy_test_dir.sh` | Đưa một commit vào `~/ppg_perf_test`, `~/ppg_perf_base` hoặc `~/ppg_perf_combo` trên Pi (phía Pi: `tools/deploy_remote.sh`). Thư mục app chính không bị đụng; dùng chung `.venv` và checkpoint APFT qua symlink, `config.json` là bản sao riêng |
| `tools/apft_mmap_bench.py` | APFT nạp copy so với nạp `mmap`, mỗi lần một tiến trình mới: thời gian từng pha, `RssAnon`/`RssFile`, hash cửa sổ |
| `tools/summarize.py`, `tools/dac_ticks.py`, `tools/model_cores.py` | Tóm tắt một lần đo (CPU nhân/luồng/tiến trình con, bộ nhớ, xu hướng MB/giờ), thống kê tick DAC từ `probe.log`, CPU từng nhân trong từng pha của model bench |

Kịch bản: **nghỉ** (GUI, đầu ra tắt, RX OPT101 đang thu và vẽ), **MAX30102** (trang Pathology, Phát: bộ ghi 1500
lần/s, IR 0, RX tạm dừng, tiếng bíp bật), **Classic** (MAX30102 mode tắt: hai DAC 200 Hz, RX thu), **sinh model**
(LSM-GAN, APFT-GAN một đoạn, APFT-GAN tìm khoảng HR 60–100 như GUI, sampler gốc để tham khảo), và **chạy dài**
(MAX30102, 30,8 phút bản gốc và 29,8 phút bản nhánh) để xem xu hướng bộ nhớ, fd, luồng. Phần trăm CPU của tiến
trình hay luồng tính theo **một nhân** (100 % = một nhân Cortex-A72 bận hết). Cột "nhân" là phần trăm bận của từng nhân, kể cả desktop GNOME/Xwayland.

## 4. Hiện trạng trước khi sửa **[Pi]**

### 4.1 CPU và RAM theo kịch bản

App (tiến trình `main.py`) và tiến trình con, mỗi kịch bản 85–120 s, bỏ 5 s đầu. Thư mục `raw/<tên lần đo>/`.

| Kịch bản (lần đo) | Nhân 0 / 1 / 2 / 3 (% bận, TB) | App (% một nhân, TB / p95) | Tiến trình con (% một nhân) | App RSS / PSS / USS (MB) | Luồng / fd | Nhiệt độ (°C) |
|---|---|---|---|---|---|---|
| Nghỉ, app đã chạy 12,9 h (`s0_idle_neural_13h_noprobe`) | 19,5 / 21,2 / 19,5 / 22,8 | 42,2 / 47 | – | 76,2 / 61,4 / 57,7 | 13 / 23 | 63,3–65,7 |
| Nghỉ, trang Neural, app mới khởi động (`s1_idle_neural_fresh`) | 20,2 / 21,5 / 19,1 / 21,8 | 41,7 / 46 | – | 75,5 / 60,7 / 57,1 | 14 / 24 | 63,3–65,7 |
| Nghỉ, trang Pathology (`s2_idle_pathology`) | 19,9 / 21,9 / 20,4 / 22,2 | 41,9 / 48 | – | 75,4 / 60,5 / 56,9 | 14 / 24 | 63,8–66,7 |
| MAX30102, HR 75 (`s3_max30102_run`) | 36,7 / 35,8 / 34,5 / 34,6 | 45,7 / 51 | bộ ghi Python 41,6; `aplay` 1,7 | 75,9 / 60,6 / 57,3 | 16 / 27 | 66,2–69,1 |

Bộ ghi Python (`hw/max30102_flicker.py`): RSS 11,4 MB, PSS 6,4 MB, USS 5,3 MB. Cờ throttle `0` trong mọi lần đo; xung
CPU0 dao động 700–1800 MHz (governor `ondemand`, 600–1800 MHz).

### 4.2 Luồng nào ăn CPU (% một nhân)

Tên luồng lấy từ `threading` qua probe (Python 3.12 không đặt tên luồng ở mức OS).

| Luồng | Nghỉ | MAX30102 | Việc |
|---|---|---|---|
| `MainThread` (Tk) | 23,6 | 19,7 | vẽ TX/RX (`ui/trace_view.py`), xử lý RX (`ui/rx_monitor.py`, `core/rx_filter.py`, `core/rx_heart_rate.py`) |
| `ble-server` | **8,6** | **8,1** | asyncio của bless: notify 50 Hz waveform + status 5 Hz + stream + UI, **không có điện thoại nào kết nối** |
| `OPT101Rx` | 7,0 | (tạm dừng) | đọc ADC Grove 2 kênh × 100 Hz qua I2C |
| `SignalDAC` | – | **9,4** | ring → bộ ghi, 200 tick/s |
| `SignalGen` | – | 5,2 | model PPG 100 Hz |
| `PulseTone`, `PulseToneStream`, MQTT, `record-sync`, còn lại | ~2 | ~3 | |

Ngoài app: Xwayland ~17 %, `w1_bus_master1` (luồng kernel của overlay 1-wire) **9,5–18,8 %**, dbus-daemon ~3 %,
bluetoothd ~3 %, gnome-shell ~4 % (`pidstat -u 20`, app nghỉ).

Profile lấy mẫu stack 100 Hz lúc nghỉ (`PPG_PERF_SAMPLE_HZ=100`, 90 s): `ble-server` nằm trong
`dbus_next ... message_bus.write_callback` ở 10 % số mẫu, tức thời gian ghi tín hiệu D-Bus. `SignalDAC` thức dậy
~2000 lần/s (`LOOP_YIELD_S = 0.5 ms`) để làm 200 tick. Phần Python của luồng Tk là `trace_view._patch` (`itemcget`,
`coords`), `rx_monitor.periodic_update`, `rx_filter.update`, `rx_heart_rate`.

### 4.3 Sinh model (app GUI đang chạy nghỉ ở trang Neural)

`tools/model_bench.py`, cùng lệnh worker GUI gọi. Worker chạy 1 luồng: lúc sinh, một nhân bận ~100 %, ba nhân kia
25–38 % (GUI và desktop) (`tools/model_cores.py`). RAM đỉnh = `ru_maxrss` của worker.

| Model | Thời gian | RAM đỉnh | Ghi chú |
|---|---|---|---|
| LSM-GAN, nguội (page cache đã xóa) | 15,8 s | 220 MB | |
| LSM-GAN, ấm (3 lần) | 7,2 / 7,3 / 7,2 s | 220 MB | trong đó `import torch` 5,5 s, nạp 0,1 s, sinh 0,28 s |
| APFT-GAN, 1 đoạn 75 bpm (`apft_fast`, như app) | 63,6 s | 649 MB | import 5,8 s, SHA-256 checkpoint 383 MB 3,5 s, nạp 6,2 s, sinh 41,8 s |
| APFT-GAN, tìm HR 60–100 (đường GUI), 1 lô 8 đoạn | 68,4 s | 659 MB | đo được 78,6 bpm |
| APFT sampler gốc (`PhysiGPT.integrate`, build + `load_state_dict`) | 94,3 s (sinh 81,0 s) | **970 MB** | chỉ để tham khảo; app không dùng đường này |

`import torch` 7,3 s theo `-X importtime` (`torch._C` 1,4 s, `torch._prims` 1,2 s, `torch._meta_registrations` 2,4 s
tích lũy): nằm bên trong torch, mã app không bớt được.

### 4.4 Leak, phân mảnh

- Chạy dài **30,8 phút** ở MAX30102 (`L0_leak_max30102_base`): RSS app 74,3 → 74,9 MB, độ dốc **+0,67 MB/giờ** (USS
  +0,68 MB/giờ); số object Python 50 256 → 50 291; luồng 16–17; fd 27 (đỉnh tạm 35 khi bộ ghi khởi động). Bộ ghi
  Python: RSS 11,4 MB, phẳng.
- Tiến trình đã chạy **12,9 h** (nghỉ): RSS 76,2 MB, chỉ hơn tiến trình mới 0,7–1,8 MB. Nếu +0,67 MB/giờ kéo dài thì
  sau 13 h phải là ~83 MB. Vậy phần tăng đầu bão hòa (cache, arena của malloc), không phải leak tuyến tính.
- Sau khi sửa, chạy dài **29,8 phút** cùng kịch bản với bộ ghi C++ (`L1_leak_max30102_branch`): RSS 73,4 → 73,8 MB
  (+0,37 MB/giờ), object Python 50 312 → 50 298, luồng 16–17, fd 27–29, bộ ghi C++ RSS 2,8 MB và CPU 29,8 % suốt lần
  chạy. App 32,4 % một nhân (gốc 44,9 %), các nhân TB 31,2 % (gốc 36,0 %). Tick DAC như gốc (TB 5,0246 ms, sd 2,37 ms)
  và ring vẫn đầy thêm 29,1 mẫu/phút (30 → 890).
- Không có queue không giới hạn ở đường nóng: ring TX cố định 1024, `deque(maxlen=...)` cho lịch sử hiển thị (1200),
  ghi CSV (6000), stream BLE (100), lệnh playback (16). Worker model là tiến trình riêng, thoát sau mỗi lần sinh nên
  bộ nhớ torch được trả hết cho OS. `TemporaryFile` của worker được đóng ở `_finish_inference`.
- Phân mảnh (glibc arena): app 13–17 luồng, RSS 75 MB, không tăng theo thời gian. Không có số đo nào cho thấy cần
  `MALLOC_ARENA_MAX`, nên **không đặt**.
- **Không phải bộ nhớ nhưng ảnh hưởng độ mượt:** trong 30,8 phút đó ring TX đầy dần **27,4 mẫu/phút** (24 → 847 trên
  1024), overrun 0 tới lúc dừng. Ngoại suy: ring đầy và bắt đầu bỏ mẫu ở khoảng **phút 37** của một lần phát liên tục.
  Tick DAC: trung bình 5,025 ms (đích 5,000), sd 2,37 ms, p99 13,5 ms, max 78 ms, ~394 khoảng/phút dài hơn 2 chu kỳ.
  Đây đúng là hiện tượng phiên 15/11 đã chẩn đoán (GC và GIL chặn luồng DAC, catch-up của DAC 20 ms so với 40 ms của
  luồng sinh). Bản sửa nằm ở commit `41854016` trên nhánh `claude/goofy-hodgkin-eaab4d`, **chưa merge**.

## 5. Đã sửa trên nhánh (mỗi thay đổi một commit)

### 5.1 BLE chỉ notify khi có central đăng ký — `35813a97`

`comm/ble_server.py::_push`: vẫn lưu giá trị vào characteristic mỗi lần (đọc hay đăng ký sau đó vẫn thấy giá trị mới
nhất), nhưng chỉ gọi `update_value()` của bless (một tín hiệu D-Bus `PropertiesChanged` tới bluetoothd) khi UUID đó
nằm trong `app.subscribed_characteristics`. Điện thoại đã đăng ký nhận đúng các notify như trước. Một bản bless không có
danh sách đăng ký thì vẫn notify mọi lần như cũ. Hai test mới trong `tests/test_ble_server.py`.

### 5.2 `SignalDAC` ngủ tới hạn kế tiếp — `b9dc661b`

`core/signal_engine.py::_dac_loop` (nhánh không phải ThreadFlicker): `ticker.wait_seconds(now, DAC_MAX_WAIT_S = 5 ms)`
thay cho `LOOP_YIELD_S = 0.5 ms`. `wait_seconds()` chỉ ngủ phần còn lại của chu kỳ, không bao giờ quá hạn kế tiếp.
`FixedRateTicker` vẫn quyết định tick nào tới hạn, ring vẫn được rút đúng thứ tự, đổi trạng thái vẫn được thấy trong
một chu kỳ 200 Hz.

### 5.3 Bộ ghi MAX30102 bằng C++ — `c4a6059e`

`hw/native/max30102_flicker.cpp` (+ `Makefile`, cờ `-O2 -D_FORTIFY_SOURCE=2 -fstack-protector-strong -fPIE`, RELRO).
Cùng đối số, cùng giao thức stdin/stdout, cùng lịch (ngủ tới 200 µs trước hạn rồi quay chờ; lập lại lịch sau 4 chu kỳ
lỡ), cùng giao dịch I2C (ioctl `I2C_SMBUS` write-byte-data, đúng thứ `smbus2.write_byte_data` gửi), cùng cách thoát
(đỗ RED về 0, in một dòng `writes … errors … seconds …`). Dừng khi gặp `q`, hết stdin, SIGTERM/SIGINT. Dòng mức sai
định dạng thì đỗ RED về 0 và thoát với mã 1, như bản Python.
`FlickerProcess` chạy bản C++ khi `make -C hw/native` đã build và bản build mới hơn mã nguồn; nếu không, hoặc khi
`PPG_FLICKER_NATIVE=0`, chạy bản Python như trước. Log engine ghi rõ đang dùng bộ ghi nào.
Test: các test bộ ghi Python giờ ép dùng bản Python (trên Pi bản C++ có thể đã build và sẽ mở bus thật); 5 test mới
build bản C++ với `-DFLICKER_FAKE_I2C` (ghi vào file thay cho bus) và kiểm mức, trần peak, xen kẽ bật/tắt, đỗ về 0 khi
`q`/EOF/SIGTERM/dòng hỏng, kiểm đối số, và việc bỏ qua bản build cũ.

### 5.4 Băm checksum model theo khối — `fbe648d7`

`core/neural_preview.py::file_sha256` (`hashlib.file_digest`) thay cho `hashlib.sha256(path.read_bytes())` ở cả ba nơi
(LSM, bundle preview, APFT). Không còn cấp phát một khối `bytes` 383 MB chỉ để băm checkpoint APFT. Cùng digest.

### 5.5 Worker APFT nạp checkpoint bằng `mmap` — `133269b2`

`core/apft_preview.py`: `apft_fast.load(path, mmap=True)`. Worker vừa đọc trọn file để băm, nên lúc `torch.load` chạy
file đã nằm trong page cache. Với `mmap=True`, trọng số dùng thẳng các trang sạch, dùng chung đó thay vì một bản sao
ẩn danh thứ hai. Ghi chú cũ trong `core/apft_fast.py` ("mmap chậm hơn, 11,6 s") đo lúc nạp từ file nguội; ghi chú đã
được viết lại kèm số mới. Test mới so trọng số và một đoạn sinh ra giữa hai cách nạp (bằng nhau tuyệt đối).

### 5.6 Giữ nguyên tín hiệu: đã kiểm thế nào

| Kiểm tra | Mức | Kết quả |
|---|---|---|
| `tools/golden_outputs.py`: chuỗi mã DAC và giá trị hiển thị của 6 điều kiện Classic (nhiễu có seed, `random.seed`), 6 điều kiện ở MAX30102 mode (kèm mức RED gửi cho bộ ghi), clip ở cả hai chế độ, sine calibration, lịch của `max30102_flicker.run` trên đồng hồ giả | **[host]** x86_64 và **[Pi]** aarch64 | **Trùng bit** giữa `a668e004` và nhánh, trên cả hai máy (`raw/golden/`) |
| Đầu ra LSM-GAN, 4 seed cố định, qua worker của app | **[Pi]** | **SHA-256 trùng** trước/sau |
| Đầu ra APFT-GAN (1 đoạn; tìm khoảng HR), seed cố định | **[Pi]** | **SHA-256 trùng** trước/sau, với băm theo khối và cả với `mmap` (`459a920d…` một đoạn 75 bpm; `c394e9b4…` tìm HR 60–100, cùng 78,55 bpm đo được); `tools/apft_mmap_bench.py`: cùng hash cửa sổ khi nạp copy và nạp `mmap` |
| Thời điểm tick DAC ở MAX30102 và Classic (probe) | **[Pi]** | không đổi (bảng 6.2) |
| Bộ ghi C++ so với Python trên bus thật, app dừng, 4 lượt × 60 s xen kẽ | **[Pi]** | cùng 1500,0 Hz; ba lượt yên: sd 6,7–20,5 µs (C++) so với 5,4–13,2 µs (Python), p99 673,5–675,0 µs so với 674,8–690,6 µs (bảng 6.3) |
| MAX30102 thật đọc đầu ra (HR đặt 75) | **[Pi+HW]** | gốc + bộ ghi Python: 62/62 `OK`, 73,81 ± 0,45 bpm; nhánh + C++: 61/61 `OK`, 73,57 ± 1,06 bpm; nhánh + Python: 61/62 `OK` (1 `LOW QUALITY`), 73,26 ± 0,46 bpm |
| Test của repo | **[host]** | xem 6.6 |

## 6. Trước / sau **[Pi]**

Nhánh chạy từ `~/ppg_perf_test` (cùng `.venv`, cùng checkpoint, bản sao `config.json`), cùng Pi, cùng kịch bản.

### 6.1 CPU và RAM

| Kịch bản | Nhân 0 / 1 / 2 / 3 trước → sau | App (% một nhân) trước → sau | Bộ ghi MAX30102 (% một nhân; RSS / USS MB) | App RSS (MB) trước → sau | Nhiệt độ TB (°C) trước → sau |
|---|---|---|---|---|---|
| Nghỉ, trang Neural | 20,2 / 21,5 / 19,1 / 21,8 → 16,7 / 18,8 / 16,3 / 18,1 | **41,7 → 35,9** (`ble-server` 8,6 → 3,4) | – | 75,5 → 74,4 | 64,8 → 65,2 |
| Nghỉ, trang Pathology | 19,9 / 21,9 / 20,4 / 22,2 → 18,9 / 18,8 / 14,8 / 18,7 | **41,9 → 35,8** (`ble-server` 8,6 → 3,4) | – | 75,4 → 74,8 | 65,1 → 63,5 |
| MAX30102, bộ ghi C++ | 36,7 / 35,8 / 34,5 / 34,6 → 32,2 / 31,3 / 29,5 / 31,5 | **45,7 → 34,2** (`SignalDAC` 9,4 → 2,9; `ble-server` 8,1 → 3,4) | **41,6 → 30,1**; 11,4 / 5,3 → **2,8 / 0,2** | 75,9 → 75,6 | 67,4 → 65,5 |
| MAX30102, nhánh nhưng ép bộ ghi Python | → 31,5 / 30,6 / 29,0 / 29,1 | 45,7 → 32,4 | 41,6 → 39,9; 11,5 / 5,3 | 75,9 → 73,8 | 67,4 → 66,9 |

Gộp app + bộ ghi + `aplay` ở MAX30102: **89,0 → 66,0 % một nhân** (−23 điểm, tức một phần tư nhân). Riêng app giảm ~6
điểm khi nghỉ (BLE) và ~11,5 điểm khi phát (BLE + `SignalDAC`); bộ ghi C++ giảm thêm ~11,5 điểm. Cột "nhân" giảm ít hơn
tổng này vì còn tải ngoài app dao động mạnh giữa các lần đo (`w1_bus_master1` 9,5–18,8 %, `tracker-extract`).
Nhiệt độ chênh dưới 2 °C, cùng cỡ với dao động giữa các lần đo; phép đo ngắn (2 phút) không đủ để kết luận về nhiệt.

Classic (MAX30102 mode tắt, hai DAC 200 Hz, RX thu, trang Pathology; `c0_classic_base` / `c1_classic_branch`): app
**69,2 → 60,8 %** một nhân (`SignalDAC` 11,2 → 7,6; `ble-server` 7,8 → 3,3; Tk 33,7 → 33,6; RX 6,8 → 6,6), nhân
37,1 / 37,9 / 36,5 / 34,9 → 33,1 / 34,3 / 32,1 / 32,0, RSS 76,0 → 75,6 MB.

### 6.2 Thời điểm tick DAC (probe `PPG_PERF_DACTIME`)

Khoảng cách giữa hai lần `SignalDAC` lấy mẫu từ ring (một tick, đích 5,000 ms), cửa sổ 30 s, bỏ cửa sổ đầu.
"Ring đầy thêm" là độ dốc của `buffer_fill` (mẫu/phút); ring 1024 mẫu, quá đầy thì engine bỏ mẫu cũ nhất (overrun).

| Lần đo | Tick | TB (ms) | sd (ms) | p99 (ms) | max (ms) | > 2 chu kỳ /phút | Ring đầy thêm (mẫu/phút) |
|---|---|---|---|---|---|---|---|
| MAX30102 gốc, 30,8 phút (`L0`) | 364 464 | 5,0248 | 2,37 | 13,5 | 77,9 | 394 | **+27,4** (24 → 847) |
| MAX30102 nhánh, bộ ghi C++ (`a3`) | 17 926 | 5,0225 | 2,38 | 13,5 | 69,3 | 439 | +23,0 |
| MAX30102 nhánh, bộ ghi Python (`a3b`) | 17 931 | 5,0226 | 2,32 | 13,4 | 63,7 | 445 | +21,0 |
| Classic gốc (`c0`) | 17 461 | 5,1578 | 4,12 | 19,9 | 81,2 | 945 | **+328** |
| Classic nhánh (`c1`) | 17 482 | 5,1526 | 4,09 | 19,5 | 82,5 | 971 | **+335** |
| Classic nhánh + commit `41854016` (`c2`, xem 6.5) | 18 015 | **4,9999** | **1,21** | **9,0** | **24,6** | 67 | **−1** (11 → 10) |

Các thay đổi trên nhánh **không làm xấu** thời điểm ghi (cũng không cải thiện được). Thời điểm ghi bị chi phối bởi việc
luồng DAC phải chờ GIL sau luồng Tk và các lượt GC. Ở Classic, luồng DAC chỉ chạy được trung bình 5,155 ms mỗi tick
nên **ring tràn sau khoảng 3 phút phát liên tục** (cả gốc lẫn nhánh); ở MAX30102 thì sau khoảng 37 phút.

### 6.3 Bộ ghi nhấp nháy trên bus thật (`tools/flicker_bench.py`, app dừng, mỗi lượt 60 s)

| Lượt | Bộ ghi | CPU (% một nhân) | Tần số (Hz) | sd (µs) | p50 / p99 / p99,9 (µs) | max (µs) | > 1,5 chu kỳ | `nivcsw` | Ghi chú |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Python | 37,0 | 1500,006 | 5,4 | 666,9 / 677,1 / 703,5 | 1142 | 3 | 28 | |
| 1 | C++ | **30,1** | 1500,000 | 20,5 | 667,4 / 674,8 / 693,0 | 3288 | 10 | 24 | |
| 2 | C++ | 30,2 | 1498,061 | 146,8 | 666,8 / 854,9 / 2952 | 5783 | 703 | 420 | có tải lạ (`tracker-extract`, `w1_bus_master1` ~19 %) |
| 2 | Python | 43,5 | 1475,409 | 126,1 | 666,9 / 948,4 / 2715 | 8639 | 726 | 849 | như trên |
| 3 | Python | 38,1 | 1500,006 | 13,2 | 665,6 / 690,6 / 708,3 | 1429 | 3 | 77 | |
| 3 | C++ | **30,1** | 1500,000 | 11,5 | 667,3 / 675,0 / 691,5 | 3325 | 4 | 16 | |
| 4 | C++ | **30,1** | 1500,000 | 6,7 | 667,1 / 673,5 / 687,8 | 1774 | 2 | 3 | |
| 4 | Python | 36,9 | 1500,006 | 6,0 | 666,8 / 674,8 / 690,0 | 1558 | 4 | 21 | |

Kết luận: bản C++ **rẻ hơn ~7–8 điểm CPU** (30,1 % so với 36,9–38,1 % lúc yên) và **nhỏ hơn hẳn về bộ nhớ** (RSS
2,8 MB, USS 0,2 MB so với 11,4 / 5,3 MB, đo trong app ở 6.1). Độ đều thời điểm ghi **ngang nhau**: p99 cao hơn chu
kỳ 666,7 µs từ 1,0 đến 3,6 % ở cả hai. Bản C++ thỉnh thoảng có một khoảng trễ đơn lẻ 1,8–3,3 ms; bản Python có một khoảng
1,1–1,6 ms. Khi máy có tải khác, cả hai xấu đi như nhau vì cả hai đều không có ưu tiên thời gian thực. Phần lớn 30 % CPU
còn lại là thời gian quay chờ 200 µs trước mỗi lần ghi (200 µs × 1500 = 30 %), giữ nguyên để lịch ghi giống bản Python.
Cảm biến MAX30102 thật đọc được như nhau với cả hai (mục 5.6).

### 6.4 Model (GUI chạy nghỉ ở trang Neural)

| Trường hợp | Trước: thời gian / RAM đỉnh | Sau: thời gian / RAM đỉnh | Đầu ra |
|---|---|---|---|
| LSM-GAN nguội | 15,8 s / 220 MB | 17,1 s / 220 MB | trùng hash |
| LSM-GAN ấm (TB 3 lần) | 7,23 s / 220 MB | 7,00 s / 220 MB | trùng hash (cả 3 seed) |
| APFT-GAN 1 đoạn | 63,6 s / 649 MB | 61,6 s / 649 MB (băm theo khối); 53,7 s / 649 MB (+ `mmap`) | trùng hash |
| APFT-GAN tìm HR 60–100 | 68,4 s / 659 MB | 68,0 s / 664 MB; 68,2 s / 662 MB (+ `mmap`) | trùng hash, cùng 78,55 bpm |
| APFT, bộ nhớ ẩn danh sau khi sinh (`apft_mmap_bench`, 2 lượt) | RssAnon 561 MB, RssFile 87 MB | RssAnon **177 MB**, RssFile 471 MB | trùng hash |
| APFT, tách pha (`apft_mmap_bench`, TB 2 lượt) | nạp 2,55 s, sinh 41,1 s | nạp 1,37 s, sinh 42,6 s | |

`ru_maxrss` đếm cả trang file nên RAM đỉnh không đổi, nhưng phần ẩn danh (phải swap khi thiếu RAM) giảm 384 MB, và
cả máy chỉ còn giữ một bản 383 MB của trọng số (page cache) thay vì hai. Thời gian LSM và APFT dao động ±2 s giữa các
lần đo nguội và ấm; đó là nhiễu của thẻ SD và tải nền, không phải tác dụng của thay đổi. Lần APFT 53,7 s chỉ đo một lần.
`import torch` (5,5 s) và phần sinh của APFT (~42 s, một luồng) không đổi: đổi số luồng torch hay runtime sẽ đổi thứ tự
cộng số thực, tức đổi đầu ra.

### 6.5 Thêm: Classic với bản sửa GC/GIL của phiên 15/11 (không gộp vào nhánh này)

Để biết vấn đề tràn ring của 6.2 có cách chữa đã có sẵn hay không, tôi ghép commit `41854016` (nhánh
`claude/goofy-hodgkin-eaab4d`: `gc.freeze()` sau khi dựng GUI, `sys.setswitchinterval(0.5 ms)`, cả hai ticker bù tối
đa 40 ms) lên nhánh này **trong một worktree tạm**, sửa xung đột ở `_dac_loop` (giữ thân vòng hiện tại, chỉ đổi sang
`ticker_for`), đưa lên `~/ppg_perf_combo` và đo Classic 120 s (`c2_classic_branch_plus_gilfix`): tick đúng 5,000 ms,
sd 1,21 ms, p99 9,0 ms, max 24,6 ms, ring **ổn định** (11 → 10). Cái giá: app **74,4 %** một nhân (Tk 39,1; DAC 10,5;
RX 9,5; BLE 3,7). CPU cao hơn vì GIL đổi chủ thường hơn, RX được thu đủ 100 Hz/kênh và DAC làm đủ tick. Commit đó vẫn
cần người dùng duyệt; nhánh này **không** chứa nó.

### 6.6 Test

| Ở đâu | Lệnh | Kết quả |
|---|---|---|
| **[host]** laptop, nhánh | `PPG_DRY_RUN=1 PYTHONNOUSERSITE=1 python -m pytest -q -rf` (bỏ các bộ test nghiên cứu ML `test_physigpt*`, `test_physioflow*`, `test_physiomix*`, `test_physiogan_r`) | **exit 1: 1214 passed, 9 failed, 13 skipped** |
| **[host]** laptop, `a668e004` | như trên | exit 1: 1206 passed, 9 failed, 13 skipped |
| | | **Cùng 9 test lỗi** ở cả hai (`raw/tests/`): do môi trường laptop: 5 test installer cần `.venv` trong checkout, 2 test `test_ppg_architecture_sweep` cần `ml/runs/kaggle-v1/...prepared.npz`, `test_psf_gan` báo *"Stage this experiment from its dedicated branch"*, `TestParkDacs` (*"No I2C device at address: 0x61"* từ module giả). Nhánh có thêm 8 test mới, đều pass |
| **[host]** laptop, nhánh, toàn bộ (kể cả ML) | như trên, không bỏ gì | exit 1: 1352 passed, 67 failed, 15 skipped, 27 phút. 58 lỗi thêm nằm trong các bộ test ML (`test_physigpt`, `test_physiomix*`, `test_physiogan_r`); nhánh không đụng `ml/` nên **chưa chạy lại trên `a668e004` để đối chiếu** |
| **[Pi]** `~/ppg_perf_test`, app dừng | `PPG_DRY_RUN=1 … pytest -q` 12 bộ test liên quan (BLE, MAX30102 kể cả bộ ghi C++ build bằng g++ aarch64, engine, DAC, scheduler, neural, APFT, LSM, waveform) | **exit 0: 155 passed, 1 skipped** (`raw/tests/pi_branch_related_suites.txt`) |
| **[host]** + **[Pi]** | `make -C hw/native` (cờ trong `Makefile`: `-Wall -Wextra -Wpedantic -Wconversion`) | 0 cảnh báo, g++ 13.3 trên laptop x86_64 và trên Pi aarch64 |

## 7. Bảo mật **[đọc mã]** + **[Pi]** (cấu hình, quyền file, cổng)

Cách làm: quét regex mọi commit của mọi nhánh (`git log --all -p`, mẫu: khóa AWS/GitHub/Google/Slack, `sk-…`, JWT,
khóa riêng PEM, `password|token|secret|api_key = "…"`, URL có user:pass) và cây làm việc; chỉ in vị trí, giá trị đã
che. Đọc quyền file và cấu hình trên Pi, `ss -tlnpu`, cấu hình mosquitto và sshd, các đường lệnh từ xa trong mã.

### Lộ API key / secret?

- **Trong repo và lịch sử git: không thấy secret thật.** Các chỗ khớp mẫu là giá trị giả trong test
  (`tests/test_pairing.py`, `tests/test_mqtt_remote.py`) và mã của thư viện bên thứ ba nằm trong ba venv từng bị commit
  (`.venv/`, `venv/`, `.cad_venv/`, commit `b88df167`, `d74166df`, `407d86d6`). Không có `.env`, `*.pem`, `*.key`,
  `kaggle.json`, `remote.json`, `api_tokens.json` nào từng được commit. `.gitignore` chặn đủ các loại này.
- Secret thật chỉ nằm trên Pi, ngoài repo: `~/.config/ppg-simulator/remote.json` (600, thư mục 700), `config.json` của
  app (600), `server/secrets/` (thư mục 700).
- **Sự cố trong phiên đo này:** script che giá trị của tôi bỏ sót các phần tử bên trong danh sách `mqtt[]` của
  `remote.json`, nên mật khẩu MQTT của thiết bị `pi4-lab1` đã hiện trong output của phiên làm việc (chỉ trên máy
  laptop). Giá trị đó không được ghi vào file, commit hay gửi đi đâu. Vẫn nên **đổi mật khẩu này** (xem bảng dưới).

### Các phát hiện, theo mức độ

| Mức | Phát hiện | Bằng chứng | Khắc phục đề xuất |
|---|---|---|---|
| **Cao** | Lệnh BLE được nhận từ **mọi** thiết bị trong tầm sóng, không cần ghép đôi. Lệnh từ xa bật/tắt đầu ra LED, đổi HR/SpO₂/biên độ, ghi và phát bản ghi, và yêu cầu tải bản ghi lên server (`up`) | `SECURE_WRITES_DEFAULT = False` (`comm/ble_server.py:127`); log lúc khởi động: *"Command writes are accepted from any BLE central without pairing"* | Chạy với `--ble-secure` sau khi ghép đôi điện thoại (`docs/ble_protocol.md`), rồi đổi mặc định khi app Android đã qua bước ghép đôi. Tôi **không đổi mặc định**, vì nó làm thay đổi cách điện thoại kết nối |
| **Trung bình** | Tải bản ghi qua **HTTP thường**: token Bearer và nội dung CSV đi dạng rõ trên LAN | `remote.json` `sync.url = http://192.168.16.107:8000`; log: *"Upload URL is plain http"*; `server/docker-compose.yml` mở API ở `8000` không TLS | Đặt reverse proxy TLS (Caddy/nginx) trước API, dùng `https://` và `sync.ca_file` |
| **Trung bình** | Cùng một mật khẩu MQTT cho cả broker trên Pi và broker cloud (EMQX); mật khẩu đã hiện trong phiên này | Hai mục `mqtt[]` trong `remote.json` có cùng chuỗi mật khẩu (đã so, không in) | Tạo mật khẩu riêng cho từng broker và đổi mật khẩu hiện tại |
| **Trung bình** | Khóa riêng của CA (`server/secrets/ca.key`) và danh sách mật khẩu broker dạng rõ (`server/secrets/pi_broker/passwd.plain`) nằm trên Pi | `stat` (600, thư mục 700) | Đưa `ca.key` ra khỏi thiết bị (giữ offline), xóa `passwd.plain` sau khi đã tạo file `passwd` đã băm |
| **Trung bình** | SSH mở trên mọi giao diện (`0.0.0.0:22`), `PasswordAuthentication` không đặt nên theo mặc định là cho đăng nhập mật khẩu **[đọc cấu hình]** | `ss -tlnp`; `/etc/ssh/sshd_config*` chỉ có `KbdInteractiveAuthentication no` (cần root để chạy `sshd -T` xác nhận) | Chỉ cho đăng nhập bằng khóa: `PasswordAuthentication no` |
| Thấp | `server/secrets/api_tokens.json` mode 644 (thư mục 700 nên user khác không đọc được) | `stat` | `chmod 600` |
| Thấp | Toàn vẹn model chỉ là kiểm tra hỏng file: SHA-256 so với `manifest.json` nằm cùng thư mục, không phải chữ ký. `torch.jit.load` thực thi TorchScript | `core/neural_preview.py`, `core/apft_preview.py`; checkpoint APFT nạp với `weights_only=True` | Nếu model đến từ nguồn khác: ký manifest hoặc ghim hash trong mã |
| Thấp | Ba venv (hàng trăm MB) nằm trong lịch sử git | các commit ở trên | Không chứa secret; chỉ làm repo nặng. Viết lại lịch sử thì cần người dùng quyết |

### Đã kiểm và ổn

- Không có `shell=True`, `os.system`, `eval`, `pickle` trong mã app. Mọi `subprocess` đều truyền danh sách argv.
- MQTT broker trên Pi: `allow_anonymous false`, có ACL, TLS ở `8883`; cổng thường `1883` chỉ nghe `127.0.0.1`. Client
  cloud dùng TLS với kho CA hệ thống (`tls_set`, mặc định `CERT_REQUIRED`). Lệnh MQTT lớn hơn 4096 byte bị bỏ.
- Tên file từ lệnh từ xa bị cắt về `Path(name).name` trước khi dùng (`ui/frames/playback_frame.py`), nên không có path
  traversal. Không có lệnh xóa bản ghi từ xa.
- API server (`server/api/app.py`): token lưu dạng SHA-256, so bằng `hmac.compare_digest`, giới hạn kích thước upload,
  SQL tham số hóa (`%s`).

### Database đã mã hóa chưa? **Chưa**, ở cả hai nơi

| Nơi | Nội dung | Mã hóa lúc lưu | Đường truyền |
|---|---|---|---|
| Pi: `dataset/.sync/outbox.sqlite3` (SQLite, 644) | Chỉ metadata đồng bộ: tên file, SHA-256, kích thước, trạng thái (11 dòng). Không có secret | Không | Cục bộ |
| Pi: `dataset/*.csv` (664) | Bản ghi tín hiệu mô phỏng (mã DAC, HR/SpO₂/RR đặt, nhãn) | Không | Tải lên khi người dùng đồng ý, qua HTTP (xem trên) |
| Server thử nghiệm: PostgreSQL 16 trong docker (`server/docker-compose.yml`, volume `pgdata`) | Metadata và nội dung CSV đã tải lên | Không (PostgreSQL không có TDE; không dùng `pgcrypto`) | API ↔ DB trong mạng docker không TLS; client ↔ API là HTTP |

Dữ liệu hiện là tín hiệu **mô phỏng**, không phải dữ liệu bệnh nhân, nên rủi ro thấp. Nếu sau này lưu dữ liệu người thật:
mã hóa đĩa của server (LUKS) hoặc mã hóa cột bằng `pgcrypto`, TLS cho API và cho kết nối DB, và đặt `dataset/` của Pi
ở chế độ 700.

## 8. Phần nào nên chạy bằng C++?

Quyết định dựa trên profile **[Pi]**, không dựa trên phỏng đoán:

| Ứng viên | Số đo | Quyết định |
|---|---|---|
| Bộ ghi nhấp nháy RED của MAX30102 mode (1500 lần ghi I2C/s, tiến trình riêng) | ~41 % một nhân, gần như toàn bộ là vòng hẹn giờ của Python (ngủ tới 200 µs trước hạn rồi quay chờ) | **Đã viết lại bằng C++** (`hw/native/max30102_flicker.cpp`, mục 5.3): CPU 41,6 → 30,1 % một nhân, RSS 11,4 → 2,8 MB, USS 5,3 → 0,2 MB, độ đều thời điểm ghi ngang bản Python (6.3), MAX30102 thật đọc như nhau (5.6). Có fallback về bản Python |
| Vòng `SignalDAC` (200 Hz) | 9,4–9,7 % một nhân ở MAX30102 mode, do thức dậy ~2000 lần/s chứ không do tính toán | Không cần C++: sửa cách ngủ trong Python là đủ (mục 5.2: 9,4 → 2,9 % ở MAX30102, 11,2 → 7,6 % ở Classic). Vấn đề thật của nó là thời điểm (chờ GIL), xem 6.2 và 6.5 |
| Vòng `SignalGen` (model PPG 100 Hz) | ~5 % một nhân | Không đổi. Mã model là nguồn của mọi phép đo trong bài báo; viết lại bằng C++ sẽ phải chứng minh trùng bit cho mọi điều kiện và nhịp, đổi lại chỉ được vài % một nhân |
| Luồng Tk (vẽ đồ thị, xử lý RX, ước lượng HR/RR) | 19–24 % một nhân; phần lớn nằm trong Tcl/Tk (C sẵn rồi) và Xwayland (~17 % một nhân) | Không đổi. Phần Python còn lại rải trên nhiều hàm nhỏ (`trace_view._patch`, `rx_filter`, `rx_heart_rate`), mỗi hàm vài %. Muốn giảm thật thì phải giảm tốc độ vẽ, tức là đổi trải nghiệm GUI |
| `OPT101Rx` (đọc ADC 100 Hz/kênh) | ~7 % một nhân, chủ yếu chờ I2C | Không đổi (bus 100 kHz là giới hạn, không phải Python) |
| Suy luận model (LSM-GAN, APFT-GAN) | Đã là kernel C++ của libtorch; phần chậm là `import torch` (5,5–5,8 s, nằm trong torch) và tính toán của APFT | Không đổi runtime: ONNX Runtime/TFLite không có trên Pi, và đổi runtime không bảo đảm đầu ra trùng bit (bài báo dựa trên đầu ra hiện tại) |

Một engine DAC viết hoàn toàn bằng C++ (sinh + nội suy + ghi I2C ngoài GIL) sẽ chữa tận gốc vấn đề thời điểm ở 6.2.
Nhưng việc đó phải viết lại `models/ppg_model.py` (nguồn của các số liệu trong bài báo) và chứng minh trùng bit, nên
không làm trong phạm vi này. Bản sửa GC/GIL ở 6.5 đạt được tick đúng 5,000 ms mà không cần viết lại.

## 9. Chưa làm, và đề xuất (theo thứ tự đáng làm)

1. **Duyệt và merge bản sửa GC/GIL** (`41854016`, nhánh `claude/goofy-hodgkin-eaab4d`) lên trên nhánh này: hiện tại,
   với GUI, Classic tràn ring sau ~3 phút và MAX30102 sau ~37 phút (6.2); có bản sửa thì ring đứng yên (6.5). Commit
   đó xung đột ở `_dac_loop` với mã MAX30102 hiện tại; cách gỡ đã thử ở 6.5. Đổi lại CPU app tăng ~14 điểm ở Classic.
2. **BLE `--ble-secure`** (bảo mật mức Cao, mục 7) sau khi ghép đôi điện thoại; rồi HTTPS cho upload, đổi mật khẩu
   MQTT (mỗi broker một mật khẩu), đưa `ca.key` ra khỏi Pi, xóa `passwd.plain`, SSH chỉ dùng khóa.
3. **Tắt overlay 1-wire nếu không dùng cảm biến 1-wire nào:** `/boot/firmware/config.txt` có `dtoverlay=w1-gpio`
   (chiếm GPIO4). Luồng kernel `w1_bus_master1` tốn **9,5–18,8 % một nhân** liên tục, nhiều hơn toàn bộ phần BLE và
   DAC của app cộng lại sau khi sửa. Repo không có mã nào dùng 1-wire. Cần `sudo`, sửa file boot và khởi động lại Pi,
   nên tôi **không làm**; người dùng quyết.
4. **Worker model giữ ấm (tùy chọn, đánh đổi RAM):** 78 % thời gian một lần sinh LSM là `import torch` (5,5 s). Một
   worker sống tiếp vài phút sau lần sinh đầu sẽ đưa các lần sau xuống ~0,4 s (LSM) và bớt ~15 s mỗi lần APFT, nhưng
   giữ 220 MB (LSM) đến ~650 MB (APFT) trong lúc ấm. Thiết kế hiện tại (mỗi lần sinh một tiến trình, thoát xong trả
   hết RAM) đã là cách tốn tài nguyên ít nhất, nên tôi không đổi.
5. **Desktop:** Xwayland ~17 % một nhân để vẽ GUI. Chạy phiên "Ubuntu on Xorg" hoặc giảm tốc độ vẽ của `trace_view`
   sẽ bớt được phần này, nhưng là thay đổi trải nghiệm GUI hoặc hệ thống, nằm ngoài phạm vi.
6. **Bộ ghi C++ có thể rẻ hơn nữa:** gần hết 30 % CPU của nó là quay chờ 200 µs mỗi lần ghi. Rút ngắn khoảng quay chờ,
   hoặc cho tiến trình ghi ưu tiên `SCHED_FIFO` (cần `LimitRTPRIO` hoặc `CAP_SYS_NICE`), sẽ đổi lịch ghi so với bản
   Python mà các phép đo MAX30102 dựa vào. Phải đo lại với cảm biến thật trước khi đổi.
7. `vcgencmd` không chạy với user `huy` (thiếu nhóm `video`); `sudo usermod -aG video huy` nếu muốn dùng nó. Đọc
   sysfs như ở đây cho cùng thông tin nhiệt độ và throttle.

## 10. Chạy lại

```bash
# laptop, từ worktree của nhánh: đưa một commit lên Pi vào thư mục thử (không đụng thư mục app chính)
docs/hardware-validation/2026-11-29-pi4-perf/tools/deploy_test_dir.sh HEAD ppg_perf_test
# Pi: khởi động app thử kèm probe, đo 120 s
APP_DIR=~/ppg_perf_test PROBE=1 PERF_ENV="PPG_PERF_DACTIME=1" ~/ppg-perf-tools/run_app.sh --page Pathology
~/ppg-perf-tools/measure.sh ten_lan_do 120
# Pi: model (app đang nghỉ), bộ ghi (app phải dừng)
cd ~/ppg_perf_test && .venv/bin/python ~/ppg-perf-tools/model_bench.py OUT.jsonl --cases lsm,apft,apft_range,phases
systemctl --user stop ppg-simulator && .venv/bin/python ~/ppg-perf-tools/flicker_bench.py OUT.jsonl 60
# Pi hoặc laptop: dấu vân tay tín hiệu của một checkout (dry-run)
cd <app dir> && PPG_DRY_RUN=1 .venv/bin/python <tools>/golden_outputs.py OUT.json
# laptop: tóm tắt
python3 tools/summarize.py raw/<lần đo> --skip 5; python3 tools/dac_ticks.py raw/<lần đo>/probe.log.gz
```
