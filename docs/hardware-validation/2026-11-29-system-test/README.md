# Kiểm thử toàn hệ thống và độ ổn định của hai OPT101 (29/11/2026)

> **Cập nhật 20:11–21:20:** nguyên nhân của "LED không tới OPT101" là **hai module OPT101 chưa được cắm**: chân A4/A0
> để hở nên bắt nhiễu 50 Hz. Sau khi cắm lại, mọi phép kiểm trên rig đều đạt, và nhịp RX đọc được ở 100 % cửa sổ.
> Xem **mục 7**, với các sửa giao diện cùng ngày: tốc độ chuyển trang, công tắc MAX30102, Cân bằng AC và Tiếng bíp
> chuyển vào Cài đặt. Mục 1–6 bên dưới giữ nguyên như đã đo trước 20:11.

Nhánh `claude/pi4-perf-security-1f4895` (commit kiểm thử `fcb421aa`…), Raspberry Pi 4, app chạy từ bản sao
`~/ppg_perf_test`. Thư mục app chính trên Pi không bị đụng. Đây là kiểm tra kỹ thuật của một bộ mô phỏng nghiên cứu,
không phải thiết bị y tế. Mức kiểm chứng ghi theo từng dòng: **[host]** laptop dry-run, **[Pi]** chạy thật trên Pi,
**[Pi+HW]** có DAC, LED, hai OPT101 và ADC Grove thật.

## Tóm tắt

**Phần mềm chạy ổn định:**
- Test: laptop 6/6 test hệ thống đạt; Pi 1037 test đạt, 4 test hỏng là lỗi có sẵn ở bản gốc (mục 2.1).
- 0 lỗi I2C/ADC/DAC; 0 exception trong các luồng.
- Không rò luồng, fd hay bộ nhớ qua 24 lần bật/tắt mọi chế độ.
- Chạy headless trên rig thật: 0 mẫu TX bị bỏ, MAX30102 tạm dừng rồi trả lại RX đúng.

Ngoại lệ:
1. **Có GUI, ở Classic, ring TX vẫn tràn:** sau ~4 phút bắt đầu mất mẫu (GUI báo **Mất mẫu 535** ở phút thứ 5). Lỗi có
   sẵn (bản gốc cũng vậy), do luồng DAC chờ GIL. Bản sửa nằm ở commit `41854016` (nhánh `claude/goofy-hodgkin-eaab4d`),
   chưa merge.
2. **Một dòng `ERROR` vô hại lúc tắt app:** `[Beeper] audio stream closed` (2 lần trong ngày, chỉ khi `systemctl stop`).

**Hai OPT101: phần đọc ổn định, nhưng phép đo quang hiện KHÔNG hoạt động.**
- **Phần đọc (I2C + ADC) ổn định:**
  - Headless: 99,2–100 Hz mỗi kênh, khoảng hở tối đa 71 ms, 0 lỗi, 0 giá trị sai, 0 bão hòa.
  - Có GUI: 89,7–95,5 Hz, khoảng hở tối đa 112 ms, 0 lỗi.
- **Ánh sáng LED không tới được OPT101.** Bật LED IR, RED hay cả hai ở 1500 mV không làm mức OPT101 thay đổi.
  Ngày 21/11, cùng mức 1500 mV, OPT101 nhận **2406 mV (IR) / 1743 mV (RED)** với xung 88 / 52 mV.
- **Một thành phần 50 Hz (và hài 100/150/200 Hz) chi phối cả hai kênh** kể cả khi LED tắt:
  - Biên độ 0 → 1,5–2,5 V, khoảng một nửa số mẫu gần 0 mV.
  - Lấy mẫu 100 Hz làm nó gập tần thành các đợt chậm 0,1–0,45 Hz, chính là các đợt lớn trên đồ thị RX.
  - Hệ quả: nhịp RX không đọc được ở **100 %** cửa sổ, SpO₂ RX báo "IR và RED không cùng nhịp".
- Đây là vấn đề **phần cứng hoặc bố trí quang** (cảm biến không nhìn vào LED, buồng tối mở, hoặc nhiễu điện lưới vào
  dây OPT101), không phải phần mềm. Mục 4 có các bước kiểm tra tại chỗ.

**Hệ quả phụ cần biết:** **Cân bằng AC** đang bật và đã kéo hệ số trim xuống đáy cho phép (0,6) ở cả hai kênh, dựa
trên số đo RX hỏng. Vì vậy ở Classic, AC thật ghi ra DAC chỉ còn **×0,29 (IR) / ×0,49 (RED)** của giá trị đặt, thay vì
×0,48 / ×0,81 theo bảng ngày 21/11. Nên **tắt Cân bằng AC** cho tới khi RX đạt lại. MAX30102 mode không bị ảnh
hưởng vì không áp cân bằng AC.

## 1. Các test đã viết

| File | Chạy ở đâu | Kiểm gì |
|---|---|---|
| `tests/test_system_stability.py` | mọi máy, `PPG_DRY_RUN=1` (~17 s). Tự bỏ qua nếu thiếu `PPG_DRY_RUN=1`, để không mở DAC thật cạnh app đang chạy | (1) lệnh BLE `{"hr": 90, "run": true}` → engine → DAC → **ADC giả lập vòng kín** (ghi rõ là bản giả: mã DAC qua hệ số khuếch đại, offset tối và nhiễu có seed) → `OPT101Receiver` thật → bộ ước lượng của app: ≥ 85 Hz mỗi kênh, 0 lỗi, nhịp RX bằng nhịp TX ± 2 bpm, có SpO₂; tắt qua BLE thì DAC về 0. (2) MAX30102 tạm dừng RX, IR giữ 0, có lần ghi, RX chạy lại. (3) Classic, MAX30102, clip, calibration, mỗi chế độ bật/tắt 6 lần: không thêm luồng, fd; `tracemalloc` tăng < 512 KiB; DAC về 0 sau mỗi lần. (4) ADC chết: không có mẫu bịa, trạng thái `disconnected`. Mọi exception trong luồng (`threading.excepthook`) làm test hỏng |
| `scripts/system_check_hw.py` | Pi, **app dừng** (giữ instance lock của app) | Rig thật, các pha: tối → Classic → MAX30102 → Classic lần nữa. Mỗi cửa sổ 10 s, mỗi kênh: tốc độ đọc, khoảng hở, lỗi/sai/bão hòa ADC, DC, trung vị, độ dao động, nhịp RX (bộ ước lượng của app) so với HR đặt, tỉ số R của SpO₂. Ghi JSON và danh sách phép kiểm đạt/không đạt |
| `tests/test_system_hardware.py` | Pi, app dừng, `PPG_HW_TEST=1` (~2 phút, LED sáng) | Chạy script trên với pha ngắn và yêu cầu mọi phép kiểm đạt. Hai test khác trong file chạy trên mọi máy: logic chấm điểm cho **đạt** với mức của rig ngày 21/11 và **không đạt** với tình trạng hôm nay |

Kiểm tra chéo bằng đột biến: bỏ dòng cho RX chạy lại sau MAX30102 thì 2/4 test hệ thống hỏng.

## 2. Kết quả

### 2.1 Test tự động

| Ở đâu | Lệnh | Kết quả |
|---|---|---|
| **[host]** | `PPG_DRY_RUN=1 pytest tests/test_system_stability.py tests/test_system_hardware.py` | **6 passed, 1 skipped** (bản phần cứng), 3 lần liên tiếp, 16,5 s mỗi lần |
| **[Pi]** dry-run, màn hình desktop `:0` | toàn bộ `tests/` trừ các bộ nghiên cứu ML, `--continue-on-collection-errors` | **1037 passed, 4 failed, 8 skipped, 13 errors** (`raw/pytest_pi_full_display.txt`). 13 errors: module test cần `scipy` (công cụ ML; venv app trên Pi không có và app không cần). 4 failed **giống hệt trên bản gốc `a668e004`** (chạy lại cả hai bản): 3 test so phần vẽ tăng dần với vẽ lại toàn bộ (`test_classic_ui::test_new_data_redraws`, hai test `test_ui_performance::IncrementalRenderTest`, chỉ hỏng trên Pi, laptop đạt) và `TestParkDacs` (hỏng cả trên laptop). Chạy qua ssh không có màn hình thì thêm 53 lỗi Tk `couldn't connect to display` (`raw/pytest_pi_full_no_display.txt`) |
| **[Pi+HW]** | `PPG_HW_TEST=1 pytest tests/test_system_hardware.py` | **1 failed, 2 passed**: hỏng đúng ở "mức OPT101 tăng khi LED sáng" (IR −0,6 mV, RED 0 mV; ngưỡng +100 mV) và "nhịp RX trong 5 % HR đặt" (0 % cửa sổ); mọi phép kiểm khác đạt (`raw/pytest_hw_final.json`) |

### 2.2 Rig thật, headless, 5 phút Classic (`raw/system_check_5min.json`) **[Pi+HW]**

HR đặt 75 bpm, DC 1500 / 1500 mV, AC 45 / 45 mV, nhiễu 0, Normal (từ `config.json`, MAX30102 mode tắt cho lần chạy này).

| | IR (A4) | RED (A0) |
|---|---|---|
| Tốc độ đọc (min / TB) | 99,22 / 99,42 Hz | 99,22 / 99,43 Hz |
| Khoảng hở > 50 ms / dài nhất | 1 / 50,7 ms | 12 / 71,3 ms |
| Lỗi / giá trị sai / bão hòa ADC | 0 / 0 / 0 | 0 / 0 / 0 |
| Mức TB lúc tối → lúc phát | 676 → 476 mV (sd 861 → 686) | 193 → 211 mV (sd 299 → 322) |
| Nhịp RX đọc được | **0 / 30 cửa sổ** (`unclear` 30) | **0 / 30** (`unclear` 28, `weak` 2) |
| SpO₂ RX | `mismatch` mọi cửa sổ | |
| TX | 0 lỗi ghi DAC, 0 mẫu bị bỏ khỏi ring | |
| MAX30102 (30 s) | 44 996 lần ghi (bộ ghi C++), RX tạm dừng rồi chạy lại | |

### 2.3 GUI thật, Classic 5 phút (`raw/G1_gui_classic_branch/`, `gui-classic-5min.png`) **[Pi+HW]**

| | IR | RED |
|---|---|---|
| Tốc độ đọc theo cửa sổ 30 s | 89,7–95,5 Hz | 89,7–95,5 Hz |
| Khoảng hở > 50 ms mỗi 30 s / dài nhất | 5–8 / 98 ms | 6–10 / 112 ms |
| Lỗi ADC | 0 | 0 |

TX: tick DAC TB 5,154 ms (cần 5,000), sd 4,08 ms. Ring đầy thêm 204 mẫu/phút, chạm 1023/1024, rồi **433 mẫu bị bỏ (305
overrun)** trong 5 phút; GUI báo "Mất mẫu 535" lúc chụp. CPU app 60,7 % một nhân, RSS 76 MB.
Journal 6 phút: 0 dòng `ERROR`/`Traceback`.

### 2.4 Log của mọi lần chạy app hôm nay **[Pi]**

`journalctl --user -u ppg-simulator` từ 13:40 tới 16:30 (14 lần khởi động, cả bản gốc lẫn bản nhánh): 14 × cảnh báo
"BLE nhận lệnh không cần ghép đôi", 14 × "Upload qua HTTP thường" (đều đã ghi trong báo cáo bảo mật), 2 ×
`[Beeper] audio stream closed`. Cả hai lỗi Beeper xảy ra đúng lúc `systemctl stop`: systemd gửi SIGTERM cho mọi tiến
trình của unit, `aplay` thoát trước khi app tắt xong. Không có Traceback.

## 3. Hai OPT101: phân tích **[Pi+HW]**

### 3.1 LED có tới cảm biến không? (`tools/rx_static.py`, `raw/rx_static.json`)

Đọc nhanh (~1,1 kHz) 2 s mỗi kênh, DAC giữ mức tĩnh:

| LED | IR (A4) TB / trung vị / max (mV) | RED (A0) TB / trung vị / max (mV) |
|---|---|---|
| tắt | 473 / 44 / 2489 | 225 / 29 / 1234 |
| IR 1500 mV | 503 / 45 / 2489 | 224 / 29 / 1243 |
| RED 1500 mV | 508 / 49 / 2502 | 169 / 16 / 1246 |
| cả hai 1500 mV | 348 / 34 / 2056 | 152 / 14 / 1206 |
| tắt (lại) | 511 / 46 / 2489 | 226 / 30 / 1258 |

Mức không đổi theo LED (chênh lệch nhỏ hơn dao động giữa hai lần đo "tắt"). Ngày 21/11 cùng rig: IR 2406 mV, RED
1743 mV ở DC 1500 mV. **Ánh sáng LED hiện không tới OPT101.**

### 3.2 Dao động là gì? (`tools/rx_capture.py`, `raw/rx_capture.json.gz`)

| Ghi | Tần số lấy mẫu | Các đỉnh phổ lớn nhất |
|---|---|---|
| IR tối, đọc nhanh | 1120 Hz | **49,98 Hz 432 mV**, 50,48 Hz 252 mV, 99,97 Hz 289 mV, 149,95 Hz 211 mV; 47 % mẫu < 20 mV, 12 % > 1000 mV |
| RED tối, đọc nhanh | 1136 Hz | **49,98 Hz 200 mV**, 99,96 Hz 130 mV, 149,95 Hz 110 mV, 199,93 Hz 86 mV; 54 % mẫu < 20 mV |
| IR tối, 100 Hz như app | 100 Hz | 0,05–0,10 Hz 270–346 mV, 49,9–50,0 Hz ~570 mV (sát Nyquist) |
| IR Classic, 100 Hz | 100 Hz | 0,20–0,45 Hz 180–276 mV, 49,7–49,9 Hz; **không có đỉnh ở 1,25 Hz** (75 bpm) |
| TX IR (lệnh) | 100 Hz | 1,25 Hz, 2,50 Hz (nhịp 75 bpm và hài) |

Một sóng 50 Hz bị chặn đáy ở 0 V (một nửa chu kỳ gần 0 mV, nửa kia lên tới 1,5–2,5 V) cùng các hài. App đọc ở
100 Hz, đúng gấp đôi 50 Hz, nên lưới điện lệch 49,9–50,1 Hz gập thành các đợt chậm 0,05–0,45 Hz. Đó chính là các đợt
lớn, không đều trên đồ thị RX, và lý do bộ ước lượng không thấy nhịp đều.

## 4. Nguyên nhân có thể và cách kiểm tra tại chỗ

Hai giả thuyết đều khớp số đo; không có quyền truy cập vật lý thì không phân biệt được:
- **(a) Bố trí quang thay đổi** sau đợt thử MAX30102 (23–29/11). Hôm nay cảm biến MAX30102 đang nằm ở LED RED và đọc
  OK, nên khay OPT101 có thể không còn trong buồng hoặc không còn nhìn vào LED. Khi đó OPT101 nhìn ánh sáng phòng.
  Một số đèn LED rẻ dùng mạch chỉnh lưu nửa sóng, nhấp nháy đúng 50 Hz và tắt hẳn trong nửa chu kỳ, khớp với việc mức
  về gần 0 một nửa thời gian.
- **(b) Nhiễu điện lưới 50 Hz vào dây OPT101:** nguồn hoặc mass của module lỏng, hoặc chân tín hiệu A4/A0 hở. Một đầu
  vào trở kháng cao bắt nhiễu 50 Hz, và ADC chặn phần âm ở 0 V.

Kiểm tra theo thứ tự:
1. Che kín buồng (hoặc trùm vải tối), tắt LED và chạy lại pha tối. Nếu 50 Hz mất → (a), ánh sáng phòng.
2. Nếu vẫn còn → (b): đo nguồn 5 V / GND của từng module OPT101, dây ra tới A4 (IR) và A0 (RED), mass chung với Pi.
3. Đặt lại khay OPT101 vào buồng, đúng vị trí đối diện LED như ngày 21/11, rồi chạy:
   `PPG_HW_TEST=1 .venv/bin/python -m pytest tests/test_system_hardware.py -q -s` (app dừng). Kỳ vọng: mức OPT101 tăng
   hàng trăm tới hàng nghìn mV khi LED sáng, và nhịp RX đọc được ở ≥ 80 % cửa sổ.
4. Bố trí quang thay đổi thì bảng hệ số của Cân bằng AC (đo ngày 21/11) không còn đúng: cần đo lại theo
   `docs/hardware-validation/2026-11-21-dc-sweep-ac`.

## 5. Đề xuất

1. **Tắt Cân bằng AC** (nút "Cân bằng AC" trên trang Pathology) cho tới khi kênh thu đạt lại. Thêm một chốt chặn trong
   `core/ac_balance.py`: chỉ trim khi nhịp RX đọc được và khớp nhịp TX. Đây là thay đổi vòng điều khiển, cần bạn duyệt.
2. Sửa rig theo mục 4, rồi chạy `tests/test_system_hardware.py` và `scripts/system_check_hw.py --classic 600` để có số
   ổn định dài hạn của chuỗi quang.
3. Duyệt và merge bản sửa GIL/GC (`41854016`) để hết mất mẫu khi có GUI.
4. (Nhẹ) Beeper: coi việc `aplay` đóng trong lúc app đang tắt là bình thường, không ghi `ERROR`.

## 6. Chạy lại

```bash
# mọi máy (dry-run)
PPG_DRY_RUN=1 .venv/bin/python -m pytest tests/test_system_stability.py tests/test_system_hardware.py -q
# Pi, app dừng: kiểm tra ngắn (~2 phút, LED sáng) rồi bản dài
systemctl --user stop ppg-simulator
PPG_HW_TEST=1 .venv/bin/python -m pytest tests/test_system_hardware.py -q -s
.venv/bin/python scripts/system_check_hw.py OUT.json --dark 30 --classic 600 --max30102 30 --after 30
# Pi, app dừng: LED có tới OPT101 không, và phổ của kênh thu
.venv/bin/python docs/hardware-validation/2026-11-29-system-test/tools/rx_static.py OUT.json
.venv/bin/python docs/hardware-validation/2026-11-29-system-test/tools/rx_capture.py OUT.json
```
Thống kê RX bên trong GUI đang chạy: probe của `docs/hardware-validation/2026-11-29-pi4-perf/tools/` với
`PPG_PERF_RXTIME=1`.

## 7. Sau khi cắm lại OPT101 và các sửa giao diện (20:11–21:20)

### 7.1 Hai OPT101 **[Pi+HW]**

App dừng, chạy từ `~/ppg_perf_test`; MAX30102 mode tắt (đã tháo cảm biến MAX30102).

| Phép đo | Kết quả |
|---|---|
| LED bật/tắt, 2 s mỗi kênh, ~1,1 kHz (`raw/rx_static_after_plug.json`) | tắt: 4,2 / 4,3 mV (max 23 / 28 mV). IR 1500 mV → **A4 2409 mV**, A0 không đổi (4,3 mV). RED 1500 mV → **A0 1741 mV**, A4 không đổi. Ngày 21/11: 2406 / 1743 mV. Không có xuyên kênh |
| Phổ (`raw/rx_capture_after_plug.json.gz`, `tools/spectrum.py`) | tối: đỉnh lớn nhất 0,1–0,2 mV, **hết 50 Hz** (trước: 432 / 200 mV ở 49,98 Hz). Classic 75 bpm: đỉnh **1,25 Hz** IR 32 mV / RED 19 mV, hài 2,5 / 3,75 Hz, nhịp thở 0,25 Hz 4,7 mV |
| `PPG_HW_TEST=1 pytest tests/test_system_hardware.py` (`raw/pytest_hw_after_plug.json`) | **3 passed**, mọi phép kiểm đạt |
| `scripts/system_check_hw.py`, Classic 300 s headless (`raw/system_check_5min_after_plug.json`) | đạt hết. 99,12–99,32 Hz mỗi kênh, hở dài nhất 56 / 75 ms, 0 lỗi, 0 bão hòa. **Nhịp RX 30/30 cửa sổ, TB 75,06 bpm (đặt 75), sai số TB 0,43 bpm.** Tỉ số R 0,825, CV 0,87 %. Mức DC trôi −2 mV/phút (dải 17 mV trong 5 phút). TX: 0 mẫu bị bỏ |
| GUI thật, Classic 5 phút, đổi trang mỗi 30 s (probe `PPG_PERF_RXTIME`, `PPG_PERF_DACTIME`; ảnh lúc phút thứ 5: `gui-classic-after-plug.png`) | RX 87–99 Hz mỗi 30 s, hở dài nhất 148 ms, **0 lỗi ADC**; GUI hiện nhịp RX 75 bpm hai kênh, nhịp thở 16. TX: ring đầy sau ~3,5 phút, **mất 1929 mẫu** trong 5 phút (lỗi GIL có sẵn, mục 2.3; bản sửa `41854016` chưa merge) |

Giới hạn cần biết:
- IR ở DC 1500 mV cho trung vị 2406–2420 mV, đỉnh 2487 mV: sát trần OPT101 (~2,51 V đo ngày 14/11). Nó cũng vượt
  `OPT101_SATURATION_MV` = 2400, nên khung RX có thể ghi "OPT101 bão hòa" và Cân bằng AC bỏ qua cửa sổ IR đó. Muốn
  có khoảng dư thì hạ DC IR, ví dụ 1300–1400 mV.
- SpO₂ RX trên GUI (77 %, R 1,32 khi có Cân bằng AC) dùng hệ số chưa hiệu chuẩn cho đường thu. Cần chạy hiệu chuẩn
  ở trang Calibration rồi mới đọc được. Đây không phải phép đo SpO₂.

### 7.2 Vì sao "tắt MAX30102 rồi mà không thấy sóng thu"

Log app (20:15–20:16): sau lần khởi động 16:46 không có dòng `MAX30102 mode off` nào; lần Phát 20:16 vẫn ghi
`MAX30102 output: RED at 1500 writes/s`; `config.json` lưu `max30102_mode: true` lúc 20:15:52. Engine vẫn ở chế độ
MAX30102 nên RX bị tạm dừng. Hai chỗ trong giao diện làm việc này khó thấy (`gui-max30102-mode-unlabelled.png`):
- Ô tick trong Cài đặt → MAX30102 chỉ có tác dụng khi bấm thêm nút "Áp dụng chế độ MAX30102". Tick hay bỏ tick mà
  không bấm nút thì không có gì xảy ra; mở lại Cài đặt, ô tick lại hiện theo engine.
- Trang Classic vẫn ghi "IR (0x61) và RED (0x60) nhận lệnh ở 200 Hz", còn khung RX ghi "Dữ liệu cũ", không nói là
  do MAX30102.

### 7.3 Các sửa (nhánh `claude/pi4-perf-security-1f4895`)

| Commit | Thay đổi |
|---|---|
| `565c7a1a` | Warm-up sau khởi động (`ui/warmup.py`): lần lượt dàn layout từng trang ẩn bên dưới trang đang hiện, rồi gỡ ra; dựng sẵn cửa sổ Cài đặt (ẩn) cùng các tab. Trang Recordings chỉ dựng lại danh sách file khi file thay đổi |
| `8c5f336f` | Ô MAX30102 là công tắc: tick = bật, bỏ tick = tắt, có hiệu lực ngay và lưu `config.json`, kèm dòng "ĐANG BẬT / ĐANG TẮT" giải thích. Bỏ nút Áp dụng riêng. Trang Classic ghi rõ chế độ MAX30102 (cả lúc dừng: "bấm Phát sẽ chỉ phát LED RED"). Khung RX ghi "OPT101 tạm dừng trong chế độ MAX30102". Trang Neural chỉ dừng clip của chính nó |
| `00985657` | Trong warm-up, cửa sổ Cài đặt được map một lần ngoài màn hình (override-redirect, window manager không quản lý, không lấy focus), lướt qua từng tab, rồi ẩn |
| `4ffcfcdd` | **Cân bằng AC** và **Tiếng bíp** chuyển từ đầu khung RX trang Classic vào Cài đặt, thanh "Kênh thu" (`gui-settings-receiver-bar.png`). Lệnh bíp từ điện thoại vẫn hoạt động |
| `8dd9bca4` | Bước warm-up chỉ kết thúc khi 150 ms không có `<Configure>`. Cách đếm 2 lượt idle trước đó để sót trang Calibration khi Classic đang chạy |

Lỗi "cấn mode" tìm thấy và đã sửa (trong `8c5f336f`): trang Neural coi mọi clip là của mình. Đang phát bản ghi từ
Recordings mà ghé trang Neural rồi rời đi, hoặc kéo thanh trượt ở Neural, thì bản ghi bị dừng. Nút Play của Neural
hiện "Dừng" cho bản ghi đó, và trang Neural đang ẩn vẫn vẽ lại 10 lần/giây. Các chuyển mode khác đúng như thiết kế:
- Mỗi lần Phát / clip / hiệu chuẩn thay thế đầu ra trước, luôn chỉ một cặp luồng SignalGen/SignalDAC.
- Rời trang Calibration thì dừng sine hiệu chuẩn.
- Recordings báo "bị trang khác lấy đầu ra".
- Bật/tắt MAX30102 trong lúc đang phát có hiệu lực ngay. Hiệu chuẩn không bao giờ chạy kiểu chỉ RED.

### 7.4 Thời gian chuyển trang **[Pi]** (`raw/page_timing.jsonl`)

Probe `PPG_PERF_PAGETIME=1` trong `docs/hardware-validation/2026-11-29-pi4-perf/tools/probe/sitecustomize.py`, bấm
thanh điều hướng bằng `tools/ui.sh`. "Xong" là khi hai lượt idle không còn sự kiện `<Configure>`.

| | Trước (`d1968ac9`) | Sau (`8dd9bca4`), Classic đang phát |
|---|---|---|
| Lần đầu vào Calibration / Recordings / Neural | 2,64 / 1,98 / 2,67 s (154 / 111 / 148 Configure; luồng Tk bận 0,5–0,7 s) | **84 / 247 / 74 ms** (0 / 4 / 0 Configure) |
| Các lần sau | 43–224 ms | 74–77 ms |
| Mở Cài đặt lần đầu | **7,25 s** (chặn GUI 1,59 s) | **0,92 s** (chặn 0,13 s); không có Classic: 0,58 s |
| Mở Cài đặt lần sau | 80 ms | 115 ms |

Cái giá: warm-up chạy nền trong 31–42 s đầu sau khởi động. Trong đó có một lần chặn GUI ~1,5 s, lúc dựng cửa sổ Cài
đặt (khoảng giây 15–20).

### 7.5 Test

| Ở đâu | Kết quả |
|---|---|
| **[host]** `tests/test_ui_modes.py`, `tests/test_page_warmup.py`, `tests/test_system_stability.py` (dry-run, có màn hình) | 22 test mới / mở rộng đều đạt. Kiểm chéo: đưa từng file sửa về bản cũ thì test tương ứng hỏng (Neural 2, RX 1, Cài đặt 2, Classic 1) |
| **[host]** toàn bộ `tests/` | 1371 passed, **67 failed**, giống hệt con số trước khi sửa. Tất cả là test kernel huấn luyện ML (physigpt, physiomix, psf_gan…), trình cài desktop và user service; không có test UI hay app |
| **[Pi]** dry-run, màn hình `:0`, 7 file test UI và hệ thống | 50 passed, 3 failed: ba test vẽ đồ thị đã hỏng sẵn trên Pi ở bản gốc (mục 2.1) |

### 7.6 Việc còn lại

1. Nhánh này **chưa được cài vào app chính** trên Pi, mới chạy ở `~/ppg_perf_test`.
2. Mất mẫu TX khi có GUI (1929 mẫu / 5 phút) vẫn còn, đến khi merge bản sửa GIL `41854016`.
3. `config.json` của app chính đã được đặt `max30102_mode: false` (bản sao lưu:
   `~/.cache/ppg-perf/config.json.before-max30102-off-20261129`).

## 8. Kết nối với app điện thoại (21:31–21:46) **[Pi+HW+phone]**

App chính trên Pi (thư mục chính, code cũ, do người dùng mở lúc 21:28). Điện thoại Galaxy S9 (SM-G960F), app
`com.medical.simulator.debug`, điều khiển qua adb. Đọc logcat (`RpiBleManager`, `BluetoothGatt`) và `/tmp/ppg_simulator.log`
trên Pi; đồng hồ điện thoại, laptop và Pi khớp trong cùng giây.

| Kiểm tra | Kết quả |
|---|---|
| Kết nối BLE | MTU 517; notify waveform và status bật trong 0,2 s sau khi kết nối |
| Lệnh điện thoại → Pi | Phát, HR 75→78 (3 lần), HR 78→75, Dừng: Pi áp dụng cả 8 lệnh, mỗi lệnh trong ≤ 1 s sau lần chạm (log Pi có độ phân giải 1 s; `adb input` tự nó mất 0,3–0,7 s) |
| 10 phút liên tục, đang phát | Pi luôn thấy 1 thiết bị kết nối (`bluetoothctl devices Connected`, mỗi 30 s), 0 dòng ERROR/WARNING mới trên Pi, 0 cảnh báo BLE trên điện thoại. Sóng TX và RX trên điện thoại liền mạch, nhịp RX 77–78 bpm khi đặt 78 |
| Cắt link từ Pi (`bluetoothctl disconnect`) | Điện thoại nhận `GATT CONN TERMINATE PEER USER` sau 2,5 s, báo "Chưa kết nối" và **không tự nối lại** (sau 20 s vẫn 0 kết nối). Pi vẫn phát bình thường |
| Nối lại bằng tay | Qua Internet (MQTT, "Kết nối với pi4-lab1"): sóng chạy lại sau ~3 s. Qua Bluetooth ("Bluetooth (ở gần)"): GATT kết nối sau 9,4 s, notify bật sau 10,5 s |

Nhận xét (mã nguồn `MedicalSimulator`):
- App điện thoại chỉ tự nối lại **lúc khởi động** (`MainActivity.autoConnect()`). `RpiBleManager.connectToDevice` dùng
  `.retry(5, 300)` và `useAutoConnect(false)`, nên một lần rớt link giữa chừng (ra ngoài tầm, Pi khởi động lại app)
  để điện thoại ở trạng thái ngắt cho tới khi người dùng chạm nối lại.
- Khi đã ngắt, dòng đầu các khung TX/RX trên điện thoại vẫn giữ số cũ (nhịp RX, SpO₂ RX), dù vùng vẽ ghi "Chưa kết nối".
- "Mất mẫu" ở chân màn hình (tới 9xxx) là bộ đếm TX của Pi chạy code cũ có GUI (lỗi GIL, mục 2.3), không phải lỗi BLE.

### 8.1 Sửa: app điện thoại tự nối lại (repo `MedicalSimulator`, nhánh `fix/ble-auto-reconnect`, commit `314e4bf`)

`RpiBleManager` nhớ Pi mà người dùng đã nối. Khi link rớt mà không phải do người dùng ngắt, app tự nối lại bằng cách kết
nối trực tiếp, với backoff có giới hạn 1, 2, 4, 8, 15 s rồi 30 s một lần. Vòng thử lại dừng khi nối được, khi người
dùng ngắt, khi chuyển sang Internet, hoặc khi app đóng. Không hiện toast cho từng lần thử hỏng. `ReconnectBackoffTest`:
2/2 đạt (`./gradlew testDebugUnitTest`). APK debug đã cài lên Galaxy S9 bằng `adb install -r`.

| Thử trên điện thoại thật | Kết quả |
|---|---|
| Pi cắt link (`bluetoothctl disconnect`), 3 lần | Cả 3 lần tự nối lại ở lượt thử đầu; dữ liệu chạy lại sau 5,1 / 6,6 / 8,0 s tính từ lúc cắt (điện thoại mất ~2,5 s để biết link đã rớt) |
| Điện thoại không nối được trong ~29 phút (xem dưới) | Vòng thử lại chạy đúng nhịp 30 s suốt thời gian đó. Bluetooth của Pi trở lại bình thường lúc 22:26:00 thì app nối lại ngay ở lượt 42 (22:26:11) |
| Người dùng tự ngắt thì không tự nối lại | **Chưa thử được.** Lúc đó điện thoại đang mở app khác, nên tôi dừng thao tác trên điện thoại |

Sự cố do chính bài thử gây ra: để giả lập mất kết nối lâu, tôi chạy `bluetoothctl block` với điện thoại trên Pi. BlueZ
xóa bản ghi thiết bị, nên `unblock` không còn tác dụng, và điện thoại không nối được từ 21:56:50 tới khi tôi tắt/bật
Bluetooth của Pi (`bluetoothctl power off/on`, 22:25:55). Sau đó quảng bá BLE trở lại với 1 instance và điện thoại tự
nối lại. Sau này, muốn giả lập mất kết nối thì dùng `disconnect` hoặc tắt Bluetooth trên điện thoại, không dùng `block`.
