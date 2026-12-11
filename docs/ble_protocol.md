# BLE Remote-Control Protocol (Android ↔ PPG Simulator) — v2 + v3 pages

FROZEN contract between this app (`comm/ble_server.py`, `bless` peripheral) and
the Android controller app `com.medical.simulator` (`ble/RpiBleManager.java`,
Nordic BLE library). Do not change either side without updating the other.

v2 additions (Pi side, backwards-compatible for parameter-only clients):
explicit **run/record** control, programmatic CSV **playback** (`pb`), the
control-state fields in the status frame, per-key command isolation, the
PI-while-locked translation, and the grace-window echo rule. The
implicit "first command auto-starts the simulation" behavior is REMOVED —
press RUN.

Optional write security: with `--ble-secure` the Pi accepts commands only from
a phone that has paired with it (off by default; see [Security](#security)).

## GATT layout

| Role | UUID | Properties | Direction | Cadence |
|---|---|---|---|---|
| Service | `12345678-1234-5678-1234-56789abcdef0` | — | — | — |
| Command | `12345678-1234-5678-1234-56789abcdef1` | write, write-without-response | App → Pi | on user input (250 ms debounce) |
| Waveform | `12345678-1234-5678-1234-56789abcdef2` | notify | Pi → App | ~50 Hz (env `PPG_BLE_WAVEFORM_RATE`) |
| Status | `12345678-1234-5678-1234-56789abcdef3` | read + notify | Pi → App | ~5 Hz (env `PPG_BLE_STATUS_RATE`) |

Advertised local name: **`MedicalSimulatorRPi`**. The Android app requests
MTU 256; a status JSON measures ~200–207 bytes in normal operation and has a
**worst case of 247 bytes** even with every amplitude at its 4-digit maximum,
`"android"` origin and a 9-digit `seq` — because `pb_file` is truncated to
14 characters (`PB_FILE_MAX_CHARS`). Notifications cap at MTU−3, so the
client's negotiated MTU must be **≥ 250** (the Android app requests 256).
The waveform payload (≤ 8 bytes) is truncated-safe at default MTU 23.

The table is the same in both security modes. With `--ble-secure` the Command
characteristic additionally requires an encrypted link (see [Security](#security)).

## Security

The Command characteristic is the only way a phone changes the simulator, so
it is the one that can be locked. Waveform and Status stay readable and
subscribable without pairing in both modes: they carry setpoints and the
synthetic waveform (no personal data), and reading them changes nothing.

| Mode | Pi flag | Who can write commands |
|---|---|---|
| Open (default) | none, or `--no-ble-secure` | any BLE central in range |
| Secure | `--ble-secure` | only a central on an encrypted link, i.e. a phone that has paired (bonded) with the Pi |

At startup open mode logs the warning `[BLE] Command writes are accepted from
any BLE central without pairing …`; secure mode logs `[BLE] Command writes
require an encrypted link (paired phones only)`.

**Why open is still the default.** Secure mode changes this contract: the
Android app must bond and send write requests (below; the current app does
neither) and the Pi needs a pairing step. Neither has been tested on the Pi with the phone yet. Make
secure the default (`SECURE_WRITES_DEFAULT` in `comm/ble_server.py`, or add
`--ble-secure` to the launcher) once the [validation checklist](#validation-checklist-pi--phone)
passes.

### What secure mode enforces

- `bless` 0.3.0, the only release `requirements/ble.txt` allows, has one
  write-security permission, `GATTAttributePermissions.write_encryption_required`.
  Its BlueZ backend registers it as the characteristic flag `encrypt-write`.
- BlueZ (checked in the 5.72 and 5.85 sources) turns `encrypt-write` into an
  encrypted-write permission on the Command value and checks it for Write
  Request, Write Command (write-without-response) and Prepare Write. On a link
  that is not encrypted, a Write Request fails with ATT error `0x0F`
  (Insufficient Encryption) and a Write Command is dropped silently: ATT has no
  reply for commands. The app never sees either write and logs nothing.
- The GATT table does not change: same UUIDs, same Command properties (write,
  write-without-response), no extra descriptor.
- On a bonded phone's encrypted link all traffic is encrypted, waveform and
  status notifications included.

### What it does not do

- **No MITM protection.** bless 0.3.0 has no permission for BlueZ's
  `encrypt-authenticated-write`, so an unauthenticated ("Just Works") pairing
  is enough to write. Keep pairing windows short: anyone in radio range who
  pairs during one can write.
- **No per-phone allow-list.** Every bonded device can write; bless does not
  pass the writer's identity to the app.
- **Local inputs are not covered.** The Pi GUI and the `PPG_BLE_CMD_FILE`
  test hook (active only when that variable is set) change parameters
  without Bluetooth.
- **Who may pair is decided by BlueZ, not by this app.** BlueZ accepts a new
  pairing only while a pairing agent is registered. With the stock
  `/etc/bluetooth/main.conf` (`AlwaysPairable = false`) it makes the adapter
  non-bondable when no agent is registered and rejects the Just Works
  confirmation ("No agent available"). The app registers no agent; if a
  desktop Bluetooth applet on the Pi registers one, the adapter stays pairable
  and the applet decides. Check `Pairable:` as shown below.

### Pairing a phone (on the Pi, once per phone)

BlueZ stores the bond in `/var/lib/bluetooth`; it survives app restarts and
reboots. Keep the simulator running, so the phone can find and connect to the
Pi, and open a second terminal on the Pi:

```bash
bluetoothctl
```

```text
[bluetooth]# default-agent
# Start bonding from the phone app (next section). bluetoothctl then asks, for example:
#   Confirm passkey 123456 (yes/no):   answer yes only if the phone shows the same number
#   Accept pairing (yes/no):           Just Works, no number to compare
[bluetooth]# devices Paired
[bluetooth]# quit
```

The interactive session registers a pairing agent and `default-agent` makes
BlueZ ask it. The phone must appear under `devices Paired`. After `quit`
bluetoothctl's agent is gone and, unless another agent is registered (see
above), BlueZ stops accepting new pairings:

```bash
bluetoothctl show | grep Pairable    # expect: Pairable: no
```

To revoke a phone: `bluetoothctl remove <address from 'devices Paired'>`. If
the phone loses its bond (unpaired, app data cleared), remove it on the Pi as
well and pair again: with BlueZ's default `JustWorksRepairing = never` the Pi
refuses a Just Works re-pairing from a device it still holds keys for.

### What the Android app must do (secure mode)

`RpiBleManager.java` is not in this repository. Its source as of
MedicalSimulator commit 62ccd45 (read, not run) does **not** meet items 1
and 2 yet: it sends commands with `WRITE_TYPE_NO_RESPONSE` and never calls
`createBond()`. Started with `--ble-secure`, the Pi would drop every command
from that app silently, and nothing would make the phone pair. Change the app
first.

1. **Bond before the first command.** If `BluetoothDevice.getBondState()` is
   not `BOND_BONDED`, call `createBond()` (Nordic BLE library 2.2.1+:
   `createBondInsecure()`) while the Pi is in a pairing window, and wait for
   `BOND_BONDED`.
2. **Send commands as write requests** (`WRITE_TYPE_DEFAULT`), not
   `WRITE_TYPE_NO_RESPONSE`. Over a link that is not encrypted yet, the Pi
   drops write-without-response silently: the phone gets no error, and the
   next status frame (origin `rpi`) moves its sliders back to the Pi's
   unchanged values. A write request fails with status 15
   (`GATT_INSUFFICIENT_ENCRYPTION`) instead; AOSP's `BluetoothGatt` then
   retries it with an authentication requirement, asking the stack to encrypt
   the link first, and reports the failure to the app only if the retries fail
   too.
3. **Do not re-bond on every connection.** The Nordic library's `ensureBond()`
   deletes an existing bond and pairs again; outside a pairing window the Pi
   rejects that and the phone is left with no bond.
4. Treat a write that still fails with status 5 or 15 as "not paired" and tell
   the user to pair while the Pi is in a pairing window.

### Validation checklist (Pi + phone)

Not run yet. Each step needs the Pi with the Android app:

1. Pi with `--ble-secure`, phone not bonded: a command does not apply (no
   `[BLE] Command applied` line in `/tmp/ppg_simulator.log`) and the status
   frame keeps the old values.
2. Pairing window, bond from the app: the same command applies.
3. Restart the app, then reboot the Pi: commands apply without pairing again.
4. A second, unpaired central (for example nRF Connect): waveform and status
   readable, writes rejected.
5. Pi without `--ble-secure`: behaviour unchanged.

## Command (WRITE, app → Pi)

UTF-8 JSON. All keys optional — **delta merge**, only present keys are applied.
Parameter values are clamped to `models/limits.py` (AC/DC amplitude:
**0–1500 mV**). Each key is applied inside its own guard: a value that raises
is logged and skipped, and **every other key of the same command still
applies**.

```json
{"hr":75,"spo2":98,"rr":16,"pi":2.50,"noise":0.10,"condition":0,
 "ac_ir_mv":45.0,"ac_red_mv":45.0,"dc_ir_mv":1500.0,"dc_red_mv":1500.0,
 "run":true,"record":false,"record_file":"data_1.csv","origin":"android"}
```

| Key | Meaning | Range |
|---|---|---|
| `hr` | heart rate setpoint | 10–300 BPM |
| `spo2` | SpO₂ target | 0–100 % |
| `rr` | respiration rate | 1–150 BrPM |
| `pi` | perfusion index; neither app shows PI since 2026-11-18, the key stays for older clients | 0.01–30 % (see PI/lock note) |
| `noise` | artefact level | 0–1 |
| `condition` | condition mode index | 0–5 (Normal … Vasodilation) |
| `ac_ir_mv` / `ac_red_mv` | explicit AC amplitude | 0–1500 mV (`ac_red_mv` explicit uncouples RED from SpO₂) |
| `dc_ir_mv` / `dc_red_mv` | DC baseline | 0–1500 mV |
| `run` | **v2** start/stop the simulation (current condition) | `true` / `false`; also accepts `1`/`0`/`"true"`/`"false"`. Idempotent. |
| `record` | **v2** start/stop CSV recording (engine-owned sink → `dataset/`) | `true` / `false`. Requires `run:true` first; needs no GUI. Idempotent. |
| `record_file` | **v2** shared recording basename | Short bare `.csv` name. Both sides use it for the synchronized recording session. |
| `pb` | **v2** drive the Pi's recordings playback; since 2026-11-18 the recording's DAC commands go to the LEDs in place of Classic (screen only when there are no DACs) | `"start"` \| `"stop"` \| `"pause"` \| `"resume"` |
| `pb_file` | **v2** recording to play (with `pb:"start"`) | bare file name in `dataset/`; `.csv` appended if omitted; directory components are stripped; missing file → logged, no crash |
| `origin` | informational | ignored by the Pi |
| `seq` | informational | ignored by the Pi |

Notes:

- **PI while AC+DC are both locked** (set on the Pi's Signal setup tab):
  `engine.update_perfusion_index` would be a no-op, so the Pi *translates*
  `{"pi":P}` into `AC_ir = P/100 × DC_ir` and writes AC directly. The phone's
  intent lands on the device, and the next status frame echoes the resulting
  `pi`/`ac_ir_mv`.
- An unknown `pb` action is logged and ignored; `pb` commands are queued on
  the engine and applied by the GUI thread (typically within ~40 ms). In
  headless mode there is no playback UI, so a queued `pb` request is simply
  never serviced.
- Malformed JSON is logged and dropped (never crashes). Commands never
  auto-start the simulation (v2); the phone's RUN button is the trigger.

### Command examples (v2)

```json
{"run":true}
{"hr":90,"pi":4.0}
{"record":true}
{"pb":"start","pb_file":"data_1.csv"}
{"pb":"pause"}
{"pb":"resume"}
{"pb":"stop"}
{"run":false}
```

Parameter commands are delta-merged; omitted keys keep their current values.
When a packet contains both `pi` and explicit AC/DC fields (as a full phone
snapshot does), the explicit AC/DC values are authoritative and `pi` is
recomputed from `AC_IR / DC_IR * 100`. A packet containing `pi` without an
explicit AC IR value derives AC from PI; a packet containing only DC derives AC
from the current PI. This prevents a stale PI field from overwriting a slider
value in the same packet.

### Applied echo

`handle_command` returns the applied map (clamped values / resulting state);
`"run"` and `"record"` report the **post-command engine state**, so an
idempotent repeat (e.g. `{"record":true}` while already recording) confirms
`true` without restarting anything. On a Pi with log DEBUG at
`/tmp/ppg_simulator.log` these appear as `[BLE] Command applied: …`.

## Waveform (NOTIFY, Pi → App)

UTF-8 text `"%.2f"` of the **display IR signal in millivolts** (DC + AC +
noise, the same value that drives the DAC display path), e.g. `"1520.43"`.
The waveform keeps broadcasting the engine's last ring value while the
simulation is stopped — on a fresh dry-run that is the seeded DAC center
(≈ 1640 mV), not `"0.00"`. Clients must use the status frame's `running`
field as the authoritative stopped indicator, not the waveform text.

## Status (NOTIFY/READ, Pi → App)

UTF-8 JSON, ~5 Hz:

```json
{"hr":75.0,"spo2":98.0,"rr":16.0,"pi":3.0,"noise":0.0,"condition":0,
 "ac_ir_mv":45.0,"ac_red_mv":21.6,"dc_ir_mv":1500.0,"dc_red_mv":1500.0,
 "running":true,"recording":false,"pb":0,"origin":"rpi","seq":42}
```

While playback is active (`pb > 0`) the frame additionally carries
`"pb_file"` (truncated to 14 chars):

```json
{…,"running":true,"recording":false,"pb":1,"origin":"rpi","seq":88,
  "pb_file":"data_1.csv"}
```

> **Note:** `pb_file` is truncated to 14 chars, so cross-device playback
> mirroring is reliable only for short Pi-side names (`data_N.csv`). Phone-side
> `ppg_<timestamp>.csv` recordings exceed the limit and never name-match on
> the Pi: the Pi-only file must already exist in `dataset/`, otherwise the
> peer just shows the remote label.

| Key | Meaning |
|---|---|
| `running` | simulation producing output (`true` even while the engine thread is idle-parked; matches the Pi Run/Stop button) |
| `recording` | engine is capturing CSV rows to a `dataset/` file |
| `record_file` | shared basename while `recording` is true; omitted otherwise |
| `pb` | playback state: `0` inactive, `1` playing, `2` paused |
| `pb_file` | name of the loaded clip — present **only** when `pb > 0` |

Derived (None) AC setpoints are reported as their **nominal** values
(`AC_IR = PI/100 × DC_IR`; RED via the SpO₂ ratio-of-ratios) so phone sliders
always show what the generator outputs.

### Echo / sync rule (both sides must agree)

- `origin:"android"` — appears **only within a 1-second grace window**
  after a command applied from a Bluetooth write (`ANDROID_GRACE_S`). The
  phone updates its metric cards but **not** its sliders, so its own
  250 ms-debounced bursts are never fought.
- `origin:"rpi"` — every other status tick, without exception: after the
  grace window expires, and always for changes made locally on the Pi (GUI,
  engine, `PPG_BLE_CMD_FILE`). The status frame is the **source of truth**;
  the phone updates sliders **and** cards (skipping any slider the user is
  dragging) and therefore always converges on actual Pi state within
  ~1 s + one status interval.
- `seq` increments on every status broadcast.

`ac_ir_mv` / `ac_red_mv` / `dc_ir_mv` / `dc_red_mv` are echoed back with the
applied (clamped / re-derived) values so both UIs converge on the same
numbers.

## Protocol v3: remote pages

v3 lets the Android app drive every page of the Pi app (Monitor, Calibration,
Recordings, PPG morphology) instead of only the Monitor setpoints. The page logic
stays in the Pi frames; the phone sends page commands and shows what the Pi
reports. Code: `comm/ble_remote.py` (pure helpers), `comm/ble_server.py`
(characteristics, queues), `ui/remote.py` (Tk side), `remote_parts()` /
`remote_apply()` in each `ui/frames/*_frame.py`. v1/v2 keys and frames are unchanged.

| Role | UUID | Properties | Content |
|---|---|---|---|
| Stream | `12345678-1234-5678-1234-56789abcdef4` | notify, ~10 Hz | `T<ir>,<red>;…\|R<ir>,<red>;…` in mV, about 50 samples/s per side |
| UI | `12345678-1234-5678-1234-56789abcdef5` | read + notify | one JSON part `{"k": kind, …}` per notification |

**Stream.** `T` is what the TX plot of the page on the Pi's screen draws: the DAC
command history (Monitor while running, Calibration while calibrating), the
generated window and its real reference at the same clip time (PPG morphology while
playing), or the recording at the playback position (Recordings while playing);
otherwise nothing. `R` is the raw OPT101 receiver: A4 (IR), with the A0 (RED) sample
within 30 ms of it, decimated to 20 ms; dry-run and disabled lanes send nothing. An
empty value is a lane without a sample; nothing is invented. Every frame is
≤ 240 bytes; past 2 s of backlog the oldest samples are dropped.

**UI parts.** Built on the Tk thread every 250 ms for the page on screen only, at
most 240 bytes each (long texts are shortened with "…"), so an MTU of 256 keeps
every part whole; the app requests 517. Changed parts are sent first (one per
50 ms), all parts are re-sent in rotation (one per 250 ms), and a read of the
characteristic returns the `page` part.

| `k` | Fields |
|---|---|
| `page` | `v` page (`monitor`, `recordings`, `neural`), `lang`, `hw` (`hardware`/`dry_run`/`no_dac`), `st` [buffer, lost, clipped], `hz` [model, DAC], `ver` |
| `tx` | `l` [[title, detail] per TX lane], `p` [placeholder, sub] |
| `rxi`, `rxr` | IR / RED receiver lane: `t` title, `d` detail, `b`, `b2` badges (received rate, SpO₂, RR), `m`, `s` message when the lane has no samples |
| `mon` | Monitor status line `dot`, `h`, `d`, `dk`; `beep`; `rm` (RED AC manual); `nb` Noise card badge: empty while the noise kind is proportional (the level acts), else the kind chosen in Settings, and the phone greys the Noise card out |
| `nn`, `nnst`, `nni`, `pv` | `mode`, `ml` mode label, `prof`, `hr`, `lo`, `hi`, `dc`, `ac`, `seek`, `busy`, `play`, `can`; status; page info; preview chunks `pv` (`id`, lane `l` of `n`, chunk `c` of `m`, `lo`/`hi` mV, `t` s, `v` 0–999) |
| `nnx` | a Model window's CSV (`time_s,ir_v,red_v`) for the phone's Export CSV: `id` from the request, chunk `c` of `m`, text `d` (whole lines), file name `n` on chunk 0 only; each part ≤ 240 bytes; re-sent in the rotation until the phone sends `exp_ok` or 120 s pass |
| `ls`, `rec` | recording names in chunks (`c` of `m`, `f`); `sel`, `play`, `pos`, `dur`, `m` recorded setpoints [hr, spo2, rr, pi, condition] (index 3 is sent empty: PI is no longer shown), `i` file info, `db` true when a database is configured |
| `sy` | `s`: one letter per listed recording, in list order: `l` local, `s` in the database, `p` uploading, `e` upload error (docs/remote_mqtt.md) |

**Commands** (on the Command characteristic, queued for the Tk thread, applied with
the same methods as the Pi's own buttons and sliders; the addressed page is shown
first, since Neural playback stops when its page is left):

```json
{"view":"neural"}
{"beep":false}
{"nn":{"mode":"Real reference","prof":"With notch","hr":75,"play":true}}
{"nn":{"mode":"APFT-GAN","lo":70,"hi":80,"dc":500,"ac":45,"gen":true}}   {"nn":{"play":true}}
{"nn":{"save":true}}                     save the window to Recordings (dataset/, stays local)
{"nn":{"exp":12345}}   {"nn":{"exp_ok":12345}}   send the window as "nnx" parts / the phone saved it
{"rec":{"sel":"data_1.csv"}}   (play/pause/resume/stop stay on v2 "pb")
{"rec":{"up":"data_1.csv"}}              Upload to DB, after the phone asked twice
```

This build has no Calibration page, no 3-Gaussian button and no pathology menu: `{"view":"calibration"}`, `cal` and
`gauss` are dropped, and a v1 `condition` other than 0 (Normal) is not applied (branch
`archive/full-features-2026-12-11` keeps them). `nn.mode` is `Real reference`, `LSM-GAN` or `APFT-GAN`.

`exp` is an integer id from 1 to 2³¹−1 chosen by the phone; it sends the window the page holds for the
current mode, and nothing when there is none. `save` is ignored while a window is being generated. A window saved to Recordings holds its DAC codes at its native rate and its HR when it has
one; SpO₂, RR and PI are blank (`core/model_export.py`). Deleting a recording is a Pi-only button (two taps);
there is no remote command for it.

Shapes the pages cannot use are dropped before queueing (`remote_request`); values
are clamped by the page widgets. A headless `--ble-only` run has no pages: v3 page
commands are queued and never applied, and no UI parts are sent. The PPG
morphology models run in the Pi's worker process; the phone never runs them.

Verified 2026-11-17 on the Pi 4 with a Samsung SM-G960F (Android 10) running the
app: every command above was applied (`[BLE] Command applied` lines), the Pi screen
and the phone showed the same values, and Lost stayed 0 while streaming.

2026-11-18, Pi 4 + the same phone over MQTT (same payloads as here): `exp`/`exp_ok` sent 412 `nnx`
parts in 1.0 s and the phone saved 3001 lines; `rec.up` uploaded a saved Model window after two taps.
`nb` is covered by a host test only (`tests/test_classic_ui.py`); the Noise card's read-only badge
was not checked on the phone. `save` writes through `core/model_export.py`, whose recording round trip
`tests/test_model_export.py` checks; there is no test record of the `save` command itself sent from the phone. Over Bluetooth the `nnx` transfer was not
timed (about 20 s expected for a 30 s window at 100 Hz).

## Running

```bash
# One-time (laptop or Pi):
.venv/bin/python -m pip install -r requirements/ble.txt

# GUI + BLE remote control:
PPG_DRY_RUN=1 .venv/bin/python main.py --dry-run --ble
# or on hardware:
.venv/bin/python main.py --ble

# Headless (no GUI) — for automated/CI testing:
PPG_DRY_RUN=1 .venv/bin/python main.py --dry-run --ble-only

# Commands only from a paired phone (see Security):
.venv/bin/python main.py --ble-secure
```

`--ble-only` auto-starts the simulation and runs until Ctrl+C; config is saved
on exit. In GUI mode nothing starts implicitly — the phone must send
`{"run":true}` (or press the Pi Run button). When `--ble-only` runs headless,
phone-driven `record` still writes CSV files (the engine owns the recording
sink and pumps model ticks at 4 Hz without any Tk involvement).

## Troubleshooting

- **Phone cannot find the device** — check the adapter supports the peripheral
  role: `bluetoothctl show` → `Roles:` must list `peripheral`; while
  advertising, `ActiveInstances` must be ≥ 1.
- **Connects but no waveform** — the simulation is stopped by design; press
  Run in the GUI or send `{"run":true}` from the phone.
- **`--ble-secure`: waveform arrives but commands do nothing** — the phone is
  not bonded or its link is not encrypted. Pair it ([Security](#security)) and
  make sure the app sends write requests, not write-without-response.
- **Pairing fails at once** — no pairing agent on the Pi (run the
  `bluetoothctl` steps), or the Pi still holds an old bond for that phone
  (`bluetoothctl remove <address>`, then pair again).
- **Single-adapter laptops cannot scan their own advertisement** — use the
  phone (or a second adapter) as the central.
- **Permission errors on D-Bus** — no root required; ensure the user session
  can reach the system bus and BlueZ is running (`systemctl status bluetooth`).
- Sliders fighting each other — both sides implement the echo rule above;
  verify `origin`/`seq` in the logs (`/tmp/ppg_simulator.log`, `[BLE]` lines).
  A per-key rejection now logs `[BLE] Command key '<name>' failed` with a
  traceback but never kills the rest of the command.
