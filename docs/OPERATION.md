# Operation manual

How each page and mode behaves, and how the signal is calculated. Installation is in the
[main README](../README.md).

The Calibration page described here exists only on branch `archive/full-features-2026-12-11`.

## Pages and modes

**Monitor:** adjust HR, SpO₂ target, respiration and noise with sliders, or type a
value and press Enter. Run starts TX; Stop parks both DAC command values at zero.
Record CSV starts capture; Save recording closes the file into `dataset/data_N.csv`.
Closing the app saves an active recording. The plotted signal is generated TX,
not an optical measurement. The right-hand numbers are setpoints.

**Signal setup:** each tab applies only when its Apply button is pressed.
Blank RED AC derives it from SpO₂. Explicit RED AC disconnects that amplitude
from the SpO₂ target and the monitor reports this. Lock AC holds AC while a PI
change moves IR DC; Lock DC lets PI move AC; both locks make PI read-only.
Feature times are quoted at 60 bpm and scale with cycle duration.

For a repeatable nominal waveform, disable respiratory modulation and all three
physiological dynamics switches on the Respiration tab. Otherwise modulation,
HR coupling and beat variability deliberately change the instantaneous AC/HR.

**Calibration & Sine Generator:** enter sine frequency (1–10 Hz) and peak output (100–3280 mV),
then Start calibration. Opening the page alone does not start output. Leaving the
page stops an active calibration. Sine calibration drives both MCP4725 DAC channels simultaneously.

**Optical operating levels (after moving an LED carrier or the receiver):** each
LED→OPT101 path has its own gain, turn-on and ceiling. On 2026-11-14 the IR
driver stopped adding current above ~0.6–0.75 V DAC (~3 mA) and the OPT101
outputs topped out at ~2.5 V (datasheet minimum at 3.3 V: 2.0 V). Drive past
the IR knee made the IR reading fall for seconds; that, not the ADC or the UI,
clipped the old Calib sine. See docs/hardware-validation/2026-11-14-ir-overload.

**Calibration pass dots.** Set IR/RED levels (DAC mV), an optional ± sine and a
± tolerance, then Start. The dot beside each RX lane blinks green while the
OPT101 lane reads the sent level (or the sine peak/trough) within the
tolerance; the text shows the received value and Δ = received − sent. There is
no automatic optical compensation: a dot that stays red means that path's
optical gain or range differs, to be fixed in the optics or the levels.

**Live RX card:** every page shows an RX card to the right of its TX plot
(the Signal setup window has none). The receiver samples the Grove Base Hat ADC at 100 Hz and refreshes the UI at up to 10 Hz,
plotting an 8-second rolling window for A4 (IR) and A0 (Red). Each lane plots the AC part only: the mean of
the lane over the window (its DC level) is subtracted, the axis is centred on 0 mV and the header gives the
peak-to-peak swing (`AC 60 mV p-p`) instead of the received level. The Calibration page is the exception: it
plots the received millivolts, because there the received level is checked against the sent one. Only the plot
changes; the RX rate, SpO₂ and respiratory-rate estimates, the TX/RX log and the stream to the phone keep the raw
samples. Each lane also shows its connection status (`LIVE`, `STALE`, `DRY RUN`, `DISABLED`, or `FULL SCALE`).

**AC balance (Classic):** each LED -> OPT101 path has its own small-signal gain, and the IR one grows with the DC
level (DC sweep of 2026-11-21 at 45 mV AC: received/sent AC 1.28-2.08 on IR, 1.12-1.25 on RED). With
**AC balance: on** (button on the RX card, saved in `config.json` as `ac_balance_enabled`, default on) the AC
written to each DAC is scaled so the AC the OPT101 receives equals the AC set on the page (`core/ac_balance.py`):
a feedforward factor 1/g(DC) from the measured gain table (`ac_gain_table` in `config.json` replaces the
built-in one), then a closed-loop trim that compares the per-beat AC of TX and RX every 10 s and moves at most
15 % per update within 0.6-1.6. The loop skips windows with OPT101 saturation, RX gaps, too few beats or an
unsteady pulse, and holds during the receive SpO₂ calibration. The TX plot keeps the set waveform; its header
gives the factor (`DAC AC ×0.53`). Only the Classic AC is scaled: DC, Calibration test signals and played clips
are not. Receive SpO₂ fits record whether AC balance was on and apply only in that state. This balances the AC at
this simulator's own receiver; it is not a calibration of another receiver.
Dry-run mode and unplugged sensors explicitly show disconnected states without fabricating data.

**MAX30102 mode (Settings → MAX30102):** tick *MAX30102 mode* (it takes effect at once); the choice is saved
in `config.json` (`max30102_mode`).

- **What the mode does:**
  - DC of both channels is set to the preset 600 mV and IR AC to 300 mV and held there; the amplitude tab cannot
    move them while the mode is on. RED AC is not held: it follows the SpO₂ target (R = (110 − SpO₂) / 25), as in
    Classic.
  - Both LEDs are driven, each as an on/off flicker at 1500 writes/s whose on-level follows the PPG, capped at
    1000 mV.
  - Heart rate, SpO₂ target, respiration and noise remain yours, on the page or from the phone.
  - Switching the mode off puts your own DC/AC back. A saved configuration keeps your values, not the preset.
- **Model and Recordings in this mode:** both lanes of a clip are mapped onto DC 600 mV with one gain, so the larger
  lane's pulse spans 600 → 900 mV and the ratio of the two lanes' relative modulations (what R is made of) is the
  clip's own; the shape, beat timing and respiration are kept. The DC/AC sliders of the PPG morphology page do not apply, and both
  pages say so in their status line.
- **Rates:** the writes come from one separate paced process (`hw/max30102_flicker.py`, or the native build). The
  rate is chosen to stay away from multiples of the sensor's sample rate: 2000 writes/s at 200 sps read 144 bpm for
  75 bpm. One bus carries one transaction at a time: two writer processes (one per LED) each waited for the other and
  both receivers lost the pulse on the bench, so both DACs share one schedule. Bench overrides: `PPG_MAX30102_LEDS`
  (`both`, `ir`, `red`) and `PPG_MAX30102_WRITE_HZ`.
- **OPT101:** acquisition is paused while the output runs, because its I2C reads disturbed the write timing. AC
  balance does not apply in this mode.
- **Not covered:** the output is a heart rate and an R for a MAX30102 pair, not a calibrated waveform or a clinical
  SpO₂. A Calibration-page test signal is never flickered.

**Neural Sequence & Morphology Evaluation:** the **04 PPG morphology** page allows selecting
between the standard three-Gaussian pulse synthesis and an experimental 30-second LSM-GAN
continuous pulse sequence. Clips automatically stop at 30 seconds or upon navigating away.
Opening the screen does not activate DAC output without an explicit Play action.
The TX card stacks the generated lane over the real reference lane; the RX card
on the right shows A0/A4 from the receiver.

**Recordings:** review saved TX command CSVs. Play sends the recorded DAC codes to
the LEDs in place of Classic; the trash button deletes a file and Upload to DB
sends one file to the database (each asks for a second tap). The session
list is a drawer that folds to one icon and closes after a recording is picked.
Recorded TX sits on the left and the live RX card on the right; that RX is the ADC
reading at viewing time, not data stored in the recording. New files
contain `Time_s` and `Source`; the first seven columns retain the legacy schema.
Legacy files without timestamps explicitly assume 50 Hz for screen playback.
CSV output is a model command record, not proof that a DAC wrote every sample.

**Bench Diagnostics & Optical Validation:** for physical sensor testing with the OPT101 / CJMCU-101 module,
follow the testing protocol in [docs/opt101-a0-diagnostic-2026-10-01.md](opt101-a0-diagnostic-2026-10-01.md):
1. Verify module pinout (ensure 1 MΩ internal feedback loop between pins 4 & 5; do not leave floating).
2. Measure baseline dark voltage under complete optical enclosure sealing.
3. Perform stepped sine excitation (1, 2, 5, 10 Hz) via DAC to measure sensor linearity, phase shift, and harmonic distortion.
4. If high-frequency ripple or ADC noise is present, insert an anti-aliasing RC filter ($R = 4.7\text{ k}\Omega$, $C = 1\ \mu\text{F}$, $f_c \approx 33.9\text{ Hz}$) between the OPT101 OUT pin and Grove A0 input. Keep Grove signals strictly $\le 3.3\text{ V}$.

| Calibration and RX status | Recording review |
|---|---|
| ![Calibration screen](ui/calibration-1280.png) | ![Saved waveform playback screen](ui/recordings-1280.png) |

## Signal relationships and limits

`PI = AC_IR / DC_IR × 100`; at DC=1500 mV, PI=3% gives nominal AC=45 mV.
RED is derived with the full ratio-of-ratios:

`R = max(0, (A − SpO₂_target) / B)`

`AC_RED = R × AC_IR × DC_RED / DC_IR`

The defaults A=110 and B=25 are an empirical example, not universal optical
calibration. The former R clamp of 0.4–1.6 has been removed so low SpO₂ targets
change the generated ratio. A negative requested R cannot be synthesized; the
monitor reports it. Unequal respiration depth and manually pinned RED AC can
change the instantaneous ratio from the nominal target.

PPG uses a normalized three-Gaussian shape. Respiratory depth defaults to 4% of
AC per channel, with baseline/amplitude/RSA modulation individually selectable.
Apnea suppresses respiratory modulation while cardiac pulses continue.

Direct AC entry spans 0–1500 mV and DC entry 0–1500 mV, matching the Android
app. PI-driven AC stays inside the direct AC range at these limits; output
offset spans 0–2000 mV with DC+offset≤3000 mV. Gain,
noise and modulation can still exceed DAC headroom: the output clamps to the
configured rails and the clipping counter reports it. A clipped waveform does
not meet the requested amplitude or ratio.

50/60 Hz mains noise is rejected by the 100 Hz synthesis model; 10× interpolation
does not create additional bandwidth. Likewise, the MCP4725 code step is about
0.80 mV at 3.28 V: software entry resolution is finer than physical DAC resolution.

The LED-driver topology in the supplied drawing is DAC → op-amp → NPN current
sink with emitter feedback through R_sense. The 3D preview defaults to this direct
command path, and offers the older 10k/10k divider hypothesis separately. Its
`I ≈ Vcmd/R` readout is an ideal estimate; current, compliance and optical response
must be measured on the actual assembly. No wiring, transistor or resistor is
changed by this software update.
