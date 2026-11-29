#!/bin/bash
# ui.sh shot OUT.png | click X Y   (X Y relative to the app window "pPGSimulator")
# X environment taken from the running app process (the saved XAUTHORITY of a past session goes stale).
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
PID=$(systemctl --user show -p MainPID --value ppg-simulator)
eval "$(tr '\0' '\n' < /proc/$PID/environ | grep -E '^(DISPLAY|XAUTHORITY)=' | sed 's/^/export /')"
WIN=$(xwininfo -root -tree | grep '"pPGSimulator"' | awk '{print $1}' | head -1)
case "$1" in
  shot) xwd -silent -id "$WIN" > /tmp/ppg-perf-win.xwd
        python3 "$HERE/xwd2png.py" /tmp/ppg-perf-win.xwd "$2" ;;
  click) X=$(xwininfo -id "$WIN" | awk '/Absolute upper-left X/{print $4}')
         Y=$(xwininfo -id "$WIN" | awk '/Absolute upper-left Y/{print $4}')
         python3 "$HERE/xclick.py" $((X + $2)) $((Y + $3)) ;;
esac
