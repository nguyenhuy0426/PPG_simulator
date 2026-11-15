#!/bin/bash
# run_ab.sh NAME [ENV=VAL ...]: restart with the probe, Classic output on for 125 s, keep the probe log.
D=~/.cache/ppg-tools; NAME=$1; shift
rm -f $D/probe.log $D/probe_dumps.log
PROBE_ENV="$*" $D/restart_probe.sh --page Pathology >/dev/null 2>&1
sleep 15
$D/pi_ui.sh click 886 21 >/dev/null
sleep 125
$D/pi_ui.sh shot /tmp/ab-$NAME.png
cp $D/probe.log $D/ab-$NAME.log
echo "== $NAME ($*)"; grep -v threads $D/ab-$NAME.log | cut -c1-260
