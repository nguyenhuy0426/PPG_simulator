#!/bin/bash
# app_schedule.sh OUT.tsv — step the running Pi app through a schedule of its own remote commands.
# The LEDs are driven by the app only: each step rewrites the app's command file (PPG_BLE_CMD_FILE, the same
# JSON keys the phone sends: hr, spo2, record). Nothing here writes to a DAC or to the I2C bus.
# Output: epoch seconds (laptop clock), step label, command.
set -u
OUT=${1:?out.tsv}
CMD_FILE=.cache/ppg-perf/cmd.json
send() {  # label seconds json
    ssh ppg-rpi4 "echo '$3' > $CMD_FILE" </dev/null
    printf '%s\t%s\t%s\n' "$(date +%s.%N)" "$1" "$3" >> "$OUT"
    sleep "$2"
}
: > "$OUT"
send start 40 '{"hr": 75, "spo2": 99, "record": true}'
for s in 95 90 85; do send "spo2_$s" 40 "{\"spo2\": $s}"; done
for s in 90 95 99; do send "spo2_$s" 40 "{\"spo2\": $s}"; done
for h in 60 90 120; do send "hr_$h" 35 "{\"spo2\": 98, \"hr\": $h}"; done
send end 1 '{"record": false}'
