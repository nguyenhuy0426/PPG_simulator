# Lỗ RX > 50 ms và "Lost" khi chạy GUI: đo trên Pi 4, 15/11/2026

Pi 4 (`ppg-rpi4`), Ubuntu 24.04, Python 3.12.3, app ở commit a4cfd0cf, trang Classic, HR 91, tiếng bíp bật,
output bật 2 phút (bản sửa: thêm 6 phút). Headless (không GUI) RX vẫn đúng 100 Hz, lỗ lớn nhất 25 ms.
Không có máy hiện sóng: thời gian là `time.monotonic()` của chính các mẫu RX và bộ đếm của engine.
Nhiệt độ SoC 74–78 °C, `get_throttled` = 0 suốt các lần đo, xung CPU 0.9–1.8 GHz (ondemand).

## Cách đo

`probe_sitecustomize.py` (đổi tên thành `sitecustomize.py`, đặt trong `~/.cache/ppg-tools/probe/`) chỉ nạp
khi app được khởi động bằng `restart_probe.sh` (thêm `PYTHONPATH`); `restart.sh` thường không nạp nó.
Mỗi 10 s nó ghi: số mẫu RX và khoảng cách lớn nhất giữa hai mẫu (từ buffer), Lost, độ đầy ring DAC, CPU từng
luồng (`/proc/self/task/*/stat`), thời gian từng lần GC (`gc.callbacks`). Chế độ đầy đủ còn có luồng watchdog
dùng `faulthandler.dump_traceback_later(45 ms)`: nếu nó không lấy lại được GIL trong 45 ms, một luồng C in
stack mọi luồng Python. `run_ab.sh NAME [ENV=...]` = khởi động lại, bấm Start output, đợi 125 s, giữ log.
Các biến A/B: `PPG_PROBE_FREEZE`, `PPG_PROBE_SWITCH`, `PPG_PROBE_DACLIMIT`, `PPG_PROBE_NORR`, `PPG_PROBE_RRTIME`.
Chỉ một client trên I²C: probe chạy trong chính process app.

## Kết quả

| Lần chạy (2 phút output) | RX mẫu / 10 s | Lỗ > 50 ms / 10 s (lớn nhất) | Lost sau 2 phút | Ring DAC tăng |
|---|---:|---|---:|---:|
| A: gốc (a4cfd0cf) | 844–969 | 2–7 (65–108 ms) | 462 | đầy sau ~85 s |
| B: + `gc.freeze()` | 860–962 | 0–5 (44–84 ms) | 398 | đầy sau ~95 s |
| C: + switch interval 1 ms | 945–990 | 1–3 (57–87 ms) | 0 | 5.0 mẫu/s |
| D: B + C | 945–996 | 0 (một lỗ 57 ms) | 0 | 5.0 mẫu/s |
| E: D + DAC bù 40 ms | 946–995 | 0 | 0 | 2.6 mẫu/s |
| G: E với switch 0.5 ms | 964–997 | 0 | 0 | 0.7 mẫu/s |
| H: E, tắt ước lượng RR (chỉ để A/B) | 962–999 | 0 (một lỗ 51 ms) | 0 | ~0 (ring 4–11) |
| **Bản sửa** (= G), 6 phút | 964–1003 | 6 lỗ 50–59 ms trong 6 phút | **0** | 0.85 mẫu/s |

### 1. Lỗ > 50 ms: GC toàn phần giữ GIL

- Ngay cả khi output tắt, một lần đọc ADC mất tới 48 ms, một `set_values` tới 88 ms, watchdog trễ 43–83 ms:
  mọi luồng cùng đứng, tức có ai đó giữ GIL.
- 11/13 dump của watchdog: luồng Tk ở `ui/trace_view.py:131` (`times, values = zip(*points)`, tạo ~800 tuple),
  các dump còn lại ở chỗ cấp phát khác (`_tx_lanes`, `beat_detector`). Đó là chỗ kích GC, không phải chỗ tốn.
- `gc.callbacks`: GC thế hệ 2 mất 47–86 ms, 1–3 lần / 10 s, khớp với số lỗ. Sau `gc.freeze()` (đóng băng
  ~42 600 đối tượng tạo lúc khởi động, một lần 44 ms khi output còn tắt) GC thế hệ 2 còn 8–26 ms.

### 2. Lost: luồng DAC thiếu thông lượng

- Một mẫu DAC = 4 syscall nhả GIL (`ioctl(I2C_SLAVE)` + `write` cho mỗi MCP4725), một tick RX cũng 4 syscall.
  Trả về từ syscall khi một luồng nặng CPU đang chạy phải đợi tới một switch interval (mặc định 5 ms) mới có lại
  GIL. RX chỉ ~86 Hz, DAC tụt sau tick 200 Hz đến khi ring 1024 mẫu đầy, sau đó mẫu cũ bị bỏ (Lost ~17/s).
- Ticker DAC bù tối đa 4 chu kỳ = 20 ms, ticker generator 4 chu kỳ = 40 ms: mỗi lần nghẽn 20–40 ms làm ring đầy
  thêm. Kiểm thử: `tests/test_gil_stalls.py` (mô phỏng 120 lần nghẽn 30 ms trong 60 s: trước +358 mẫu, sau −1).
  Đo: ring tăng 5.0 → 2.6 mẫu/s khi khớp cửa sổ bù (D → E).
- Đếm trong ticker (lần chạy F): generator không bao giờ nợ quá 2–3 tick, DAC nợ 14–20 chu kỳ và bỏ 20–50
  chu kỳ / 10 s, bắt đầu ~60 s sau Start.

### 3. Phần còn lại: ước lượng nhịp thở RX

Khi đã có ~45 s dữ liệu, mỗi lần `estimate_rx_rr` (luồng `RxRespRate`, mỗi 10 s) tốn ~420 ms CPU, ~730 ms
thời gian thực trong GUI. Trong các khoảng đó DAC bỏ chu kỳ; tắt RR (H) thì ring đứng yên. Với bản sửa ring vẫn
tăng ~0.85 mẫu/s: sau 6 phút là 312 mẫu (thêm ~1.6 s trễ TX), và theo tốc độ này Lost sẽ bắt đầu sau ~20 phút.
Chưa sửa ở đây: muốn hết hẳn phải đưa RR ra khỏi GIL (process riêng) hoặc giảm chi phí của nó.

## Bản sửa

- `core/interpreter_tuning.py`: `sys.setswitchinterval(0.5 ms)` đầu `main()`; `gc.collect(); gc.freeze()` sau
  khi GUI dựng xong. Đối tượng bị đóng băng không bao giờ được thu hồi (widget dựng một lần: chấp nhận được).
- `core/signal_engine.py`: cả hai ticker bù cùng `CATCH_UP_S = 40 ms` (generator 4 tick, DAC 8 tick ở 200 Hz).

Đây là kiểm chứng kỹ thuật về thời gian thu/phát của mô phỏng, không liên quan độ chính xác lâm sàng.

## On main, 3 December 2026

Cherry-picked onto `main` after the Pi 4 optimisation (C++ MAX30102 writer, DAC thread sleeping to its next tick,
page warm-up). Pi 4, main app directory, GUI on the Classic page, output started 16:20:49, 6 min, probe
`docs/hardware-validation/2026-11-29-pi4-perf/tools/probe` with `PPG_PERF_DACTIME=1 PPG_PERF_RXTIME=1`
(`2026-12-03-main-classic-gui-probe.jsonl`; lines before 16:20:49 are from earlier runs):

| | Before (2026-11-29, same code without this fix) | After |
|---|---|---|
| Samples dropped | 433 in 5 min (1929 in another 5 min run) | 0 in 6 min |
| Ring fill | 1023 of 1024 | 10–20 |
| DAC tick mean / sd | 5.15 / 4.1 ms | 5.000 / 0.9–1.6 ms |
| RX rate, gaps over 50 ms per 30 s | 90–95 Hz, 5–10 | 98.7–99.8 Hz, 0 |
| App CPU (one core) | ~61 % | ~74 % (pidstat, 20 s) |

Start-up log: `GC: 48248 start-up objects frozen (47 ms, output still off)`.
