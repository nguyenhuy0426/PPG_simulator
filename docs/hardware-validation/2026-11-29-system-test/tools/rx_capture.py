"""Raw OPT101 capture with the app stopped: dark 20 s and Classic 20 s at the app's 100 Hz, then a fast IR-only and
RED-only burst (as fast as the Grove ADC answers) in the dark. Writes JSON with raw codes and timestamps."""
import json, sys, time
sys.path.insert(0, ".")
import instance_lock; instance_lock.acquire()
from config_store import apply_config_to_params, load_config
from core.signal_engine import SignalEngine
from hw.opt101_rx import OPT101Receiver
from hw.grove_adc import GroveVoltageADC
from config import GROVE_ADC_ADDR
out = {}
eng = SignalEngine.get_instance(); rx = OPT101Receiver.get_instance()
try:
    eng.begin(); p = eng.get_ppg_params(); apply_config_to_params(load_config(), p); eng.load_parameters(p)
    adc = GroveVoltageADC(address=GROVE_ADC_ADDR)
    for ch in (4, 0):                       # fast burst, LEDs off
        t0 = time.monotonic(); rows = []
        while time.monotonic() - t0 < 2.0:
            rows.append((time.monotonic() - t0, adc.read_raw(ch)))
        out[f"fast_dark_A{ch}"] = rows
    rx.begin(); rx.start(); time.sleep(20.5)
    out["dark"] = {ch: [(s.timestamp, s.raw) for s in rx.get_samples(ch)] for ch in (4, 0)}
    t_on = time.monotonic(); eng.start_simulation(p.condition); time.sleep(22)
    out["classic"] = {ch: [(s.timestamp, s.raw) for s in rx.get_samples_since(ch, t_on + 2)] for ch in (4, 0)}
    out["tx"] = eng.get_display_history()[-2000:]
    eng.stop_simulation(); rx.stop()
    for ch in (4, 0):                       # fast burst, LEDs held at the DC level of the config
        pass
finally:
    rx.stop(); eng.shutdown()
json.dump(out, open(sys.argv[1], "w"))
print("ok", {k: len(v) if isinstance(v, list) else {c: len(x) for c, x in v.items()} for k, v in out.items()})
