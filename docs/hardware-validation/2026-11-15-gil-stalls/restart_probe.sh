#!/bin/bash
# Like restart.sh, plus the timing probe on PYTHONPATH. Extra env: PROBE_ENV="PPG_PROBE_WATCHDOG=0 ..."
D=~/.cache/ppg-tools
pkill -f "PPG_simulator_raspi/[m]ain.py"; systemctl --user stop ppg-simulator 2>/dev/null; sleep 1
ARGS="--setenv=PYTHONPATH=$D/probe"; for kv in $(cat $D/ppg_env) $PROBE_ENV; do ARGS="$ARGS --setenv=$kv"; done
systemd-run --user --unit ppg-simulator --collect --working-directory=/home/huy/final_project/PPG_simulator_raspi $ARGS \
  /home/huy/final_project/PPG_simulator_raspi/.venv/bin/python /home/huy/final_project/PPG_simulator_raspi/main.py "$@"
