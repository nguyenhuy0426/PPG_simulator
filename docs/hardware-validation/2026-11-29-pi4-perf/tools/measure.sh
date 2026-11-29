#!/bin/bash
# measure.sh NAME SECONDS — sample the running app for SECONDS into ~/ppg-perf-data/NAME/:
#   sampler.jsonl (tools/sampler.py), mpstat.txt (mpstat -P ALL 1), pidstat.txt (pidstat -t -u -r -h 1 on the app
#   and its child processes), meta.txt (time, app PID, kernel, uptime).
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
NAME=$1; SECS=$2
OUT=~/ppg-perf-data/$NAME; mkdir -p "$OUT"
PID=$(systemctl --user show -p MainPID --value ppg-simulator)
[ "$PID" != 0 ] || { echo "app not running"; exit 1; }
{ date --iso-8601=seconds; echo "pid $PID"; uname -r; uptime; ps -o pid,etimes,nlwp,rss,args -p "$PID"; } > "$OUT/meta.txt"
python3 "$HERE/sampler.py" "$OUT/sampler.jsonl" "$SECS" --pid "$PID" &
S=$!
LC_ALL=C mpstat -P ALL 1 "$SECS" > "$OUT/mpstat.txt" &
M=$!
# pidstat on the app and, each second, any child it has (writer / model worker): -T ALL per-thread, -r memory
LC_ALL=C pidstat -t -u -r -h -p "$PID" 1 "$SECS" > "$OUT/pidstat.txt" &
P=$!
wait $S $M $P
echo "done $OUT"
