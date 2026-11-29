"""App stopped. Fast OPT101 reads (2 s per lane) with: both LEDs off; IR LED steady 1500 mV; RED LED steady 1500 mV.
Mean over 2 s averages ~100 cycles of the 50 Hz component."""
import json, statistics as st, sys, time
sys.path.insert(0, ".")
import instance_lock; instance_lock.acquire()
from hw.dac_manager import DACManager
from hw.grove_adc import GroveVoltageADC
from calibration import dac_voltage_to_code
from config import GROVE_ADC_ADDR
mv = 3280 / 4095
dac = DACManager(); assert dac.begin()
adc = GroveVoltageADC(address=GROVE_ADC_ADDR)
res = {}
try:
    for label, ir_v, red_v in (("off", 0, 0), ("ir_1500", 1.5, 0), ("red_1500", 0, 1.5), ("both_1500", 1.5, 1.5), ("off_again", 0, 0)):
        dac.set_values(dac_voltage_to_code(ir_v), dac_voltage_to_code(red_v)); time.sleep(0.3)
        for ch in (4, 0):
            t0 = time.monotonic(); x = []
            while time.monotonic() - t0 < 2.0:
                x.append(adc.read_raw(ch) * mv)
            res[f"{label}_A{ch}"] = {"mean": round(st.mean(x), 1), "median": round(st.median(x), 1),
                                     "min": round(min(x), 1), "max": round(max(x), 1), "n": len(x)}
finally:
    dac.shutdown()
print(json.dumps(res, indent=0))
json.dump(res, open(sys.argv[1], "w"), indent=1)
