// ESP32-S3 + MAX30102 (I2C GPIO8/9, optional second one on GPIO4/5) + ST7789 240x240: pulse rate and PPG waveform.
//
// Tasks:
//   sensor  (prio 5) owns the I2C buses and the MAX30102s: polls each FIFO, runs the HR estimator
//                    on both channels of each sensor, streams samples/reports on the serial console.
//                    Sensor 1 (I2C_NUM_0, GPIO8/9) feeds the LCD; sensor 2 (I2C_NUM_1, GPIO4/5) is
//                    optional and serial only. Either one may be missing without stopping the other.
//   display (prio 3) owns the panel: HR, SpO2 (bench estimate), state, and one sweep per sensor:
//                    sensor 1 faces the simulator's RED LED, sensor 2 its IR LED. A missing sensor is
//                    shown as missing on its panel; everything else keeps running.
//   Both sensor and display tasks are on the task watchdog (WDT_TIMEOUT_MS, panic -> reboot), so a
//   stalled task restarts the board; a stuck LCD transfer re-initialises the panel (lcd_recover).
//   console (prio 2) parses serial commands and forwards configuration to the sensor task.
//   sensor and display never use their pins at the same time: each I2C transfer and each LCD
//   transfer holds s_pin_mtx (see APP_USE_LCD below).
//
// Serial output (115200 8N1, UART0 via the board's USB-UART bridge):
//   S,<seq>,<red>,<ir>,<ppg>,<beat>  one line per sample when streaming is on: raw 18-bit counts, the
//                                 band-passed waveform of the channel in use (pulse up) and a beat mark
//   R,<json>                      once per second
// With sensor 2 found, also:
//   T,<seq>,<red>,<ir>,<ppg>,<beat>  its samples, same fields as S
//   R,{"s2":{...}}                its report, same fields as sensor 1's, once per second
//   C,<sensor>,<seq>,<t_us>       once per second per sensor: sample index of the newest sample of the
//                                 latest FIFO read and the ESP32 time (us) of that read, to line the
//                                 two sensors' own sample clocks up
//   R,{"sensor2":{"found":...}}   when sensor 2 is found or lost
// Commands (one per line): led <red_mA> <ir_mA> | range <0-3> | stream <0|1> | ch <auto|red|ir> | info
//                           rd  (capture the module's RD/IRD pins, see rd_probe.c)
//                           sr <0-3> | avg <0-5>  (bench only; HR estimator assumes 100 Hz output)
#include <inttypes.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "esp_rom_sys.h"
#include "driver/uart.h"
#include "driver/uart_vfs.h"
#include "esp_log.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "lcd.h"
#include "max30102.h"
#include "ppg_hr.h"
#include "rd_probe.h"

static const char *TAG = "app";

// The ST7789 is optional (0 = serial output only). On the bench PCB, SPI2 driving GPIO11/12 holds the
// I2C SCL (GPIO9) low, so the LCD and the sensor take turns on s_pin_mtx: the LCD drives its pins only
// during a transfer (lcd.c), the sensor task does its I2C transfers while they are released.
#ifndef APP_USE_LCD
#define APP_USE_LCD        1
#endif

#define I2C_PIN_A          8     // tried as SDA first, then swapped if nothing answers
#define I2C_PIN_B          9
// Second MAX30102 (optional) on the second I2C controller, away from the LCD pins 11-15. GPIO4/5 are
// free on the ESP32-S3-DevKitC-1 (not strapping, PSRAM, USB or UART0). Absent is fine: everything
// else runs as with one sensor, and it is looked for again every SENSOR2_RETRY_MS.
#ifndef APP_SENSOR2
#define APP_SENSOR2        1
#endif
#define I2C2_PIN_A         4     // tried as SDA first, then swapped
#define I2C2_PIN_B         5
#define SENSOR2_RETRY_MS   3000
#define REPORT_MAX         512   // one R report line (about 330 characters)
#define SENSOR_POLL_MS     10
#define SENSOR_RETRY_MS    1000
#define MAX_READ_ERRORS    5     // consecutive I2C errors before re-initialising the sensor
#define SAT_MARGIN         512u  // counts below full scale treated as saturated
#define DISP_DECIM         2     // 100 Hz samples -> 50 columns/s -> 4.8 s across the screen
#define DISP_QUEUE_LEN     128   // points of both sensors
#define WDT_TIMEOUT_MS     5000  // sensor or display task silent this long -> panic and reboot
#define CONSOLE_BAUD       115200
#define CONSOLE_LINE_MAX   64
#define MA_TO_PA(ma)       ((uint8_t)fminf(255.0f, fmaxf(0.0f, (ma) / 0.2f + 0.5f)))

// Defaults: SpO2 mode, 200 sps averaged by 2 -> 100 Hz, 411 us (18-bit), 16384 nA full scale.
// LEDs off: this bench firmware receives the simulator's red flicker (bench/pi_red_flicker.py), the
// configuration measured on 23 Nov 2026. For a finger, set the LEDs with `led 7.2 7.2`.
static const max30102_cfg_t DEFAULT_CFG = {
    .led_red_pa = 0x00, .led_ir_pa = 0x00,
    .adc_range = 3, .sample_rate = 2, .sample_avg = 1, .pulse_width = 3,
};

typedef enum { CH_AUTO = 0, CH_RED, CH_IR } ch_sel_t;

typedef struct { uint8_t idx; bool beat; float v; } disp_point_t;   // idx 0 = sensor 1 (RED side), 1 = sensor 2

typedef struct {
    bool sensor_ok;
    uint8_t part_id;
    const char *ch_name;
    ppg_state_t state;
    float hr;
    float dc;
    float ac_pp;
    float acf;
    uint32_t lost_total;
    uint32_t i2c_errors;
    bool alc_ovf_recent;
} status_t;

static QueueHandle_t s_disp_q;
static QueueHandle_t s_cfg_q;
static SemaphoreHandle_t s_status_mtx;
static SemaphoreHandle_t s_pin_mtx;   // GPIO11/12 driven by SPI xor I2C transfer in progress
static status_t s_status[2];   // per sensor, under s_status_mtx
static float s_spo2 = NAN;     // RED-side vs IR-side sensor, under s_status_mtx
static volatile bool s_stream = true;
static volatile ch_sel_t s_ch_sel = CH_AUTO;

// ---------------------------------------------------------------- sensor

static void i2c_lock(void) { xSemaphoreTake(s_pin_mtx, portMAX_DELAY); }
static void i2c_unlock(void) { xSemaphoreGive(s_pin_mtx); }

static esp_err_t open_bus(i2c_port_num_t port, int sda, int scl, i2c_master_bus_handle_t *bus)
{
    const i2c_master_bus_config_t cfg = {
        .i2c_port = port, .sda_io_num = sda, .scl_io_num = scl,
        .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    return i2c_new_master_bus(&cfg, bus);
}

// Diagnostic: list every address that ACKs on this pin pair (printed when the sensor is missing).
static void scan_bus(i2c_master_bus_handle_t bus, int sda, int scl)
{
    char found[128] = "";
    int len = 0;
    for (uint16_t a = 0x08; a < 0x78; a++) {
        // Called with the pin lock held: on a stuck bus each probe times out (20 ms), so give the LCD
        // a turn between probes and keep the sensor task's watchdog fed.
        i2c_unlock();
        esp_task_wdt_reset();
        vTaskDelay(1);
        i2c_lock();
        if (i2c_master_probe(bus, a, 20) == ESP_OK && len < (int)sizeof found - 6)
            len += snprintf(found + len, sizeof found - len, "%s\"0x%02X\"", len ? "," : "", a);
    }
    printf("R,{\"scan\":{\"sda\":%d,\"scl\":%d,\"found\":[%s]}}\n", sda, scl, found);
}

// Diagnostic: idle level of each line with the internal pull-up, then pull-down (bus not open).
// A line that reads 0 with the pull-up is held low (short, unpowered module, wrong pin).
static void line_test(int pin_a, int pin_b)
{
    const int pins[2] = {pin_a, pin_b};
    int up[2], down[2];
    for (int i = 0; i < 2; i++) {
        gpio_reset_pin(pins[i]);
        gpio_set_direction(pins[i], GPIO_MODE_INPUT);
        gpio_set_pull_mode(pins[i], GPIO_PULLUP_ONLY);
        esp_rom_delay_us(200);
        up[i] = gpio_get_level(pins[i]);
        gpio_set_pull_mode(pins[i], GPIO_PULLDOWN_ONLY);
        esp_rom_delay_us(200);
        down[i] = gpio_get_level(pins[i]);
        gpio_set_pull_mode(pins[i], GPIO_FLOATING);
    }
    printf("R,{\"lines\":{\"gpio%d\":{\"pu\":%d,\"pd\":%d},\"gpio%d\":{\"pu\":%d,\"pd\":%d}}}\n",
           pins[0], up[0], down[0], pins[1], up[1], down[1]);

    // Bus recovery (I2C spec 3.1.16): if one line is held low and the other is high, the low one
    // is probably SDA held by a slave stopped mid-byte. Clock the high line (SCL) up to 16 times
    // as open drain until SDA is released, then send a STOP.
    for (int i = 0; i < 2; i++) {
        const int sda = pins[i], scl = pins[1 - i];
        if (!(up[i] == 0 && up[1 - i] == 1)) continue;
        gpio_set_pull_mode(sda, GPIO_PULLUP_ONLY);
        gpio_set_direction(scl, GPIO_MODE_INPUT_OUTPUT_OD);
        gpio_set_pull_mode(scl, GPIO_PULLUP_ONLY);
        int clocks = 0;
        for (; clocks < 16 && gpio_get_level(sda) == 0; clocks++) {
            gpio_set_level(scl, 0); esp_rom_delay_us(10);
            gpio_set_level(scl, 1); esp_rom_delay_us(10);
        }
        gpio_set_direction(sda, GPIO_MODE_INPUT_OUTPUT_OD);
        gpio_set_level(scl, 0); esp_rom_delay_us(10);
        gpio_set_level(sda, 0); esp_rom_delay_us(10);
        gpio_set_level(scl, 1); esp_rom_delay_us(10);
        gpio_set_level(sda, 1); esp_rom_delay_us(10);   // STOP
        gpio_set_direction(sda, GPIO_MODE_INPUT);
        esp_rom_delay_us(50);
        printf("R,{\"recover\":{\"sda\":%d,\"scl\":%d,\"clocks\":%d,\"sda_after\":%d,\"scl_after\":%d}}\n",
               sda, scl, clocks, gpio_get_level(sda), gpio_get_level(scl));
        gpio_reset_pin(sda);
        gpio_reset_pin(scl);
    }
}

static void status_found(int num, bool found, uint8_t part_id)
{
    xSemaphoreTake(s_status_mtx, portMAX_DELAY);
    status_t *st = &s_status[num - 1];
    st->sensor_ok = found;
    st->part_id = part_id;
    if (found) { st->state = PPG_STATE_WARMUP; st->hr = 0.0f; }
    s_spo2 = NAN;
    xSemaphoreGive(s_status_mtx);
}

// One MAX30102 and its bus. Sensor 1 is the main one: it feeds the LCD, the S lines and the R report,
// and when it is missing it prints the same diagnostics as before (scan, line test, "sensor":false)
// every SENSOR_RETRY_MS. Sensor 2 is optional: it streams T lines and an R,{"s2":...} report, says
// when it is found or lost (R,{"sensor2":...}) and is looked for again every SENSOR2_RETRY_MS. Each
// sensor is serviced on its own: one missing or failing never stops the other, the LCD or the console.
typedef struct {
    int num;                  // 1 or 2
    i2c_port_num_t port;
    int pin_a, pin_b;         // tried as SDA/SCL, then swapped
    int retry_ms;
    i2c_master_bus_handle_t bus;
    max30102_t dev;
    int sda, scl;
    ppg_hr_t hr_red, hr_ir;
    uint32_t seq, lost_total, i2c_err_total;
    int consecutive_err, since_update;
    bool alc_recent;
    int64_t next_try_us;
    int reported;             // sensor 2: last found/lost state printed (-1 none yet)
    uint32_t clock_seq;       // sample index and read time of the latest FIFO read, for the C line
    int64_t clock_us;
    float disp_sum;           // display decimation of the channel in use
    bool disp_beat;
    int disp_n;
} sensor_t;

static sensor_t s_s1 = {.num = 1, .port = I2C_NUM_0, .pin_a = I2C_PIN_A, .pin_b = I2C_PIN_B,
                        .retry_ms = SENSOR_RETRY_MS, .reported = -1};
#if APP_SENSOR2
static sensor_t s_s2 = {.num = 2, .port = I2C_NUM_1, .pin_a = I2C2_PIN_A, .pin_b = I2C2_PIN_B,
                        .retry_ms = SENSOR2_RETRY_MS, .reported = -1};
#endif
static volatile bool s_s2_found;

static void sensor_release(sensor_t *s)
{
    if (s->dev.dev) { i2c_master_bus_rm_device(s->dev.dev); s->dev.dev = NULL; }
    if (s->bus) { i2c_del_master_bus(s->bus); s->bus = NULL; }
}

static void sensor2_report(sensor_t *s, bool found, esp_err_t e)
{
    if (s->reported == (int)found) return;   // print changes only
    s->reported = found;
    s_s2_found = found;
    if (found)
        printf("R,{\"sensor2\":{\"found\":true,\"sda\":%d,\"scl\":%d,\"rev\":%u}}\n", s->sda, s->scl, s->dev.rev_id);
    else
        printf("R,{\"sensor2\":{\"found\":false,\"err\":\"%s\",\"sda\":%d,\"scl\":%d}}\n", esp_err_to_name(e),
               s->pin_a, s->pin_b);
}

// Look for the sensor on its pins (both orders). Returns true when it is ready.
static bool sensor_try_init(sensor_t *s, const max30102_cfg_t *cfg)
{
    esp_err_t e = ESP_ERR_NOT_FOUND;
    const int pins[2][2] = {{s->pin_a, s->pin_b}, {s->pin_b, s->pin_a}};
    i2c_lock();
    for (int i = 0; i < 2 && e == ESP_ERR_NOT_FOUND; i++) {
        sensor_release(s);
        if (open_bus(s->port, pins[i][0], pins[i][1], &s->bus) != ESP_OK) continue;
        e = max30102_init(&s->dev, s->bus, cfg);
        // The address scan can take seconds on a stuck bus: only when sensor 2 is not there to starve.
        if (e != ESP_OK && s->num == 1 && !s_s2_found) scan_bus(s->bus, pins[i][0], pins[i][1]);
        if (e == ESP_OK) { s->sda = pins[i][0]; s->scl = pins[i][1]; }
    }
    if (e != ESP_OK) {
        sensor_release(s);
        if (s->num == 1) line_test(s->pin_a, s->pin_b);
    }
    i2c_unlock();

    if (e != ESP_OK) {
        s->next_try_us = esp_timer_get_time() + (int64_t)s->retry_ms * 1000;
        status_found(s->num, false, s->dev.part_id);
        if (s->num == 1) {
            printf("R,{\"sensor\":false,\"err\":\"%s\",\"part_id\":%u}\n", esp_err_to_name(e), s->dev.part_id);
        } else {
            sensor2_report(s, false, e);
        }
        return false;
    }
    if (s->num == 1) {
        ESP_LOGI(TAG, "MAX30102 on SDA=GPIO%d SCL=GPIO%d", s->sda, s->scl);
    } else {
        sensor2_report(s, true, ESP_OK);
    }
    status_found(s->num, true, s->dev.part_id);
    ppg_hr_init(&s->hr_red);
    ppg_hr_init(&s->hr_ir);
    s->consecutive_err = 0;
    s->since_update = 0;
    return true;
}

// Channel used for the waveform/HR of one sensor: the one in a better state, IR on a tie.
static const ppg_hr_t *pick_channel(const sensor_t *s)
{
    if (s_ch_sel == CH_RED) return &s->hr_red;
    if (s_ch_sel == CH_IR) return &s->hr_ir;
    return (s->hr_red.state > s->hr_ir.state ||
            (s->hr_red.state == s->hr_ir.state && s->hr_red.acf_peak > s->hr_ir.acf_peak)) ? &s->hr_red : &s->hr_ir;
}

// SpO2 from the two sensors: R = (AC/DC) of the RED-side sensor / (AC/DC) of the IR-side sensor, each from
// the channel it uses (both channels of one sensor see the same LED). NAN unless both are there and OK.
static float spo2_now(void)
{
#if APP_SENSOR2
    if (!s_s1.dev.dev || !s_s2.dev.dev) return NAN;
    return ppg_spo2_estimate(pick_channel(&s_s1), pick_channel(&s_s2));
#else
    return NAN;
#endif
}

static int format_channels(char *out, size_t size, const sensor_t *s)
{
    const ppg_hr_t *r = &s->hr_red, *i = &s->hr_ir;
    return snprintf(out, size, "\"red\":{\"state\":\"%s\",\"hr_acf\":%.1f,\"r\":%.2f,\"hr_rr\":%.1f,\"dc\":%.0f,\"ac_pp\":%.1f},"
           "\"ir\":{\"state\":\"%s\",\"hr_acf\":%.1f,\"r\":%.2f,\"hr_rr\":%.1f,\"dc\":%.0f,\"ac_pp\":%.1f}",
           ppg_state_name(r->state), r->hr_acf, r->acf_peak, r->hr_peaks, r->dc_out, r->ac_pp,
           ppg_state_name(i->state), i->hr_acf, i->acf_peak, i->hr_peaks, i->dc_out, i->ac_pp);
}

// Read the FIFO of a found sensor and process every sample. Returns false when the sensor was dropped.
static bool sensor_poll(sensor_t *s)
{
    max30102_sample_t buf[32];
    int n = 0, lost = 0;
    bool alc = false;
    i2c_lock();
    const esp_err_t e = max30102_read_fifo(&s->dev, buf, 32, &n, &lost, &alc);
    i2c_unlock();
    if (e != ESP_OK) {
        s->i2c_err_total++;
        if (++s->consecutive_err >= MAX_READ_ERRORS) {
            ESP_LOGE(TAG, "MAX30102 #%d not answering (%s), re-initialising", s->num, esp_err_to_name(e));
            i2c_lock();
            i2c_master_bus_rm_device(s->dev.dev);
            s->dev.dev = NULL;
            i2c_unlock();
            s->next_try_us = 0;   // look for it again on the next pass
            status_found(s->num, false, s->dev.part_id);
            if (s->num != 1) sensor2_report(s, false, e);
            return false;
        }
        return true;
    }
    s->consecutive_err = 0;
    if (lost) { s->lost_total += lost; s->seq += lost; }   // keep seq honest about the gap
    s->alc_recent |= alc;
    if (n > 0) { s->clock_seq = s->seq + n - 1; s->clock_us = esp_timer_get_time(); }

    for (int i = 0; i < n; i++, s->seq++) {
        const bool sat_r = alc || buf[i].red >= MAX30102_FULL_SCALE - SAT_MARGIN;
        const bool sat_i = alc || buf[i].ir >= MAX30102_FULL_SCALE - SAT_MARGIN;
        const float yr = ppg_hr_push(&s->hr_red, (float)buf[i].red, sat_r);
        const float yi = ppg_hr_push(&s->hr_ir, (float)buf[i].ir, sat_i);
        const ppg_hr_t *use = pick_channel(s);
        const float y_use = (use == &s->hr_red) ? yr : yi;
        if (s_stream)
            printf("%c,%" PRIu32 ",%" PRIu32 ",%" PRIu32 ",%.1f,%d\n", s->num == 1 ? 'S' : 'T',
                   s->seq, buf[i].red, buf[i].ir, y_use, use->beat);
        s->disp_sum += y_use;
        s->disp_beat |= use->beat;
        if (++s->disp_n >= DISP_DECIM) {
            const disp_point_t pt = {(uint8_t)(s->num - 1), s->disp_beat, s->disp_sum / DISP_DECIM};
            if (s_disp_q) xQueueSend(s_disp_q, &pt, 0);   // drop if the display falls behind
            s->disp_n = 0; s->disp_sum = 0.0f; s->disp_beat = false;
        }
        if (++s->since_update < PPG_FS_HZ) continue;
        s->since_update = 0;
        ppg_hr_update(&s->hr_red);
        ppg_hr_update(&s->hr_ir);
        use = pick_channel(s);
        const char *ch = (use == &s->hr_red) ? "RED" : "IR";
        {
            const float spo2 = spo2_now();
            xSemaphoreTake(s_status_mtx, portMAX_DELAY);
            status_t *st = &s_status[s->num - 1];
            st->sensor_ok = true;
            st->part_id = s->dev.part_id;
            st->ch_name = ch;
            st->state = use->state;
            st->hr = use->hr;
            st->dc = use->dc_out;
            st->ac_pp = use->ac_pp;
            st->acf = use->acf_peak;
            st->lost_total = s->lost_total;
            st->i2c_errors = s->i2c_err_total;
            st->alc_ovf_recent = s->alc_recent;
            s_spo2 = spo2;
            xSemaphoreGive(s_status_mtx);
        }
        // One printf per line, so the console task cannot cut into it.
        char line[REPORT_MAX];
        int len = snprintf(line, sizeof line, "%s{\"t_ms\":%" PRId64 ",\"ch\":\"%s\",\"state\":\"%s\",\"hr\":%.1f,",
                           s->num == 1 ? "R," : "R,{\"s2\":", esp_timer_get_time() / 1000, ch,
                           ppg_state_name(use->state), use->hr);
        if (len > 0 && len < (int)sizeof line) len += format_channels(line + len, sizeof line - len, s);
        if (len > 0 && len < (int)sizeof line)
            snprintf(line + len, sizeof line - len, ",\"alc_ovf\":%d,\"lost\":%" PRIu32 ",\"i2c_err\":%" PRIu32 "}%s",
                     s->alc_recent, s->lost_total, s->i2c_err_total, s->num == 1 ? "" : "}");
        printf("%s\n", line);
        // Clock line for lining the two sensors up on the ESP32's clock: sample index of the newest
        // sample of the latest FIFO read, and when that read finished (each sensor has its own oscillator).
        if (s_s2_found)
            printf("C,%d,%" PRIu32 ",%" PRId64 "\n", s->num, s->clock_seq, s->clock_us);
        s->alc_recent = false;
    }
    return true;
}

static void sensor_task(void *arg)
{
    max30102_cfg_t cfg = DEFAULT_CFG;
    sensor_t *const sensors[] = {
        &s_s1,
#if APP_SENSOR2
        &s_s2,
#endif
    };
    const int count = sizeof sensors / sizeof sensors[0];
    ESP_ERROR_CHECK(esp_task_wdt_add(NULL));

    for (;;) {
        // --- configuration change from the console: applied to every sensor that is there, and used
        // for a sensor found later
        max30102_cfg_t nc;
        if (xQueueReceive(s_cfg_q, &nc, 0) == pdTRUE) {
            bool ok = true;
            for (int k = 0; k < count; k++) {
                sensor_t *s = sensors[k];
                if (!s->dev.dev) continue;
                i2c_lock();
                const esp_err_t ce = max30102_apply_cfg(&s->dev, &nc);
                i2c_unlock();
                if (ce != ESP_OK) { ok = false; ESP_LOGE(TAG, "config write failed on MAX30102 #%d", s->num); continue; }
                ppg_hr_init(&s->hr_red);
                ppg_hr_init(&s->hr_ir);
            }
            if (ok) {
                cfg = nc;
                printf("R,{\"cfg\":{\"red_ma\":%.1f,\"ir_ma\":%.1f,\"range\":%u,\"fs\":%.0f}}\n",
                       cfg.led_red_pa * 0.2f, cfg.led_ir_pa * 0.2f, cfg.adc_range, max30102_output_rate(&cfg));
                if (max30102_output_rate(&cfg) != PPG_FS_HZ)
                    printf("R,{\"warn\":\"output rate is not %d Hz: HR/state lines are not valid\"}\n", PPG_FS_HZ);
            }
        }

        for (int k = 0; k < count; k++) {
            sensor_t *s = sensors[k];
            if (!s->dev.dev) {
                if (esp_timer_get_time() >= s->next_try_us) sensor_try_init(s, &cfg);
                continue;
            }
            sensor_poll(s);
        }
        esp_task_wdt_reset();
        vTaskDelay(pdMS_TO_TICKS(SENSOR_POLL_MS));
    }
}

// ---------------------------------------------------------------- display
#if APP_USE_LCD

// Layout (240x240): header (missing-sensor notice, or both DCs); HR and SpO2 in seven-segment digits with
// captions; state of the HR source; then one sweep per sensor: RED side (sensor 1, GPIO8/9) on top, IR side
// (sensor 2, GPIO4/5) below, each autoscaled and advancing on its own sensor's points.
#define HDR_Y        0
#define NUM_Y        16          // HR and SpO2 digits
#define NUM_DW       20
#define NUM_DH       34
#define NUM_T        4
#define NUM_GAP      6
#define NUM_LBL_Y    52          // captions under the digits
#define STATE_Y      66
#define SPO2_X       124
#define BADGE_X      (LCD_W - 22)
#define SEP_1_Y      82
#define SEP_2_Y      160
#define TRACE_H      64
#define SCALE_WIN    LCD_W
#define BEAT_FLASH_N 8
#define TEXT_PERIOD_US 250000
// The panel cannot be read back (no MISO, CS tied low), so a lost bit framing is invisible to the firmware.
// Re-sync it by hardware reset this often; the picture is redrawn (the sweeps restart).
#define LCD_RESYNC_US  (60LL * 1000000)

typedef struct {
    const char *name;           // panel caption
    int lbl_y, y;               // caption row, top of the trace
    uint16_t color;
    uint16_t col[TRACE_H];
    float hist[SCALE_WIN];      // last screen width of values, for autoscale
    float lo, hi;
    int x, n, prev_y;
    int present;                // drawn as present (1), missing (0), not drawn yet (-1)
} trace_t;

static trace_t s_tr[2] = {
    {.name = "RED SIDE GPIO8/9", .lbl_y = 84, .y = 94, .color = C_GREEN, .present = -1},
    {.name = "IR SIDE GPIO4/5", .lbl_y = 162, .y = 172, .color = C_CYAN, .present = -1},
};

static void trace_reset(trace_t *t)
{
    t->lo = -1.0f; t->hi = 1.0f;
    t->x = 0; t->n = 0; t->prev_y = TRACE_H / 2;
}

// One column of a trace at its cursor.
static void trace_push(trace_t *t, float v, bool beat)
{
    const int x = t->x;
    t->hist[t->n % SCALE_WIN] = v;
    const int cnt = ++t->n;
    // autoscale over the last screen width, recomputed every 25 columns, eased
    if (cnt % 25 == 0) {
        const int m = cnt < SCALE_WIN ? cnt : SCALE_WIN;
        float mn = t->hist[0], mx = t->hist[0];
        for (int i = 1; i < m; i++) { mn = fminf(mn, t->hist[i]); mx = fmaxf(mx, t->hist[i]); }
        const float pad = 0.1f * (mx - mn) + 1.0f;
        t->lo += 0.5f * ((mn - pad) - t->lo);
        t->hi += 0.5f * ((mx + pad) - t->hi);
    }
    int y = (int)((t->hi - v) / (t->hi - t->lo) * (TRACE_H - 1));
    if (y < 0) y = 0;
    if (y >= TRACE_H) y = TRACE_H - 1;
    const int y0 = t->prev_y < y ? t->prev_y : y, y1 = t->prev_y < y ? y : t->prev_y;
    for (int i = 0; i < TRACE_H; i++) t->col[i] = (i == TRACE_H / 2 && (x & 3) == 0) ? C_DGREY : C_BLACK;
    for (int i = y0; i <= y1; i++) t->col[i] = t->color;
    if (beat) t->col[0] = t->col[1] = t->col[2] = C_RED;
    lcd_blit(x, t->y, 1, TRACE_H, t->col);
    // erase bar ahead of the cursor
    for (int i = 0; i < TRACE_H; i++) t->col[i] = C_BLACK;
    lcd_blit((x + 6) % LCD_W, t->y, 1, TRACE_H, t->col);
    t->prev_y = y;
    t->x = (x + 1) % LCD_W;
}

// Panel caption with the sensor's state, and the panel body when the sensor comes or goes.
static void panel_draw(trace_t *t, const status_t *st, char *last, size_t last_size)
{
    char cap[40];
    uint16_t c = C_AMBER;
    if (!st->sensor_ok) {
        snprintf(cap, sizeof cap, "%s: MISSING", t->name);
    } else {
        snprintf(cap, sizeof cap, "%s: %s", t->name, ppg_state_name(st->state));
        if (st->state == PPG_STATE_OK) c = t->color;
        else if (st->state == PPG_STATE_SATURATED) c = C_RED;
    }
    const int present = st->sensor_ok;
    if (present != t->present) {
        lcd_fill_rect(0, t->y, LCD_W, TRACE_H, C_BLACK);
        trace_reset(t);
        if (!present) lcd_text((LCD_W - 11 * 12) / 2, t->y + TRACE_H / 2 - 8, "NO MAX30102", 2, C_GREY, C_BLACK);
        t->present = present;
        last[0] = '\0';
    }
    if (strcmp(cap, last)) {
        const int ex = lcd_text(0, t->lbl_y, cap, 1, c, C_BLACK);
        lcd_fill_rect(ex, t->lbl_y, LCD_W - ex, 8, C_BLACK);
        snprintf(last, last_size, "%s", cap);
    }
}

static void draw_static(void)
{
    lcd_fill_rect(0, 0, LCD_W, LCD_H, C_BLACK);
    lcd_text(SPO2_X, NUM_LBL_Y, "SpO2 %", 1, C_WHITE, C_BLACK);
    lcd_fill_rect(0, SEP_1_Y, LCD_W, 1, C_DGREY);
    lcd_fill_rect(0, SEP_2_Y, LCD_W, 1, C_DGREY);
}

// Sensor that gives the HR: the one in a better state, then the higher autocorrelation; -1 if none is there.
static int hr_source(const status_t st[2])
{
    if (!st[0].sensor_ok && !st[1].sensor_ok) return -1;
    if (!st[1].sensor_ok) return 0;
    if (!st[0].sensor_ok) return 1;
    if (st[0].state != st[1].state) return st[0].state > st[1].state ? 0 : 1;
    return st[0].acf >= st[1].acf ? 0 : 1;
}

static void display_task(void *arg)
{
    if (lcd_init() != ESP_OK) {
        ESP_LOGE(TAG, "LCD init failed");
        vTaskDelete(NULL);
    }
    ESP_ERROR_CHECK(esp_task_wdt_add(NULL));

    int badge = 0;
    char last_hr[4], last_spo2[4], last_state[24], last_hdr[40], last_cap[24], last_panel[2][40];
    int64_t last_txt = 0, last_resync = esp_timer_get_time();
    bool redraw = true;

    for (;;) {
        esp_task_wdt_reset();
        if (lcd_take_fault()) {
            // A transfer did not complete: the panel may have lost sync (CS is tied low). Reset it.
            ESP_LOGW(TAG, "LCD transfer fault, re-initialising the panel");
            if (lcd_recover() != ESP_OK) { ESP_LOGE(TAG, "LCD recovery failed, restarting"); esp_restart(); }
            redraw = true;
            last_resync = esp_timer_get_time();
        } else if (esp_timer_get_time() - last_resync >= LCD_RESYNC_US) {
            if (lcd_recover() != ESP_OK) { ESP_LOGE(TAG, "LCD re-sync failed, restarting"); esp_restart(); }
            redraw = true;
            last_resync = esp_timer_get_time();
        }
        if (redraw) {
            draw_static();
            last_hr[0] = last_spo2[0] = last_state[0] = last_hdr[0] = last_cap[0] = '\0';
            last_panel[0][0] = last_panel[1][0] = '\0';
            s_tr[0].present = s_tr[1].present = -1;
            last_txt = 0;
            redraw = false;
        }

        disp_point_t pt;
        if (xQueueReceive(s_disp_q, &pt, pdMS_TO_TICKS(100)) == pdTRUE && pt.idx < 2) {
            trace_t *t = &s_tr[pt.idx];
            if (t->present == 1) trace_push(t, pt.v, pt.beat);   // never over the "NO MAX30102" text
            if (pt.beat) badge = BEAT_FLASH_N;
            if (badge > 0 && --badge == 0) lcd_fill_rect(BADGE_X, NUM_Y, 18, 18, C_BLACK);
            else if (badge == BEAT_FLASH_N - 1) lcd_fill_rect(BADGE_X, NUM_Y, 18, 18, C_RED);
        }

        const int64_t now = esp_timer_get_time();
        if (now - last_txt < TEXT_PERIOD_US) continue;
        last_txt = now;
        status_t st[2];
        float spo2;
        xSemaphoreTake(s_status_mtx, portMAX_DELAY);
        st[0] = s_status[0];
        st[1] = s_status[1];
        spo2 = s_spo2;
        xSemaphoreGive(s_status_mtx);

        char hdr[40], hr[4], sp[4], state[24], cap[24];
        uint16_t hcol = C_CYAN, scol = C_AMBER;
        const int src = hr_source(st);
        // Header: the missing sensor(s); with both there, the DC of each side.
        if (src < 0) {
            snprintf(hdr, sizeof hdr, "NO MAX30102");
            hcol = C_RED;
        } else if (!st[0].sensor_ok) {
            snprintf(hdr, sizeof hdr, "MISSING RED SENSOR");
            hcol = C_AMBER;
        } else if (!st[1].sensor_ok) {
            snprintf(hdr, sizeof hdr, "MISSING IR SENSOR");
            hcol = C_AMBER;
        } else {
            snprintf(hdr, sizeof hdr, "DC R%.0f I%.0f", st[0].dc, st[1].dc);
        }
        if (src < 0) {
            snprintf(state, sizeof state, st[0].part_id == MAX30100_PART_ID ? "MAX30100?" : "CHECK I2C");
            snprintf(hr, sizeof hr, "---");
            snprintf(cap, sizeof cap, "HR BPM");
            scol = C_RED;
        } else {
            const status_t *h = &st[src];
            if (h->state == PPG_STATE_OK && h->hr > 0.0f) snprintf(hr, sizeof hr, "%3d", (int)lroundf(h->hr));
            else snprintf(hr, sizeof hr, "---");
            snprintf(cap, sizeof cap, "HR BPM %s", src == 0 ? "RED" : "IR");
            snprintf(state, sizeof state, "%s%s", ppg_state_name(h->state), h->alc_ovf_recent ? " ALC" : "");
            if (h->state == PPG_STATE_OK) scol = C_GREEN;
            else if (h->state == PPG_STATE_SATURATED) scol = C_RED;
        }
        if (!isnan(spo2)) snprintf(sp, sizeof sp, "%3d", (int)lroundf(spo2));
        else snprintf(sp, sizeof sp, "---");

        if (strcmp(hdr, last_hdr)) {
            const int ex = lcd_text(0, HDR_Y, hdr, 2, hcol, C_BLACK);
            lcd_fill_rect(ex, HDR_Y, LCD_W - ex, 16, C_BLACK);
            snprintf(last_hdr, sizeof last_hdr, "%s", hdr);
        }
        if (strcmp(hr, last_hr)) {
            lcd_seg_number(0, NUM_Y, hr, NUM_DW, NUM_DH, NUM_T, NUM_GAP,
                           strcmp(hr, "---") ? C_WHITE : C_GREY, C_BLACK);
            snprintf(last_hr, sizeof last_hr, "%s", hr);
        }
        if (strcmp(cap, last_cap)) {
            const int ex = lcd_text(0, NUM_LBL_Y, cap, 1, C_WHITE, C_BLACK);
            lcd_fill_rect(ex, NUM_LBL_Y, SPO2_X - ex, 8, C_BLACK);
            snprintf(last_cap, sizeof last_cap, "%s", cap);
        }
        if (strcmp(sp, last_spo2)) {
            lcd_seg_number(SPO2_X, NUM_Y, sp, NUM_DW, NUM_DH, NUM_T, NUM_GAP,
                           strcmp(sp, "---") ? C_WHITE : C_GREY, C_BLACK);
            snprintf(last_spo2, sizeof last_spo2, "%s", sp);
        }
        if (strcmp(state, last_state)) {
            const int ex = lcd_text(0, STATE_Y, state, 2, scol, C_BLACK);
            lcd_fill_rect(ex, STATE_Y, LCD_W - ex, 16, C_BLACK);
            snprintf(last_state, sizeof last_state, "%s", state);
        }
        for (int i = 0; i < 2; i++) panel_draw(&s_tr[i], &st[i], last_panel[i], sizeof last_panel[i]);
    }
}

#endif  // APP_USE_LCD

// ---------------------------------------------------------------- console

static void console_task(void *arg)
{
    char line[CONSOLE_LINE_MAX];
    int len = 0;
    max30102_cfg_t cfg = DEFAULT_CFG;
    for (;;) {
        uint8_t c;
        if (uart_read_bytes(UART_NUM_0, &c, 1, portMAX_DELAY) != 1) continue;
        if (c != '\n' && c != '\r') {
            if (len < CONSOLE_LINE_MAX - 1) line[len++] = (char)c;
            continue;
        }
        if (len == 0) continue;
        line[len] = '\0';
        len = 0;
        float a, b;
        int i;
        char w[8];
        if (sscanf(line, "led %f %f", &a, &b) == 2) {
            cfg.led_red_pa = MA_TO_PA(a);
            cfg.led_ir_pa = MA_TO_PA(b);
            xQueueSend(s_cfg_q, &cfg, portMAX_DELAY);
        } else if (sscanf(line, "range %d", &i) == 1 && i >= 0 && i <= 3) {
            cfg.adc_range = (uint8_t)i;
            xQueueSend(s_cfg_q, &cfg, portMAX_DELAY);
        } else if (sscanf(line, "sr %d", &i) == 1 && i >= 0 && i <= 3) {
            // Bench use: the HR estimator assumes 100 Hz output; other rates only make raw data sense.
            cfg.sample_rate = (uint8_t)i;
            xQueueSend(s_cfg_q, &cfg, portMAX_DELAY);
        } else if (sscanf(line, "avg %d", &i) == 1 && i >= 0 && i <= 5) {
            cfg.sample_avg = (uint8_t)i;
            xQueueSend(s_cfg_q, &cfg, portMAX_DELAY);
        } else if (sscanf(line, "stream %d", &i) == 1) {
            s_stream = i != 0;
        } else if (sscanf(line, "ch %7s", w) == 1) {
            s_ch_sel = !strcmp(w, "red") ? CH_RED : !strcmp(w, "ir") ? CH_IR : CH_AUTO;
        } else if (!strcmp(line, "rd")) {
            const bool was = s_stream;
            s_stream = false;                 // keep the dump readable; the sensor keeps running
            vTaskDelay(pdMS_TO_TICKS(50));
            const esp_err_t e = rd_probe_capture();
            printf("R,{\"rd\":\"%s\"}\n", esp_err_to_name(e));
            s_stream = was;
        } else if (!strcmp(line, "info")) {
            printf("R,{\"info\":{\"red_ma\":%.1f,\"ir_ma\":%.1f,\"range\":%u,\"fs\":%.0f,\"stream\":%d,\"ch\":%d,"
                   "\"sensor2\":%s}}\n",
                   cfg.led_red_pa * 0.2f, cfg.led_ir_pa * 0.2f, cfg.adc_range, max30102_output_rate(&cfg),
                   s_stream, s_ch_sel, APP_SENSOR2 ? (s_s2_found ? "\"found\"" : "\"missing\"") : "\"off\"");
        } else {
            printf("R,{\"error\":\"unknown command\"}\n");
        }
    }
}

void app_main(void)
{
    // UART0 driver so the console task can read lines; stdout goes through the driver too.
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 1024, 8192, 0, NULL, 0));
    uart_vfs_dev_use_driver(UART_NUM_0);
    setvbuf(stdout, NULL, _IOLBF, 256);

    // Task watchdog: panic (and reboot, CONFIG_ESP_SYSTEM_PANIC_PRINT_REBOOT) when a subscribed task or an
    // idle task stops feeding it for WDT_TIMEOUT_MS. sdkconfig has it on without panic; set it here.
    const esp_task_wdt_config_t wdt = {
        .timeout_ms = WDT_TIMEOUT_MS,
        .idle_core_mask = (1u << portNUM_PROCESSORS) - 1,
        .trigger_panic = true,
    };
    ESP_ERROR_CHECK(esp_task_wdt_reconfigure(&wdt));

    s_status_mtx = xSemaphoreCreateMutex();
    s_pin_mtx = xSemaphoreCreateMutex();
    configASSERT(s_pin_mtx);
#if APP_USE_LCD
    lcd_set_pin_lock(s_pin_mtx);
#endif
#if APP_USE_LCD
    s_disp_q = xQueueCreate(DISP_QUEUE_LEN, sizeof(disp_point_t));
    configASSERT(s_disp_q);
#endif
    s_cfg_q = xQueueCreate(2, sizeof(max30102_cfg_t));
    configASSERT(s_status_mtx && s_cfg_q);
    if (max30102_output_rate(&DEFAULT_CFG) != PPG_FS_HZ) ESP_LOGE(TAG, "sensor rate != estimator rate");

    xTaskCreatePinnedToCore(sensor_task, "sensor", 6144, NULL, 5, NULL, 1);
#if APP_USE_LCD
    xTaskCreatePinnedToCore(display_task, "display", 4096, NULL, 3, NULL, 0);
#endif
    xTaskCreatePinnedToCore(console_task, "console", 4096, NULL, 2, NULL, 0);
}
