"""Optical loop of the Neural page's four sources without the GUI session: the strips are mapped to DAC millivolts
with the app's WaveformClip (dc + ac*x, linear interpolation between strip samples), written to the two MCP4725 at
200 Hz and the two OPT101 lanes are read at 100 Hz from the Grove Base HAT voltage registers, all in one thread of one
process (smbus2). This is not the app's SignalEngine: after a reboot the Pi sat at the login screen and the engine's
DAC back-end could not open the GPIO chip from an SSH session. Run with the app stopped.
usage: optloop_direct.py previews.json out.json DC_MV AC_MV"""
import json, sys, time
sys.path.insert(0, '.')
from smbus2 import SMBus, i2c_msg
from core.neural_preview import Preview
from core.waveform_clip import WaveformClip

ADC, FS_MV, RED, IR, CH_IR, CH_RED = 0x08, 3280.0, 0x60, 0x61, 4, 0
DAC_HZ, HOLD_S, REST_S = 200, 4.0, 12.0
bus = SMBus(1)
code = lambda mv: max(0, min(4095, int(round(mv/FS_MV*4095))))
def dac(a, c): bus.write_byte_data(a, (c >> 8) & 0x0F, c & 0xFF)
def dac_read(a):
    m = i2c_msg.read(a, 3); bus.i2c_rdwr(m); b = list(m); return (b[1] << 4) | (b[2] >> 4)
def mv(ch):
    bus.write_byte(ADC, 0x20+ch); return bus.read_word_data(ADC, 0x20+ch)

def run(level_at, seconds):
    """level_at(t) -> (ir_mv, red_mv). Returns rows (t, ir_rx_mv, red_rx_mv), late ticks, worst lateness, errors."""
    rows, late, worst, errors, n = [], 0, 0.0, 0, int(seconds*DAC_HZ)
    t0 = time.monotonic()
    for k in range(n):
        due = t0+k/DAC_HZ
        now = time.monotonic()
        if now < due:
            time.sleep(due-now)
        else:
            lag = now-due
            worst = max(worst, lag)
            late += lag > .5/DAC_HZ
        ir, red = level_at(k/DAC_HZ)
        try:
            dac(IR, code(ir)); dac(RED, code(red))
            if k % 2 == 0:
                rows.append((round(time.monotonic()-t0, 5), mv(CH_IR), mv(CH_RED)))
        except OSError:
            errors += 1
    return dict(rows=rows, late_ticks=late, worst_late_ms=round(1000*worst, 2), i2c_errors=errors, ticks=n,
                wall_s=round(time.monotonic()-t0, 3))

previews = json.load(open(sys.argv[1]))
dc, ac = float(sys.argv[3]), float(sys.argv[4])
out = dict(dc_mv=dc, ac_mv=ac, dac_hz=DAC_HZ, rx_hz=DAC_HZ//2, runs={})
try:
    out["dark"] = run(lambda t: (0, 0), 3)
    out["steady"] = run(lambda t: (dc, dc), 8)
    med = lambda rows, i: sorted(r[i] for r in rows)[len(rows)//2]
    print("dark IR/RED", med(out["dark"]["rows"], 1), med(out["dark"]["rows"], 2), "steady", dc, "mV ->",
          med(out["steady"]["rows"][400:], 1), med(out["steady"]["rows"][400:], 2), flush=True)
    for name, p in previews.items():
        clip = WaveformClip.from_preview(Preview(p["name"], [tuple(r) for r in p["samples"]], p["native_fs"], None,
                                                 None, None, "", None, ""), dc, ac)
        first, last = clip.at(0), clip.duration-1e-6
        run(lambda t: (1000*first[0], 1000*first[1]), HOLD_S)          # LEDs settled at the strip's first sample
        r = run(lambda t: tuple(1000*v for v in clip.at(min(t, last))), clip.duration)
        r.update(readback=(dac_read(IR), dac_read(RED)), fs=clip.sample_rate, tx=[(round(1000*ir, 3), round(1000*red, 3))
                 for _, ir, red in clip.samples], provenance=p.get("provenance"), seed=p.get("seed"))
        out["runs"][name] = r
        print(name, "rx", len(r["rows"]), "late", r["late_ticks"], "worst ms", r["worst_late_ms"], "errors",
              r["i2c_errors"], "wall", r["wall_s"], flush=True)
        dac(IR, 0); dac(RED, 0); time.sleep(REST_S)
finally:
    dac(IR, 0); dac(RED, 0)
    json.dump(out, open(sys.argv[2], "w")); print("saved; DACs parked", flush=True)
