#!/bin/bash
# deploy_remote.sh DIR SET_CONFIG_JSON < archive.tar — Pi side of deploy_test_dir.sh:
# - tracked files from the archive on stdin; files it lacks or holds only as Git LFS pointers (the APFT checkpoint,
#   untracked model files) are symlinked read-only from the main app directory;
# - .venv is a symlink to the main app's venv; config.json is a copy of the main one with SET_CONFIG_JSON merged in;
#   dataset/ starts empty (nothing of the main recordings is listed or uploaded from the copy);
# - hw/native is built (make -C hw/native max30102_flicker max30102_flicker_timing) when the archive has it.
set -eu
DIR=$1; SET_CONFIG=$2
case "$DIR" in */*|.*|"") echo "DIR must be a plain name under ~"; exit 2;; esac
MAIN=~/final_project/PPG_simulator_raspi; T=~/"$DIR"
rm -rf "$T.new"; mkdir "$T.new"; tar -x -C "$T.new"
cd "$MAIN"
find assets -type f | while read -r f; do
  if [ ! -e "$T.new/$f" ] || head -c 64 "$T.new/$f" | grep -q "git-lfs.github.com/spec"; then
    mkdir -p "$T.new/$(dirname "$f")"; ln -sf "$MAIN/$f" "$T.new/$f"
  fi
done
ln -s "$MAIN/.venv" "$T.new/.venv"
cp -p "$MAIN/config.json" "$T.new/config.json"
python3 -c "import json,sys; p=sys.argv[1]; c=json.load(open(p)); c.update(json.loads(sys.argv[2])); json.dump(c, open(p, 'w'), indent=2)" \
    "$T.new/config.json" "$SET_CONFIG"
mkdir -p "$T.new/dataset"
if [ -f "$T.new/hw/native/Makefile" ]; then make -s -C "$T.new/hw/native" max30102_flicker max30102_flicker_timing; fi
rm -rf "$T"; mv "$T.new" "$T"
echo "deployed $T"
