# Chế độ MAX30102 chiếu cả hai LED: đo nhanh HR và SpO₂ bằng hai MAX30102 (04/12/2026)

Bộ mô phỏng nghiên cứu, không phải thiết bị y tế. Số SpO₂ ở đây chỉ cho biết chuỗi bộ mô phỏng → quang → bộ thu
tái tạo lại mức đã phát tới đâu; không phải hiệu chuẩn hay kiểm định lâm sàng.

## 1. Việc đã làm

- **App (không phải script) bật tắt cả hai LED.** Trước đây chế độ MAX30102 chỉ chớp LED đỏ, IR giữ 0 V. Nay mỗi LED
  (IR 0x61, RED 0x60) chớp 1500 lần ghi/s: cả hai cùng DC 600 mV, IR có AC 300 mV, AC của RED theo SpO₂ đặt
  (R = (110 − SpO₂) / 25) như Classic. Clip của trang Model và Recordings được ánh xạ cả hai kênh về cùng DC với một
  hệ số khuếch đại, nên tỉ số điều biến tương đối của hai kênh (thành phần của R) là của chính clip.
  Mã: `core/signal_engine.py` (`_max30102_clip_levels`, `_flicker_start`), `core/waveform_clip.py` (`modulation_map`),
  `hw/max30102_flicker.py` (`FlickerPair`), `hw/native/max30102_flicker.cpp`.
- **Một tiến trình ghi cho cả hai DAC, nhiều luồng.** Bản C++ có luồng đọc stdin chỉ giữ hàng mức mới nhất trong một
  ô nguyên tử (12 bit mỗi DAC): đường vào không bao giờ xếp hàng sau vòng định thời, ống của app không bao giờ đầy.
  Luồng định thời chỉ nạp ô đó và ghi lần lượt IR rồi RED trên cùng một lịch. Dòng vào sai số mã, hoặc 64 KiB không có
  xuống dòng, dừng bộ ghi với mã thoát 1.
- **Đo qua chính app.** Mọi lệnh (`hr`, `spo2`, `record`) đi qua file lệnh của app (`PPG_BLE_CMD_FILE`), cùng khoá JSON
  mà điện thoại gửi; LED chỉ do app điều khiển. `tools/app_schedule.sh` chỉ ghi vào file lệnh đó theo lịch. Phía laptop
  chỉ ghi serial của ESP32-S3 (`tools/serial_capture.py`).

## 2. Cấu hình đo

| | |
|---|---|
| Bộ thu | ESP32-S3 + hai MAX30102: cảm biến 1 (GPIO8/9) trước LED đỏ, cảm biến 2 (GPIO4/5) trước LED IR. LED của module 0 mA. Firmware đang nạp là bản hai cảm biến của 27/11 (chưa nạp lại) |
| Cấu hình cảm biến khi đo | `sr 3`, `avg 2` gửi qua cổng serial lúc bắt đầu ghi: 400 sps, trung bình 4, vẫn ra 100 Hz. **Không phải mặc định của firmware** (200 sps, trung bình 2). Mở cổng serial làm board khởi động lại, nên cấu hình này mất khi mở lại cổng |
| Pi 4 | App chính, bộ ghi C++, 1500 lần ghi/s mỗi LED, bus I²C 100 kHz. Trang Classic, nhịp đặt 75 bpm, tắt nhiễu |
| Lịch | SpO₂ đặt 99 → 95 → 90 → 85 → 90 → 95 → 99, mỗi mức 40 s; rồi SpO₂ 98 với nhịp 60, 90, 120 bpm, mỗi mức 35 s. 12 s đầu mỗi đoạn bị bỏ |
| Mức đã phát | Bản ghi của app (`Record CSV`, mã DAC 100 Hz) chạy qua cùng bộ ước lượng với tín hiệu thu, nên "mức phát" là SpO₂ mà bộ mô phỏng thực sự phát, không phải số đã gõ |
| Tín hiệu thu | Trung bình hai kênh số liệu thô của mỗi cảm biến, lọc thông thấp 5 Hz không trễ pha; bộ ước lượng của app `core.rx_spo2` (SpO₂) và `core.rx_heart_rate` (nhịp); thời gian mỗi mẫu theo số thứ tự (cảm biến 1: 99,96 Hz, cảm biến 2: 103,49 Hz) |

## 3. Kết quả (`raw/analysis.txt`, `raw/analysis.json`)

Một phiên, một lượt; số liệu chưa lặp lại.

### 3.1 SpO₂ (nhịp 75 bpm)

| Đoạn | Mức phát (%) | Đọc, hiệu chuẩn generator 110 − 25R | Sai số | Đọc, hiệu chuẩn đường quang 112,85 − 30,95R | Sai số |
|---|---|---|---|---|---|
| 99 (lần 1) | 97,90 | 96,28 | −1,6 | 95,86 | −2,0 |
| 95 | 93,96 | 95,44 | +1,5 | 94,83 | +0,9 |
| 90 | 89,41 | 91,59 | +2,2 | 90,06 | +0,7 |
| 85 | 85,00 | 87,53 | +2,5 | 85,03 | 0,0 |
| 90 (lượt về) | 89,41 | 90,44 | +1,0 | 88,64 | −0,8 |
| 95 (lượt về) | 93,96 | 94,94 | +1,0 | 94,20 | +0,2 |
| 99 (lượt về) | 97,92 | 96,90 | −1,0 | 96,64 | −1,3 |

- Hiệu chuẩn đường quang (fit trên phiên 26/11, dùng nguyên) cho sai số trong khoảng **−2,0 đến +0,9 điểm**; hiệu chuẩn
  của generator cho −1,6 đến +2,5 điểm, đọc cao dần khi SpO₂ giảm, đúng xu hướng đã thấy ngày 28/11.
- Mức phát nhỏ hơn mức đặt (97,9 so với 99) vì bộ ước lượng chạy trên mã DAC đã tính nhịp-theo-nhịp, không phải giá trị gõ vào.
- Ở nhịp 90 và 120 bpm (SpO₂ đặt 98) bộ ước lượng từ chối (`mismatch`: tương quan giữa hai kênh dưới 0,8), nên **không có số SpO₂ ở hai mức này**. Ở 60 bpm đọc được 96,00 (generator) và 95,51 (đường quang) so với mức phát 96,86.

### 3.2 Nhịp tim

| Đoạn | Nhịp phát (bản ghi của app) | Cảm biến 2 (IR), bộ ước lượng | Cảm biến 1 (đỏ), bộ ước lượng | Firmware cảm biến 2 (hợp lệ, trung bình) | Firmware cảm biến 1 |
|---|---|---|---|---|---|
| 75 bpm, SpO₂ 99 | 75,0 | 75,05 | 74,06 | 28/28, 72,56 | 0/27 |
| 75 bpm, SpO₂ 95 | 74,7–75,1 | 74,68–75,04 | 74,33–74,49 | 28/28, 72,44–72,45 | 11/28 và 19/27, 74,6–74,8 |
| 75 bpm, SpO₂ 90 | 75,0 | 74,83 | 74,78 | 28/28, 72,45 | 27/27, 75,6 |
| 75 bpm, SpO₂ 85 | 75,1 | 75,00 | 75,08 | 28/28, 72,69 | 27/27, 75,3 |
| 60 bpm | 60,1 | 59,98 | 59,94 | 23/23, 58,14 | 1/23 |
| 90 bpm | 89,8 | 89,69 | 89,56 | 23/23, 87,04 | 4/22 |
| 120 bpm | 120,7 | 121,08 | không đọc được | 23/23, 116,47 | 0/22 |

- Bộ ước lượng của app trên mẫu thô của hai cảm biến cho nhịp trong ±1 bpm so với nhịp phát, trừ cảm biến đỏ ở 120 bpm.
- **Nhịp firmware của cảm biến 2 thấp 3,3–3,5%** vì cảm biến này xuất 103,49 mẫu/s thay vì 100 (đồng hồ của chính nó); firmware coi 100. Nhân với 103,49/100 thì 72,56 thành 75,09 và 116,47 thành 120,5. Đây là lỗi đã ghi ở báo cáo 28/11 và vẫn chưa sửa trong firmware.
- Cảm biến đỏ chỉ được firmware chấp nhận khi xung đỏ đủ lớn (SpO₂ 90 và 85: 27/27); ở SpO₂ 99 và 95, xung đỏ nhỏ (R = 0,44 và 0,6) nên 0/27 và 11–19/27.
- 0 mẫu mất, 0 lỗi I²C phía ESP32 trong mọi đoạn (`raw/analysis.json`).

## 4. Chẩn đoán trước khi đo được (cùng phiên)

Với cấu hình mặc định của cảm biến (200 sps, trung bình 2), chạy cả hai LED làm **cả hai cảm biến báo `NO SIGNAL`** (AC trong 0,5–5 Hz gấp đôi mức khi chỉ một LED chạy), dù từng LED chạy riêng thì cảm biến đặt trước nó đọc tốt:

| LED chạy (app, `PPG_MAX30102_LEDS`) | Cảm biến 1 (đỏ) | Cảm biến 2 (IR) |
|---|---|---|
| Chỉ RED | `OK`, 90 bpm, DC ≈ 440 | tối: DC 24, `NO SIGNAL` |
| Chỉ IR | tối: DC 25, `NO SIGNAL` | `OK`, 82–85 bpm, DC ≈ 900 |
| Cả hai, mặc định | `NO SIGNAL` | `NO SIGNAL` |

- Không có lọt sáng chéo (cảm biến không đối diện LED đọc đúng mức tối).
- Hai tiến trình ghi (mỗi LED một) và một tiến trình ghi cả hai DAC đều cho cùng kết quả xấu ở cấu hình mặc định; ghi bằng Python hay C++ cũng vậy. Hạ nhịp ghi xuống 1226/s cho kết quả hơi khá hơn (cảm biến 2 `OK` xen kẽ), tức tỉ lệ giữa nhịp chớp và đồng hồ lấy mẫu của cảm biến có ảnh hưởng.
- Chuyển cảm biến sang 400 sps trung bình 4 (cùng 100 Hz ra) làm cảm biến 2 đọc được khi cả hai LED chạy; cảm biến 1 vẫn cần xung đỏ đủ lớn (mục 3.2). Nguyên nhân gốc của sự suy giảm khi cả hai LED chạy **chưa được xác định**: số liệu chỉ loại trừ lọt sáng chéo, mất mẫu và lỗi I²C. Nghi ngờ nhiễu răng cưa của sóng vuông 750 Hz vào cửa sổ lấy mẫu 411 µs, cộng với ghép nối điện giữa hai kênh LED, nhưng chưa có phép đo nào kiểm chứng.
- Dữ liệu thô: `raw/serial_diagnostics.gz`, `raw/serial_diag2.log.gz`.

## 5. Giới hạn

- Một phiên, một bàn đo, cảm biến đặt bằng tay, mỗi mức phát một lần mỗi chiều; chưa có thiết bị tham chiếu.
- Cấu hình `sr 3`, `avg 2` là lệnh bench gửi qua serial; firmware chưa được sửa hay nạp lại. Bản hai cảm biến của firmware (commit `d665f428`) được đưa lên `main` ngày 11/12/2026; cấu hình mặc định vẫn là 200 sps trung bình 2.
- Hiệu chuẩn đường quang được fit trên phiên 26/11 và dùng nguyên ở đây; sai số nêu ở trên là sai số ngoài mẫu so với phiên đó.
- Ở 90 và 120 bpm, bộ ước lượng không cho SpO₂; chưa thử mức nào khác.
- Đây không phải đánh giá lâm sàng: tín hiệu quang là sóng vuông 750 Hz do LED của bộ mô phỏng, không phải da và mạch máu.

## 6. Chạy lại

```bash
# app trên Pi, bắt cả hai LED qua file lệnh của app
PERF_ENV="PPG_BLE_CMD_FILE=$HOME/.cache/ppg-perf/cmd.json" PROBE=0 bash ~/ppg-perf-tools/run_app.sh --page Pathology
# laptop: ghi serial của ESP32-S3 (cấu hình cảm biến 400 sps trung bình 4)
python3 tools/serial_capture.py 900 raw/serial.log "stream 1" "sr 3" "avg 2" "info"
# laptop: gửi lịch lệnh cho app
bash tools/app_schedule.sh raw/schedule.tsv
# phân tích (bản ghi TX của app nằm ở dataset/data_1.csv trên Pi)
python3 tools/analyze.py raw raw/tx_recording.csv raw/analysis.json
```
