#!/bin/bash
# deploy_test_dir.sh [REF] [DIR] — from the laptop worktree: put REF (default HEAD) of this repository in ~/DIR on the
# Pi (default ppg_perf_test), next to (never over) the main app checkout ~/final_project/PPG_simulator_raspi, for A/B
# measurements. SET_CONFIG='{"key": value}' is merged into that copy's config.json (the main one is untouched).
# The Pi side is tools/deploy_remote.sh (synced to ~/ppg-perf-tools first).
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
REF="${1:-HEAD}"
DIR="${2:-ppg_perf_test}"
case "$DIR" in */*|.*|"") echo "DIR must be a plain name under ~"; exit 2;; esac
HOST="${PI_HOST:-ppg-rpi4}"
rsync -a "$HERE/" "$HOST:ppg-perf-tools/"
# Only what the app and its tests need (the whole tree is ~630 MB of docs, ML runs and the APFT checkpoint, which the Pi
# side links from the main app directory instead).
PATHS=(main.py config.py config_store.py calibration.py instance_lock.py pytest.ini requirements.txt requirements core comm
       hw models ui led_driver assets tests scripts/park_dacs.py scripts/system_check_hw.py)
# FULL=1: everything but docs/ (216 MB) and the checkpoint, for running the whole test suite on the Pi.
if [ "${FULL:-0}" = 1 ]; then PATHS=(. ':!docs'); fi
git archive --format=tar "$REF" -- "${PATHS[@]}" ':!assets/apft/generator.pt' | ssh "$HOST" "bash ppg-perf-tools/deploy_remote.sh '$DIR' '${SET_CONFIG:-{\}}'"
