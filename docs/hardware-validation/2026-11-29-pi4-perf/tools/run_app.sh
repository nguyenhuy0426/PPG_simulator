#!/bin/bash
# run_app.sh [main.py args...]  — restart the PPG app as the transient user unit ppg-simulator, as
# scripts/deploy_and_run.sh does (PYTHONNOUSERSITE=1, PYTHONUNBUFFERED=1), from APP_DIR.
#   APP_DIR   app directory (default ~/final_project/PPG_simulator_raspi)
#   PROBE=1   put tools/probe on PYTHONPATH (thread map; PPG_PERF_SAMPLE_HZ / PPG_PERF_TRACEMALLOC opt in)
#   PERF_ENV  extra "K=V K=V" for the unit
# The running instance is stopped through systemd (SIGTERM to its main PID: the app's own orderly shutdown,
# DACs parked at 0 V), never with pkill -f.
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="${APP_DIR:-$HOME/final_project/PPG_simulator_raspi}"
if systemctl --user is-active --quiet ppg-simulator; then
    systemctl --user stop ppg-simulator
fi
for _ in $(seq 50); do pgrep -u "$USER" -f "^$APP_DIR/.venv/bin/python $APP_DIR/main.py" >/dev/null || break; sleep 0.2; done
ARGS=(--setenv=PYTHONNOUSERSITE=1 --setenv=PYTHONUNBUFFERED=1)
[ "${PROBE:-1}" = 1 ] && ARGS+=(--setenv=PYTHONPATH="$HERE/probe")
for kv in ${PERF_ENV:-}; do ARGS+=(--setenv="$kv"); done
rm -f ~/.cache/ppg-perf/threads.json ~/.cache/ppg-perf/stacks.json
systemd-run --user --unit ppg-simulator --collect --working-directory="$APP_DIR" "${ARGS[@]}" \
    "$APP_DIR/.venv/bin/python" "$APP_DIR/main.py" "$@"
